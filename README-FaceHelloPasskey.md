# FaceHello Passkey

A third-party Windows 11 **plugin passkey authenticator** whose user-verification
(UV) gesture is **webcam face recognition from the installed FaceHello app**
(InsightFace + MediaPipe liveness, enrolled templates in the FaceHello store),
instead of the built-in Windows Hello prompt.

Based on Microsoft's official **PasskeyManager sample**
(`microsoft/Windows-classic-samples`, `Samples/PasskeyManager`) adapted as follows:

- **Identity**: plugin CLSID `47672d57-3c93-4671-ad2f-f8a7367e3925`,
  AAGUID `31d51268-59c2-4438-b659-c8e46d003a22`, name “FaceHello Passkey”.
- **Face gate** (`PluginAuthenticator/FaceVerify.cpp` + `cpp/FaceVerify/faceverify_once.py`):
  `PerformUserVerification()` no longer calls `WebAuthNPluginPerformUserVerification`
  (Windows Hello). It runs the FaceHello helper as a child process, which
  resolves the current user's login target from the token SID (same gate as the
  FaceHello lock-screen service), opens the configured webcam, runs the full
  liveness → recognition pipeline against the enrolled FaceHello templates,
  and reports one JSON result line. **Fail closed**: only an explicit
  `"success": true` with exit code 0 lets the operation continue; timeouts,
  missing helper, or parse errors abort it. `GetLockStatus()` always reports
  `PluginLocked` so no broker path can skip this check.
- **Keys in the TPM**: credential keys are created in the
  *Microsoft Platform Crypto Provider* (TPM) when available (non-exportable),
  software KSP only as fallback. Export policy is never plaintext-allow;
  key usage is signing-only.
- Attestation is `none` (as in the sample), so sites that require trusted
  authenticator attestation may reject credentials from this plugin.

## Limitations (by design / platform)

- Only **new** passkeys created through this plugin can be used with it.
  Existing Windows Hello / synced passkeys have TPM-bound, non-exportable
  private keys and cannot be migrated or “unlocked” by this plugin.
- Security is bounded by RGB webcam face verification with liveness — useful
  for personal convenience, **not** equivalent to certified Windows Hello
  (IR/depth) hardware. Do not use as the only factor on sensitive accounts.
- Requires Windows 11 24H2+ with WebAuthn plugin support
  (build ≥ 26100.6725 / 26200.6725), the FaceHello app installed with an
  enrolled face, and a working webcam.

## Build

Prerequisites: Visual Studio 2022 BuildTools (Desktop C++ workload +
Universal Windows Platform workload), Windows SDK 10.0.26100, .NET.

```powershell
# 1. Restore NuGet packages (packages.config)
.\tools\nuget.exe restore .\cpp\PasskeyManager.sln -SolutionDirectory .\cpp

# 2. Build Release x64 + signed MSIX (self-signed dev cert in .\cert\)
.\build-release.cmd
```

The build script sets the workarounds this machine needed (explicit SDK
paths/properties, `RunMsvcAnalysis=false`, explicit `OutDir`). The dev
certificate (`CN=FaceHelloPasskey`, password `FaceHelloPasskeyDev`, local
development only) lives in `.\cert\`; its public part is also imported to
`CurrentUser\TrustedPeople` for sideloading.

## Install & first use

```powershell
# elevated PowerShell is only needed for the Program Files helper copy;
# the script itself handles the per-user MSIX install
powershell -ExecutionPolicy Bypass -File .\install-passkey.ps1
```

Then, in the **FaceHello Passkey** app:

1. Click **Register**, then **Enable** (opens Settings → Accounts → Passkeys →
   Advanced options; enable “FaceHello Passkey” there as well).
2. At a WebAuthn test site (e.g. webauthn.io), create a passkey and pick
   **FaceHello Passkey** as the authenticator.
3. On sign-in, look at the camera and follow the blink/turn prompts in the
   helper console window. Success = the site signs you in with no PIN typed.

## Logs

- Plugin face-gate decisions: `%LOCALAPPDATA%\FaceHelloPasskey\faceverify-plugin.log`
- Helper details: `%LOCALAPPDATA%\FaceHelloPasskey\faceverify-helper.log`
- FaceHello engine/service: `C:\ProgramData\FaceHello\data\service.log`

## Machine-specific build workarounds (this PC)

This machine's VS2022 BuildTools install lacks the Universal Windows Platform
workload (and the VS installer cannot add it on OS build 26300), so the build
uses local shims — all documented here so a clean machine can drop them:

- `build-release.cmd` passes explicit SDK properties
  (`WindowsSdkDir` via short path, `TargetPlatformVersion`, `TargetPlatformIdentifier`,
  `RunMsvcAnalysis=false`, `GenerateAppxPackageOnBuild=true`, cert thumbprint).
- Toolset folders for the “Windows Store” application type were populated by
  copying the desktop `Platforms\x64` toolset files into
  `MSBuild\Microsoft\VC\v170\Application Type\Windows Store\10.0\Platforms\x64\`
  (and `Platforms\Windows\`).
- `MSBuild\Microsoft\WindowsXaml\v17.0\Microsoft.Windows.UI.Xaml.Cpp.targets`
  was recreated to hook `MarkupCompilePass1` into `BuildGenerateSourcesTargets`,
  `MarkupCompilePass2` + `CompileXamlGeneratedFiles` into
  `AfterBuildCompileTargets`, forward generated `.cpp` files into the
  `XamlGenerated` compile iteration, register those objects as link inputs,
  provide `AddProcessedXamlFilesToCopyLocal`, and import the WindowsAppSDK
  markup compiler targets from the restored NuGet package.
- The three Pass2 sources (`XamlTypeInfo.g.cpp`, `XamlTypeInfo.Impl.g.cpp`,
  `XamlLibMetadataProvider.g.cpp`) are declared as static `ClCompile` items
  with `CompilerIteration=XamlGenerated` in the .vcxproj.
- Sample fixes: `_DEBUG` define only for Debug configuration; removed two
  vestigial `#include <CorError.h>` lines (header absent on this machine,
  no `COR_*` symbols used).

On a machine with the full UWP workload installed, delete the shim files
under the VS install directories above and build the sample normally.

## Uninstall

FaceHello Passkey app → **Unregister** (removes the plugin registration), then
uninstall the app via *Settings → Apps*. TPM credential keys created for this
plugin remain in the TPM key store but are unusable without the plugin
registration and credential metadata.
