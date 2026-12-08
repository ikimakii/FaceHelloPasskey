; FaceHello Passkey installer script (Inno Setup 6)
; Build:  ISCC.exe FaceHelloPasskey.iss
; Output: ..\release\FaceHelloPasskey-Setup-1.0.0.exe

[Setup]
AppId={{a8880cc8-c366-437d-9c59-b59ab06d9121}
AppName=FaceHello Passkey
AppVersion=1.0.0
AppPublisher=FaceHello Passkey
DefaultDirName={autopf}\FaceHelloPasskey
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=FaceHelloPasskey-Setup-1.0.0
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\cpp\Assets\icon.ico
UninstallDisplayName=FaceHello Passkey

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
; Signed application package (built by build-release.cmd)
Source: "..\AppPackages\PasskeyManager_1.0.0.0_Test\PasskeyManager_1.0.0.0_x64.msix"; DestDir: "{app}"; Flags: ignoreversion
; Public certificate for sideload trust (never commit the .pfx private key)
Source: "..\cert\FaceHelloPasskey.cer"; DestDir: "{app}"; Flags: ignoreversion
; Face verification helper (runtime copy used by the plugin)
Source: "..\cpp\FaceVerify\faceverify_once.py"; DestDir: "{localappdata}\FaceHelloPasskey"; Flags: ignoreversion
; Post-install script (trust cert, sideload MSIX, launch app)
Source: "install-from-setup.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\install-from-setup.ps1"" -MsixPath ""{app}\PasskeyManager_1.0.0.0_x64.msix"" -CerPath ""{app}\FaceHelloPasskey.cer"""; StatusMsg: "Installing FaceHello Passkey..."; Flags: waituntilterminated runhidden

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""Get-AppxPackage -Name FaceHello.PasskeyManager | Remove-AppxPackage"""; Flags: runhidden waituntilterminated; RunOnceId: "RemoveAppxPackage"
