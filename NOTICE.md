# Notices and attribution

FaceHello Passkey is built on top of other people's work. Please read this
before redistributing it.

## Microsoft Passkey Manager sample

The plugin authenticator, credential manager, and registration code are
adapted from Microsoft's official **PasskeyManager** sample in the
[Windows-classic-samples](https://github.com/microsoft/Windows-classic-samples)
repository (`Samples/PasskeyManager`), distributed under the MIT License.
Copyright (c) Microsoft Corporation.

## FaceHello dependency (not bundled)

Face verification (InsightFace recognition + MediaPipe liveness, enrolled
templates) is performed by the separate application
[everglow01/Windows-Face-Hello](https://github.com/everglow01/Windows-Face-Hello)
(Apache License 2.0). Its setup program is **not** bundled with this project;
the FaceHello Passkey installer detects it and guides the user to the upstream
release if it is missing.

Note that the InsightFace `buffalo_l` models used by FaceHello are limited to
**non-commercial use** (see FaceHello's `THIRD_PARTY_LICENSES.md`). Do not
redistribute those models commercially without the model owners' permission.

## WebAuthn plugin APIs

Passkey creation/sign-in uses the Windows WebAuthn plugin APIs
(`IPluginAuthenticator`, `WebAuthNPluginAddAuthenticator`, …) documented by
Microsoft for Windows 11 24H2 and later.
