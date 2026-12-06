param([Parameter(Mandatory)][string]$Installer, [Parameter(Mandatory)][string]$WorkDir)
$ErrorActionPreference = 'Stop'
$installerPath = (Resolve-Path -LiteralPath $Installer).Path
$uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{B1E4F83B-3200-4F85-9EE5-405D8A609F2F}_is1'
if (Test-Path $uninstallKey) { throw 'Installer smoke test requires no existing per-user installation.' }
if (Test-Path -LiteralPath $WorkDir) { throw 'Installer smoke test requires a new work directory.' }
New-Item -ItemType Directory -Path $WorkDir | Out-Null
$work = (Resolve-Path -LiteralPath $WorkDir).Path
$app = Join-Path $work 'app'
$userData = Join-Path $work 'user-data'
$previousLocalAppData = $env:LOCALAPPDATA
try {
    $env:LOCALAPPDATA = $userData
    $args = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/NOICONS', "/DIR=`"$app`"")
    $process = Start-Process -FilePath $installerPath -ArgumentList $args -WindowStyle Hidden -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "Installer failed: $($process.ExitCode)" }
    if (-not (Test-Path "$app/installed.flag")) { throw 'Installed-mode marker is missing.' }
    if (-not (Test-Path "$app/_internal/ultimate/launch-from-shell.ps1")) { throw 'The post-install launch helper is missing.' }
    $process = Start-Process -FilePath "$app/UltimateTranscriber.exe" -ArgumentList '--portable-self-test','--test-runtime' -WindowStyle Hidden -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "Installed app self-test failed: $($process.ExitCode)" }
    $result = Join-Path $userData 'UltimateTranscriber/data/self-test/result.json'
    if (-not (Test-Path $result)) { throw 'The installed app did not write to the per-user data folder.' }
    if (-not (Get-Content $result -Raw | ConvertFrom-Json).beat_worker) { throw 'The installed app is missing the beat-alignment worker.' }
    if (-not (Get-Content $result -Raw | ConvertFrom-Json).svsep_worker) { throw 'The installed app is missing the neural hand-assignment worker.' }
    if (-not (Get-Content $result -Raw | ConvertFrom-Json).pdf_worker) { throw 'The installed app is missing the PDF renderer worker.' }
    if ((Get-Content $result -Raw | ConvertFrom-Json).xml_pitches -lt 3) { throw 'The installed app did not export all self-test score notes.' }
    if ($env:GITHUB_SHA -and (Get-Content $result -Raw | ConvertFrom-Json).build_commit -ne $env:GITHUB_SHA) { throw 'Installed build metadata does not match the GitHub commit.' }
    $process = Start-Process -FilePath $installerPath -ArgumentList $args -WindowStyle Hidden -Wait -PassThru
    if ($process.ExitCode -ne 0 -or -not (Test-Path $result)) { throw 'Upgrade failed or removed user data.' }
    $process = Start-Process -FilePath "$app/unins000.exe" -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART' -WindowStyle Hidden -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "Uninstall failed: $($process.ExitCode)" }
    if (-not (Test-Path $result)) { throw 'Uninstall removed the user data.' }
    if (Test-Path "$app/UltimateTranscriber.exe") { throw 'Uninstall left the installed application behind.' }
    Write-Host 'Installer, installed-mode self-test, and data-preserving uninstall passed.'
} finally {
    $env:LOCALAPPDATA = $previousLocalAppData
}
