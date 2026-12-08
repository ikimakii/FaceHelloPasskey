@echo off
setlocal
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" x64
if errorlevel 1 exit /b %errorlevel%
set ROOT=%~dp0
set WindowsSdkDir=C:\PROGRA~2\WI3CF2~1\10\
if not exist "%ROOT%cert\thumbprint.txt" (echo ERROR: cert\thumbprint.txt missing. Create a code-signing cert CN=FaceHelloPasskey in Cert:\CurrentUser\My and save its thumbprint to cert\thumbprint.txt) & exit /b 1
set /p CERT_THUMB=<"%ROOT%cert\thumbprint.txt"
"%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe" "%ROOT%cpp\PasskeyManager.sln" /m /p:Configuration=Release /p:Platform=x64 /p:AppxPackageDir=%ROOT%AppPackages\ /p:PackageCertificateThumbprint=%CERT_THUMB% /p:AppxPackageSigningEnabled=true /p:GenerateAppxPackageOnBuild=true /p:RunMsvcAnalysis=false /p:WindowsTargetPlatformVersion=10.0.26100.0 /p:TargetPlatformVersion=10.0.26100.0 /p:TargetPlatformIdentifier=Windows /p:WindowsSdkDir=%WindowsSdkDir% /v:m
exit /b %ERRORLEVEL%
