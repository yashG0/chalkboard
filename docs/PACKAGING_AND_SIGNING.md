# Packaging, Code Signing & Notarization Guide

This document describes what is required to build, sign, and verify standalone **Windows** and **macOS** installers for Chalkboard. No certificates or secrets are stored in this repository.

## Clean-Machine Verification Requirement
Before marking Windows or macOS packaging as `Pass` in `PARITY.md`:
1. Install the built bundle on a **clean VM or machine** with **no MSYS2, no Homebrew, no Python, and no GTK preinstalled**.
2. Launch Chalkboard, draw a shape using the default **`Draw`** font, type Devanagari text, save `.chalk`, open `tests/fixtures/cross_os_sample.chalk`, export PNG & SVG, and verify crash recovery after force-killing the app.

---

## Windows (MSYS2 UCRT64 + Inno Setup)

### Build Scripts
- Staging script: `packaging/windows/build-windows.sh`
- Installer script: `packaging/windows/chalkboard.iss` (Inno Setup 6)

### What Code Signing Requires
Without code signing, Windows SmartScreen displays an **"Unknown publisher"** warning.

Required items (obtained externally — **never** commit to git):
1. A valid **Windows Authenticode Code Signing Certificate** (OV or EV certificate from a trusted CA, or Azure Trusted Signing).
2. `signtool.exe` (included in the Windows SDK).
3. An RFC 3161 timestamp server URL from your certificate provider.

Example signing command (after building `Chalkboard-<version>-Setup-x64.exe`):
```powershell
signtool sign /fd SHA256 /tr <TIMESTAMP_URL> /td SHA256 /f <CERT_PFX> /p <CERT_PASSWORD> dist\Chalkboard-2.7.0-Setup-x64.exe
signtool verify /pa /v dist\Chalkboard-2.7.0-Setup-x64.exe
```

---

## macOS (Homebrew + `.app` / `.dmg`)

### Build Scripts
- Bundle metadata: `packaging/macos/Info.plist.in` (includes `.chalk` `CFBundleDocumentTypes` & UTI export)
- Bundle + DMG builder: `packaging/macos/build-macos.sh`
  - **Note:** Currently requires `dylibbundler` to bundle and rewrite Homebrew dylib paths into `Contents/Frameworks/` so the `.app` works without Homebrew installed.

### What Code Signing & Notarization Require
Without signing and notarization, macOS Gatekeeper blocks launch with **"Chalkboard cannot be opened because the developer cannot be verified."**

Required items (obtained externally — **never** commit to git):
1. A paid **Apple Developer Program** membership.
2. A **`Developer ID Application`** certificate installed in the build machine's Keychain (or imported securely via CI secrets).
3. Hardened Runtime enabled (`--options runtime`) plus an entitlements plist if Python needs `com.apple.security.cs.disable-library-validation` or `allow-unsigned-executable-memory` to load bundled `.so`/`.dylib` extensions.
4. An App Store Connect **notarytool** API key (or app-specific password) for notarization.

Example workflow (with your own real credentials):
```bash
# 1. Sign frameworks/dylibs and the .app bundle
export CODESIGN_IDENTITY="Developer ID Application: <Your Name> (<TEAM_ID>)"
bash packaging/macos/build-macos.sh

# 2. Submit DMG for Apple notarization
xcrun notarytool submit dist/Chalkboard-<version>-macOS.dmg \
  --apple-id <APPLE_ID> --team-id <TEAM_ID> --password <APP_SPECIFIC_PASSWORD> --wait

# 3. Staple the notarization ticket
xcrun stapler staple dist/Chalkboard-<version>-macOS.dmg
xcrun stapler validate dist/Chalkboard-<version>-macOS.dmg
```

---

## Open Items Before v2.7.0 Release
- Resolve the failing `Spike — Windows (MSYS2 UCRT64)` CI test job (requires inspecting raw artifact `meson-test-log-windows`).
- Verify `packaging/windows/build-windows.sh` + Inno Setup produces a clean-VM-working installer (and test `.chalk` double-click association).
- Verify `packaging/macos/build-macos.sh` with `dylibbundler` produces a clean-VM-working `.app`/`.dmg` (and test `.chalk` double-click association + bundling Python itself instead of relying on host `/usr/bin/python3`!).
- Complete all manual items in `docs/MANUAL_CHECKLIST_V27.md` on Linux, Windows, and macOS.
