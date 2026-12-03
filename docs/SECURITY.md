# Security, Build Transparency & Verification

calc-rtd is a free, MIT-licensed open-source project. This document explains how releases are built, what binaries are inside the Windows extension packages, how to verify downloads, and how to report a suspected antivirus false positive.

## How releases are built

Every official release (`calc-rtd-win64.oxt`, `calc-rtd-win32.oxt`, `calc-rtd.oxt`, and the PyPI package) is built automatically by [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) on GitHub-hosted runners from a tagged commit (`vX.Y.Z`) whose tag is verified to match `src/calc_rtd/__init__.py`.

### What is inside `calc-rtd-win64.oxt` and `calc-rtd-win32.oxt`

An `.oxt` file is a standard ZIP archive. Inside `bridge/`, the Windows packages bundle:

1. **The official Python Windows embeddable package** downloaded directly from `python.org`, verified in CI against a pinned SHA-256 checksum. Every `.exe`, `.dll`, and `.pyd` binary in that runtime is **Authenticode-signed by the Python Software Foundation or Microsoft Corporation**.
2. **Pure-Python source code** in `bridge/site/`:
   - `calc_rtd` and `calc_rtd_bridge` copied directly from `src/` in this repository.
   - `comtypes` installed from its pure-Python PyPI wheel (`py3-none-any`), verified in CI against a pinned SHA-256 checksum.
3. **CI signature check:** Before packaging the `.oxt`, the Windows build job inspects every `.exe`, `.dll`, and `.pyd` inside `bridge/` with `Get-AuthenticodeSignature` and fails the build if any binary is unsigned or not signed by the Python Software Foundation or Microsoft Corporation.

Because `calc-rtd` has no custom compiled binaries and no commercial code-signing certificate, bundling the unmodified, PSF-signed official Python runtime alongside readable `.py` source files avoids shipping an unsigned custom wrapper executable (such as a PyInstaller bootloader).

> **Note on verification vs. Authenticode:** SHA-256 checksums and GitHub build provenance attestations prove that a file was produced unmodified from this public repository by GitHub Actions. They do not replace a commercial Authenticode signature for the `.oxt` archive itself.

## Verifying a download

Every GitHub Release includes a `SHA256SUMS.txt` file and cryptographic [GitHub Artifact Attestations](https://docs.github.com/en/actions/security-for-github-actions/using-artifact-attestations) (SLSA build provenance). Downloads from the LibreOffice Extensions catalog can also be verified against the matching GitHub Release.

### 1. Verify the SHA-256 checksum (Windows PowerShell)

```powershell
Get-FileHash .\calc-rtd-win64.oxt -Algorithm SHA256
```

Compare the hash with the corresponding line in `SHA256SUMS.txt` on the [GitHub Releases](https://github.com/andreydani/calc-rtd/releases) page.

### 2. Verify GitHub Actions build provenance (optional, requires `gh`)

```powershell
gh attestation verify .\calc-rtd-win64.oxt --owner andreydani
```

A successful check confirms the file was built by this repository's GitHub Actions workflow from a specific commit.

### 3. Inspect the contents directly

Because `.oxt` is a ZIP file, you can extract it to a temporary folder and inspect every `.py` file and every binary signature yourself:

```powershell
Get-ChildItem .\extracted\bridge -Recurse -Include *.exe,*.dll,*.pyd |
  ForEach-Object { Get-AuthenticodeSignature $_.FullName } |
  Select-Object Path, Status, @{N='Signer';E={$_.SignerCertificate.Subject}}
```

## What the bridge process does (and does not do)

- **Local only:** Listens exclusively on `127.0.0.1` (default port `47365`). It does not bind to external interfaces, make outbound internet connections, or send telemetry.
- **Per-user authentication:** Requires a random 256-bit token stored in `%APPDATA%\calc-rtd\token` so other user accounts on the same machine cannot connect to your bridge.
- **No administrator privileges:** Runs at the same normal (non-elevated) user level as LibreOffice. Do not run LibreOffice or the bridge as administrator.
- **On-demand lifecycle:** Started automatically when a spreadsheet evaluates `=RTD(...)` and exits automatically after about 60 seconds without a connected Calc client.
- **Diagnostic log:** Startup attempts and bridge output are written to `%APPDATA%\calc-rtd\bridge.log` (rotated at 1 MB).

## Alternative: install without the bundled Python runtime

If you prefer not to use the bundled Windows runtime—for example in a managed environment that already has an approved Python installation:

1. Download **`calc-rtd.oxt`** (~11 KB, contains only the LibreOffice add-in script and metadata—no `.exe`, `.dll`, or `.pyd` files) from the [latest release](https://github.com/andreydani/calc-rtd/releases/latest).
2. Install Python 3.9+ (matching your RTD server's 32-bit or 64-bit architecture) and run:
   ```bat
   pip install calc-rtd
   ```
3. Add `calc-rtd.oxt` in LibreOffice (**Tools > Extensions > Add**) and restart LibreOffice.

*(If Windows 11 Smart App Control blocks `pip`'s generated `calc-rtd-bridge.exe` script wrapper, you can point the extension directly at your signed `python.exe` by setting the environment variable `CALC_RTD_BRIDGE_CMD=python -m calc_rtd_bridge serve`.)*

## Reporting a suspected antivirus false positive

Never permanently disable Microsoft Defender, Smart App Control, or your antivirus software to run calc-rtd.

If your security software flags `calc-rtd`:

1. Verify the file's SHA-256 hash against `SHA256SUMS.txt` on the official GitHub Release to rule out a corrupted or tampered download.
2. [Open an issue](https://github.com/andreydani/calc-rtd/issues) with:
   - The release version and `.oxt` filename (`win64`, `win32`, or plain).
   - The antivirus product name and exact detection label / alert ID.
   - Any relevant lines from `%APPDATA%\calc-rtd\bridge.log`.

### Maintainer reference: official false-positive submission portals

When a confirmed clean release artifact is flagged by an antivirus vendor, report it directly to the flagging vendor with the file's SHA-256 hash, detection name, GitHub Release URL, and GitHub Actions build URL:

- **Microsoft Defender:** <https://www.microsoft.com/wdsi/filesubmission> (choose *Software developer* -> *Incorrectly detected as malware/PUA*)
- **Avast / AVG:** <https://www.avast.com/submit-a-sample>
- **Norton:** <https://submissions.norton.com/>
- **Bitdefender:** <https://www.bitdefender.com/consumer/support/answer/29339/>
- **Kaspersky:** <https://opentip.kaspersky.com/> (*Submit to reanalyze*)
- **ESET:** <https://support.eset.com/en/kb141>
- **Malwarebytes:** <https://support.malwarebytes.com/> or <https://forums.malwarebytes.com/>
