#!/usr/bin/env python3
"""Build dist/calc-rtd.oxt with nothing but the Python standard library.

A Calc add-in needs a UNO type library (.rdb) describing its interface.
That normally requires ``unoidl-write`` from the LibreOffice SDK; because
the interface here is tiny, this script writes the binary UNOIDL format
directly (format documented in LibreOffice's unoidl/source/unoidlprovider.cxx).
The human-readable definition lives in extension/src/XCalcRtd.idl - keep
the INTERFACE table below in sync with it.
"""

from __future__ import annotations

import argparse
import re
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "extension" / "src"
OUTPUT = ROOT / "dist" / "calc-rtd.oxt"
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)

INTERFACE_NAME = "com.github.calcrtd.XCalcRtd"
INTERFACE = {
    "bases": ["com.sun.star.uno.XInterface"],
    "methods": [
        # (name, return type, [(direction, name, type)])  direction 0 = in
        ("rtd", "com.sun.star.sheet.XVolatileResult", [
            (0, "progId", "string"),
            (0, "server", "any"),
            (0, "topics", "[]any"),
        ]),
        ("xlfnRtd", "com.sun.star.sheet.XVolatileResult", [
            (0, "progId", "string"),
            (0, "server", "any"),
            (0, "topics", "[]any"),
        ]),
    ],
}


def project_version():
    """The version lives in one place: src/calc_rtd/__init__.py."""
    text = (ROOT / "src" / "calc_rtd" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]+)"', text).group(1)


def _u32(value):
    return struct.pack("<I", value)


def _string(text):
    data = text.encode("ascii")
    return _u32(len(data)) + data


def _interface_payload(spec):
    out = bytearray([5])  # kind 5 = interface type; not published, not annotated
    out += _u32(len(spec["bases"]))
    for base in spec["bases"]:
        out += _string(base)
    out += _u32(0)  # optional bases
    out += _u32(0)  # attributes
    out += _u32(len(spec["methods"]))
    for name, returns, params in spec["methods"]:
        out += _string(name) + _string(returns) + _u32(len(params))
        for direction, param_name, param_type in params:
            out += bytes([direction]) + _string(param_name) + _string(param_type)
        out += _u32(0)  # exceptions
    return bytes(out)


def build_rdb(entities):
    """entities: {"dotted.Name": interface spec}. Returns the .rdb bytes."""
    tree = {}
    for dotted, spec in entities.items():
        node = tree
        *modules, leaf = dotted.split(".")
        for module in modules:
            node = node.setdefault(module, {})
        node[leaf] = _interface_payload(spec)

    blob = bytearray(b"UNOIDL\xff\x00" + _u32(0) + _u32(0))

    def append(data):
        offset = len(blob)
        blob.extend(data)
        return offset

    def write_map(node):
        """Write children, return the packed (name offset, payload offset) entries."""
        entries = bytearray()
        for name in sorted(node):
            child = node[name]
            if isinstance(child, dict):
                child_entries = write_map(child)
                payload = append(bytes([0]) + _u32(len(child_entries) // 8) + child_entries)
            else:
                payload = append(child)
            name_offset = append(name.encode("ascii") + b"\0")
            entries += _u32(name_offset) + _u32(payload)
        return bytes(entries)

    root_entries = write_map(tree)
    root_offset = append(root_entries)
    blob[8:12] = _u32(root_offset)
    blob[12:16] = _u32(len(root_entries) // 8)
    return bytes(blob)


def _write_bytes(archive: zipfile.ZipFile, arcname: str, data: bytes, executable: bool = False):
    """Write an entry with a fixed timestamp and permissions for deterministic builds."""
    info = zipfile.ZipInfo(arcname, date_time=FIXED_ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (0o755 if executable else 0o644) << 16
    archive.writestr(info, data)


def _write_file(archive: zipfile.ZipFile, path: Path, arcname: str):
    executable = path.suffix.lower() in (".exe", ".dll", ".pyd")
    _write_bytes(archive, arcname, path.read_bytes(), executable=executable)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    bridge_group = parser.add_mutually_exclusive_group()
    bridge_group.add_argument(
        "--bridge-dir", type=Path,
        help="directory containing the bundled bridge runtime (added under bridge/); "
             "the extension then needs no separate Python installation")
    bridge_group.add_argument(
        "--bridge-exe", type=Path,
        help="standalone bridge executable to bundle (bridge/calc-rtd-bridge.exe); "
             "legacy alternative to --bridge-dir")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--print-version", action="store_true", help="print the project version and exit")
    args = parser.parse_args(argv)
    if args.print_version:
        print(project_version())
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    rdb = build_rdb({INTERFACE_NAME: INTERFACE})
    files = sorted(p for p in SOURCE.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    with zipfile.ZipFile(args.output, "w", zipfile.ZIP_DEFLATED) as archive:
        _write_bytes(archive, "XCalcRtd.rdb", rdb)
        for path in files:
            name = path.relative_to(SOURCE).as_posix()
            if name == "description.xml":
                text = path.read_text(encoding="utf-8").replace("@VERSION@", project_version())
                _write_bytes(archive, name, text.encode("utf-8"))
            else:
                _write_file(archive, path, name)
        _write_file(archive, ROOT / "LICENSE", "LICENSE.txt")
        if args.bridge_dir:
            bridge_files = sorted(
                p for p in args.bridge_dir.rglob("*")
                if p.is_file() and "__pycache__" not in p.parts and p.suffix.lower() != ".pyc"
            )
            for path in bridge_files:
                arcname = "bridge/" + path.relative_to(args.bridge_dir).as_posix()
                _write_file(archive, path, arcname)
        elif args.bridge_exe:
            _write_file(archive, args.bridge_exe, "bridge/calc-rtd-bridge.exe")
    bundled_note = ""
    if args.bridge_dir:
        bundled_note = ", with bundled bridge runtime"
    elif args.bridge_exe:
        bundled_note = ", with bundled bridge"
    print("wrote %s, version %s (%d bytes%s)" % (args.output, project_version(), args.output.stat().st_size,
                                                bundled_note))
    return 0


if __name__ == "__main__":
    sys.exit(main())
