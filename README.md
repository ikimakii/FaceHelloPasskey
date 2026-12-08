# FaceHello Passkey

Windows Hello-style **face unlock for passkeys on any PC with a normal webcam** —
no IR/depth camera required.

FaceHello Passkey is a third-party **plugin passkey authenticator** for Windows 11
(24H2+). Instead of the built-in Windows Hello prompt, every passkey creation and
sign-in is gated by webcam face verification from
[FaceHello](https://github.com/everglow01/Windows-Face-Hello) (InsightFace
recognition + MediaPipe liveness, templates you enroll locally). Credential keys are
created in the **TPM** (non-exportable) when available.

> **Ringkasan (Bahasa Indonesia):** aplikasi ini membuat login passkey di website
> bisa membuka kunci pakai wajah dari webcam biasa. Install `FaceHelloPasskey-Setup.exe`
> dari halaman Releases, daftarkan wajahmu, lalu aktifkan di Settings → Accounts →
> Passkeys → Advanced options. Selesai — passkey baru yang kamu buat akan meminta
> verifikasi wajah, bukan PIN.

## Features

- Plugin authenticator registered with the Windows WebAuthn broker — appears in the
  system passkey picker like any other passkey provider
- Every make-credential / get-assertion operation must pass a **live face check**
  (fail-closed: no match, timeout, or missing camera = operation aborted)
- Small glass (acrylic) prompt windows — the consent window and the face window
  with live camera preview, no terminal/console at any point
- **In-app face enrollment**: register your face (front / left / right) from the
  main window before first use
- TPM-backed, non-exportable P-256 credential keys (software KSP fallback with a
  warning-free downgrade on machines without TPM)
- Everything runs locally — no cloud, no telemetry, face templates never leave
  the machine (stored by FaceHello, DPAPI-protected)

## Requirements

- Windows 11 24H2 or newer (build 26100.6725+) — check with `winver`
- x64 machine with a working webcam and (recommended) TPM 2.0
- [FaceHello](https://github.com/everglow01/Windows-Face-Hello) installed
  (the setup program below detects it and opens its download page if missing)

## Install (end users)

1. Download `FaceHelloPasskey-Setup-<version>.exe` from GitHub Releases and run it
   as Administrator. It installs the signed MSIX package and trusts its
   certificate on this machine.
2. Open **FaceHello Passkey** from the Start menu.
3. Click **Register**, then **Enable** — or enable it manually in
   *Settings → Accounts → Passkeys → Advanced options*.
4. Click **Daftarkan Wajah / Enroll Face** and follow the three captures
   (look straight, turn left, turn right).
5. On any WebAuthn site (try https://webauthn.io), create/sign in with a passkey
   and choose **FaceHello Passkey** as the authenticator. Look at the camera and
   follow the blink/turn prompts.

## Configuration

- **Minimize UI = Hide**: no application window during sign-in; only the small
  glass face window appears. Credential creation also proceeds straight to the
  face check.
- **Minimize UI = Show**: the small consent window appears first — click
  **Save / Sign in**, then verify with your face.
- The window is intentionally small and never fullscreen; it always appears in
  front, centered, and fully clickable.

## Limitations (please read before relying on this)

- Only passkeys **created through FaceHello Passkey** can be used with it.
  Existing Windows Hello / synced passkeys are TPM-bound and cannot be migrated.
- Attestation is `none`: sites that require trusted authenticator attestation
  (some banks/enterprises) may reject credentials from this plugin.
- A single RGB camera cannot match IR/depth Windows Hello security. Liveness
  checks raise the bar, but a high-quality photo/video may still bypass them.
  Do not use as the only factor on machines holding sensitive data.
- Requires a webcam and a Windows Hello PIN/password fallback for the device
  itself (computer sign-in is unaffected — this plugin only gates passkeys).

## Uninstall

Use the **Remove** button in the app (unregisters the plugin), then uninstall
*FaceHello Passkey* via *Settings → Apps*. TPM credential keys become unusable
without the plugin registration and metadata.

## Logs & troubleshooting

- Face-gate decisions: `%LOCALAPPDATA%\FaceHelloPasskey\faceverify-plugin.log`
- Helper details: `%LOCALAPPDATA%\FaceHelloPasskey\faceverify-helper.log`
- FaceHello engine/service: `C:\ProgramData\FaceHello\data\service.log`

## Building from source

Prerequisites: Visual Studio 2022 BuildTools (Desktop development with C++ +
Universal Windows Platform workload), Windows SDK 10.0.26100.7175 or newer.

```powershell
# 1. Create a code-signing certificate and save THUMBPRINT to cert\thumbprint.txt
$cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject "CN=FaceHelloPasskey" `
  -CertStoreLocation Cert:\CurrentUser\My -NotAfter (Get-Date).AddYears(5)
$cert.Thumbprint | Set-Content .\cert\thumbprint.txt
$pwd = ConvertTo-SecureString 'CHANGE_ME' -AsPlainText -Force
Export-PfxCertificate -Cert $cert -FilePath .\cert\FaceHelloPasskey.pfx -Password $pwd
Export-Certificate -Cert $cert -FilePath .\cert\FaceHelloPasskey.cer

# 2. Restore NuGet packages and download the CBOR headers
.\tools\nuget.exe restore .\cpp\PasskeyManager.sln -SolutionDirectory .\cpp
# (build-release.cmd also downloads cbor-lite headers on first build)

# 3. Build Release x64 MSIX into AppPackages\
.\build-release.cmd

# 4. (Optional) Build the installer .exe with Inno Setup 6
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" .\installer\FaceHelloPasskey.iss
```

`README-FaceHelloPasskey.md` documents additional machine-specific build
workarounds used while developing this project (missing UWP workload shims).

## License & notices

MIT — see [LICENSE](LICENSE). Attribution and third-party license notes
(Microsoft sample code, FaceHello dependency, InsightFace model terms) are in
[NOTICE.md](NOTICE.md).
