# Code Signing Configuration for PC Pilot

## Overview
This document describes the code signing setup for Windows and macOS distribution.

## Windows Code Signing

### Prerequisites
1. **Extended Validation (EV) Code Signing Certificate** from a trusted CA (DigiCert, Sectigo, GlobalSign, etc.)
   - Required for SmartScreen reputation
   - Must be hardware token (USB) or HSM-backed
2. **SignTool** (part of Windows SDK)
3. **Timestamp Server** - Use RFC 3161 timestamp server

### Certificate Setup

#### Option A: Hardware Token (Recommended)
```bash
# Certificate is on USB token, use CSP
signtool sign /fd sha256 /tr http://timestamp.digicert.com /td sha256 /csp "eToken Base Cryptographic Provider" /kc "Private Key" "pcpilot.exe"
```

#### Option B: PFX File (Development Only)
```bash
# Convert certificate to PFX
openssl pkcs12 -export -in certificate.crt -inkey private.key -out cert.pfx

# Sign with PFX
signtool sign /fd sha256 /tr http://timestamp.digicert.com /td sha256 /f cert.pfx /p "password" "pcpilot.exe"
```

### Signing Script (Windows)
```powershell
# scripts/sign-windows.ps1
param(
    [string]$InputPath,
    [string]$CertificateThumbprint,
    [string]$TimestampUrl = "http://timestamp.digicert.com",
    [string]$Algorithm = "sha256"
)

$signTool = "C:\Program Files (x86)\Windows Kits\10\bin\10.0.22621.0\x64\signtool.exe"

if (-not (Test-Path $signTool)) {
    Write-Error "SignTool not found at $signTool"
    exit 1
}

$args = @(
    "sign",
    "/fd", $Algorithm,
    "/tr", $TimestampUrl,
    "/td", $Algorithm,
    "/sha1", $CertificateThumbprint,
    $InputPath
)

Write-Host "Signing $InputPath..."
& $signTool @args

if ($LASTEXITCODE -ne 0) {
    Write-Error "Signing failed with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
}

Write-Host "Signing successful!"
```

### App Installer Signing (MSIX)
```powershell
# Sign the MSIX package
signtool sign /fd sha256 /tr http://timestamp.digicert.com /td sha256 /sha1 $THUMBPRINT "PCPilot_0.1.0_x64.msix"

# Sign the AppInstaller file
signtool sign /fd sha256 /tr http://timestamp.digicert.com /td sha256 /sha1 $THUMBPRINT "PCPilot.appinstaller"
```

### CI/CD Integration (GitHub Actions)
```yaml
# .github/workflows/sign.yml
- name: Sign Windows binaries
  if: runner.os == 'Windows'
  env:
    WINDOWS_CERT_THUMBPRINT: ${{ secrets.WINDOWS_CERT_THUMBPRINT }}
    WINDOWS_CERT_PASSWORD: ${{ secrets.WINDOWS_CERT_PASSWORD }}
  run: |
    # Import certificate
    $certBytes = [System.Convert]::FromBase64String($env:WINDOWS_CERT_BASE64)
    $cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2
    $cert.Import($certBytes, $env:WINDOWS_CERT_PASSWORD, "MachineKeySet,PersistKeySet")
    $store = New-Object System.Security.Cryptography.X509Certificates.X509Store("My", "LocalMachine")
    $store.Open("ReadWrite")
    $store.Add($cert)
    $store.Close()
    
    # Sign all executables
    Get-ChildItem "target/release/bundle/msix" -Filter "*.exe" -Recurse | ForEach-Object {
      & "C:\Program Files (x86)\Windows Kits\10\bin\10.0.22621.0\x64\signtool.exe" sign `
        /fd sha256 `
        /tr http://timestamp.digicert.com `
        /td sha256 `
        /sha1 $env:WINDOWS_CERT_THUMBPRINT `
        $_.FullName
    }
```

## macOS Code Signing

### Prerequisites
1. **Apple Developer Program** membership ($99/year)
2. **Developer ID Application** certificate
3. **Developer ID Installer** certificate (for .pkg)
4. **Notarization** via `notarytool` (Xcode 13+)

### Certificate Setup
```bash
# Export certificates from Keychain
# Developer ID Application: PC Pilot (TEAM_ID)
# Developer ID Installer: PC Pilot (TEAM_ID)

# Store in GitHub secrets as base64
base64 -i DeveloperID_Application.p12 > cert_app.base64
base64 -i DeveloperID_Installer.p12 > cert_installer.base64
```

### Signing Script (macOS)
```bash
#!/bin/bash
# scripts/sign-macos.sh

set -euo pipefail

APP_PATH="$1"
TEAM_ID="$2"
APPLE_ID="$3"
APPLE_PASSWORD="$4"  # App-specific password

# Sign the app bundle
codesign --force --deep --options runtime \
  --sign "Developer ID Application: PC Pilot ($TEAM_ID)" \
  --timestamp \
  "$APP_PATH"

# Verify signature
codesign --verify --deep --strict --verbose=2 "$APP_PATH"

# Create DMG
DMG_NAME="PCPilot-0.1.0-aarch64.dmg"
create-dmg --volname "PC Pilot" --window-pos 200 120 --window-size 600 400 \
  --icon-size 100 --icon "PC Pilot" 175 120 --hide-extension "PC Pilot" \
  --app-drop-link 425 120 "$DMG_NAME" "$APP_PATH"

# Sign DMG
codesign --force --sign "Developer ID Application: PC Pilot ($TEAM_ID)" \
  --timestamp "$DMG_NAME"

# Notarize
xcrun notarytool submit "$DMG_NAME" \
  --apple-id "$APPLE_ID" \
  --team-id "$TEAM_ID" \
  --password "$APPLE_PASSWORD" \
  --wait

# Staple notarization
xcrun stapler staple "$DMG_NAME"
```

### CI/CD Integration (GitHub Actions)
```yaml
# .github/workflows/build-macos.yml
- name: Import macOS certificates
  run: |
    echo "${{ secrets.MACOS_CERT_APP_BASE64 }}" | base64 -d > cert_app.p12
    echo "${{ secrets.MACOS_CERT_INSTALLER_BASE64 }}" | base64 -d > cert_installer.p12
    
    security create-keychain -p "" build.keychain
    security default-keychain -s build.keychain
    security unlock-keychain -p "" build.keychain
    
    security import cert_app.p12 -k build.keychain -P "${{ secrets.MACOS_CERT_PASSWORD }}" -T /usr/bin/codesign
    security import cert_installer.p12 -k build.keychain -P "${{ secrets.MACOS_CERT_PASSWORD }}" -T /usr/bin/productsign
    
    security set-key-partition-list -S apple-tool:,apple: -s -k "" build.keychain

- name: Build and sign macOS
  env:
    APPLE_ID: ${{ secrets.APPLE_ID }}
    APPLE_TEAM_ID: ${{ secrets.APPLE_TEAM_ID }}
    APPLE_PASSWORD: ${{ secrets.APPLE_APP_PASSWORD }}
  run: |
    cd src-tauri
    cargo tauri build --target aarch64-apple-darwin
    ./scripts/sign-macos.sh \
      "target/aarch64-apple-darwin/release/bundle/macos/PC Pilot.app" \
      "${{ secrets.APPLE_TEAM_ID }}" \
      "${{ secrets.APPLE_ID }}" \
      "${{ secrets.APPLE_APP_PASSWORD }}"
```

## Tauri Updater Configuration

### Key Generation
```bash
# Generate keypair for updater
tauri signer generate -w > tauri_keys.toml

# Output:
# private_key = "dW50cnVzdGVkIGNvbW1lbnQ6IHRoaXMgaXMgYSBzZWNyZXQga2V5IGZvciB0ZXN0aW5nIHB1cnBvc2VzIG9ubHkuLi4="
# public_key = "dW50cnVzdGVkIGNvbW1lbnQ6IHRoaXMgaXMgYSBwdWJsaWMga2V5IGZvciB0ZXN0aW5nIHB1cnBvc2VzIG9ubHkuLi4="
```

### Configuration (tauri.conf.json)
```json
{
  "tauri": {
    "updater": {
      "active": true,
      "endpoints": [
        "https://github.com/pcpilot/pcpilot/releases/latest/download/{{target}}/{{current_version}}.json"
      ],
      "dialog": true,
      "pubkey": "dW50cnVzdGVkIGNvbW1lbnQ6IHRoaXMgaXMgYSBwdWJsaWMga2V5IGZvciB0ZXN0aW5nIHB1cnBvc2VzIG9ubHkuLi4="
    }
  }
}
```

### Release Process
```bash
# 1. Build for all targets
cargo tauri build --target x86_64-pc-windows-msvc
cargo tauri build --target aarch64-apple-darwin
cargo tauri build --target x86_64-unknown-linux-gnu

# 2. Generate updater signatures
tauri signer sign -p private_key target/release/bundle/msix/*.msix
tauri signer sign -p private_key target/release/bundle/dmg/*.dmg
tauri signer sign -p private_key target/release/bundle/appimage/*.AppImage

# 3. Create updater JSON
tauri signer sign -p private_key target/release/bundle/updater/latest.json

# 4. Upload to GitHub Releases
gh release create v0.1.0 \
  target/release/bundle/msix/*.msix \
  target/release/bundle/dmg/*.dmg \
  target/release/bundle/appimage/*.AppImage \
  --notes-file CHANGELOG.md
```

### Updater JSON Format
```json
{
  "version": "0.1.0",
  "notes": "See CHANGELOG.md",
  "pub_date": "2025-01-15T10:00:00Z",
  "platforms": {
    "windows-x86_64": {
      "signature": "dW50cnVzdGVkIGNvbW1lbnQ6IHRoaXMgaXMgYSBzaWduYXR1cmUuLi4=",
      "url": "https://github.com/pcpilot/pcpilot/releases/download/v0.1.0/PCPilot_0.1.0_x64_en-US.msix"
    },
    "darwin-aarch64": {
      "signature": "dW50cnVzdGVkIGNvbW1lbnQ6IHRoaXMgaXMgYSBzaWduYXR1cmUuLi4=",
      "url": "https://github.com/pcpilot/pcpilot/releases/download/v0.1.0/PCPilot_0.1.0_aarch64.dmg"
    },
    "linux-x86_64": {
      "signature": "dW50cnVzdGVkIGNvbW1lbnQ6IHRoaXMgaXMgYSBzaWduYXR1cmUuLi4=",
      "url": "https://github.com/pcpilot/pcpilot/releases/download/v0.1.0/PCPilot_0.1.0_x86_64.AppImage"
    }
  }
}
```

## Security Best Practices

### Certificate Management
- ✅ Use EV certificates for Windows
- ✅ Store private keys in HSM/hardware tokens
- ✅ Rotate certificates annually
- ✅ Use separate certificates for development vs production
- ❌ Never commit certificates to repository
- ❌ Never use self-signed for production

### Build Pipeline Security
- ✅ Sign in isolated, ephemeral environments
- ✅ Verify signatures after signing
- ✅ Use reproducible builds
- ✅ Notarize macOS builds
- ✅ Staple notarization tickets

### Distribution
- ✅ Host downloads on GitHub Releases (HTTPS)
- ✅ Provide SHA256 checksums
- ✅ Use signed AppInstaller for Windows
- ✅ Auto-update via Tauri updater (signed JSON)
- ✅ Pin public key in application binary

## Troubleshooting

### Windows
- **Error: "SignTool not found"** - Install Windows SDK
- **Error: "No certificates available"** - Import to CurrentUser/My store
- **SmartScreen warning** - Need EV certificate + reputation building

### macOS
- **Error: "codesign: invalid signature"** - Check hardened runtime
- **Notarization fails** - Check entitlements, timestamp, secure timestamp
- **Stapler fails** - Ensure notarization completed successfully

### Tauri Updater
- **Update not detected** - Check pubkey matches, version format
- **Signature verification fails** - Regenerate keypair, ensure private key used for signing
- **Download fails** - Check URL accessibility, CORS headers