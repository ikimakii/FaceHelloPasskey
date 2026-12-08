# Installs the FaceHello Passkey MSIX + face-verification helper copies,
# then launches the app for first-time registration.
# Run from an elevated PowerShell for the Program Files helper copy
# (the script degrades gracefully without it).
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot

Write-Host '== FaceHello Passkey installer =='

# 1. Helper script copies (resolver order: LOCALAPPDATA, then Program Files\FaceHello)
$localDir = Join-Path $env:LOCALAPPDATA 'FaceHelloPasskey'
New-Item -ItemType Directory -Force $localDir | Out-Null
Copy-Item (Join-Path $root 'cpp\FaceVerify\faceverify_once.py') (Join-Path $localDir 'faceverify_once.py') -Force
Write-Host "Helper copied to $localDir"
try {
    Copy-Item (Join-Path $root 'cpp\FaceVerify\faceverify_once.py') 'C:\Program Files\FaceHello\faceverify_once.py' -Force -ErrorAction Stop
    Write-Host 'Helper copied to C:\Program Files\FaceHello'
} catch {
    Write-Host "Program Files helper copy skipped (not elevated?): $($_.Exception.Message)"
}

# 2. Trust the dev signing certificate for this user (sideloading)
$cer = Join-Path $root 'cert\FaceHelloPasskey.cer'
if (Test-Path $cer) {
    Import-Certificate -FilePath $cer -CertStoreLocation 'Cert:\CurrentUser\TrustedPeople' | Out-Null
    Write-Host 'Dev certificate trusted (CurrentUser\TrustedPeople)'
    try {
        Import-Certificate -FilePath $cer -CertStoreLocation 'Cert:\LocalMachine\TrustedPeople' -ErrorAction Stop | Out-Null
        Write-Host 'Dev certificate trusted (LocalMachine\TrustedPeople)'
    } catch {
        Write-Host "LocalMachine trust skipped (run elevated): $($_.Exception.Message)"
    }
}

# 3. Install the newest built MSIX/MSIXBUNDLE
$pkg = Get-ChildItem $root -Recurse -Include *.msixbundle, *.msix -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notlike '*\cpp\packages\*' } |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $pkg) {
    Write-Host 'ERROR: no .msix/.msixbundle found under AppPackages - build first (build-release.cmd)'
    exit 1
}
Write-Host "Installing $($pkg.FullName)"
Add-AppxPackage -Path $pkg.FullName -ForceApplicationShutdown -ErrorAction Stop
Write-Host 'Package installed.'

# 4. Launch the app so Register/Enable can be clicked
$app = Get-AppxPackage -Name 'FaceHello.PasskeyManager' -ErrorAction SilentlyContinue
if ($app) {
    $aumid = "$($app.PackageFamilyName)!FaceHello.PasskeyManager"
    Start-Process explorer.exe -ArgumentList "shell:AppsFolder\$aumid"
    Write-Host "Launched $aumid"
    Write-Host 'Next: click Register in the app, then Enable (Settings > Accounts > Passkeys > Advanced options).'
} else {
    Write-Host 'Package not found after install - check Add-AppxPackage output above.'
}
