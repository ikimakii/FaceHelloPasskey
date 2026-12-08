# FaceHello Passkey - post-install step run by FaceHelloPasskey-Setup.exe
# Trusts the dev certificate, sideloads the MSIX, mirrors the face helper
# next to an existing FaceHello install, launches the app, and guides the
# user to install FaceHello first if the engine is missing.
param(
    [Parameter(Mandatory = $true)][string]$MsixPath,
    [Parameter(Mandatory = $true)][string]$CerPath
)

$ErrorActionPreference = 'Stop'
$logDir = Join-Path $env:LOCALAPPDATA 'FaceHelloPasskey'
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir 'setup-install.log'

function Log($msg) {
    $line = "{0} {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
    $line | Out-File -Append -Encoding utf8 $log
    Write-Host $line
}

try {
    Log "Installing FaceHello Passkey (MSIX=$MsixPath)"

    Import-Certificate -FilePath $CerPath -CertStoreLocation 'Cert:\LocalMachine\TrustedPeople' | Out-Null
    Import-Certificate -FilePath $CerPath -CertStoreLocation 'Cert:\CurrentUser\TrustedPeople' | Out-Null
    Log 'Certificate trusted (LocalMachine + CurrentUser TrustedPeople)'

    Add-AppxPackage -Path $MsixPath -ForceApplicationShutdown
    Log 'MSIX package installed'

    $helperSrc = Join-Path $logDir 'faceverify_once.py'
    if ((Test-Path $helperSrc) -and (Test-Path 'C:\Program Files\FaceHello')) {
        Copy-Item $helperSrc 'C:\Program Files\FaceHello\faceverify_once.py' -Force
        Log 'Face helper mirrored into existing FaceHello install'
    }

    $app = Get-AppxPackage -Name 'FaceHello.PasskeyManager' -ErrorAction SilentlyContinue
    if ($app) {
        Start-Process explorer.exe -ArgumentList "shell:AppsFolder\$($app.PackageFamilyName)!FaceHello.PasskeyManager"
        Log "Launched $($app.PackageFamilyName)"
    }

    if (-not (Test-Path 'C:\Program Files\FaceHello\python\pythonw.exe')) {
        Log 'FaceHello engine not found - opening its download page (install FaceHello first, then enroll your face in FaceHello Passkey)'
        Start-Process 'https://github.com/everglow01/Windows-Face-Hello/releases/latest'
    }
}
catch {
    Log "ERROR: $($_.Exception.Message)"
    throw
}
