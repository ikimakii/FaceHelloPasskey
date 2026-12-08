@echo off
setlocal
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" x64
if errorlevel 1 exit /b %errorlevel%
set ROOT=%~dp0
set WindowsSdkDir=C:\PROGRA~2\WI3CF2~1\10\
"%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe" "%ROOT%cpp\PasskeyManager.sln" /m /p:Configuration=Release /p:Platform=x64 /p:AppxPackageDir="%ROOT%AppPackages" /p:PackageCertificateKeyFile="%ROOT%cert\FaceHelloPasskey.pfx" /p:PackageCertificatePassword=FaceHelloPasskeyDev /p:AppxPackageSigningEnabled=true /p:RunMsvcAnalysis=false /p:WindowsTargetPlatformVersion=10.0.26100.0 /p:TargetPlatformVersion=10.0.26100.0 /p:TargetPlatformIdentifier=Windows /p:WindowsSdkDir=%WindowsSdkDir% /v:m
exit /b %ERRORLEVEL%
