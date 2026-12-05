param(
    [string]$Version = '0.1.0',
    [string]$PortableDir = 'dist/UltimateTranscriber',
    [string]$Destination = 'dist/installer',
    [string]$Compiler = ''
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if ($Version -notmatch '^\d+\.\d+\.\d+(?:\.\d+)?$') { throw 'Version must contain three or four numeric components.' }
$source = (Resolve-Path -LiteralPath $PortableDir).Path
if (-not (Test-Path -LiteralPath (Join-Path $source 'UltimateTranscriber.exe'))) { throw 'Build the portable application first.' }
foreach ($name in @('data', '.runtimes', 'outputs', 'installed.flag')) {
    if (Test-Path -LiteralPath (Join-Path $source $name)) { throw "Refusing to package a distribution containing user data or installed-mode marker: $name" }
}
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
$destinationPath = (Resolve-Path -LiteralPath $Destination).Path
if (-not $Compiler) {
    $paths = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe")
    $Compiler = $paths | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
if (-not $Compiler -or -not (Test-Path -LiteralPath $Compiler)) { throw 'Install Inno Setup 6 or pass -Compiler with the path to ISCC.exe.' }
& $Compiler '/Qp' "/DAppVersion=$Version" "/DSourceDir=$source" "/DOutputDir=$destinationPath" 'installer/UltimateTranscriber.iss'
if ($LASTEXITCODE -ne 0) { throw 'Installer compilation failed.' }
Write-Host "Installer: $destinationPath/UltimateTranscriber-Setup-$Version.exe"
