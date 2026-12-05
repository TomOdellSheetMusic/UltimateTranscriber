param([switch]$Clean)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
foreach ($dataFolder in @('dist/UltimateTranscriber/data', 'dist/UltimateTranscriber/.runtimes', 'dist/UltimateTranscriber/outputs')) {
    if (Test-Path -LiteralPath $dataFolder) { throw "Move or back up your portable data before rebuilding: $dataFolder" }
}
$uv = python -c "import uv; print(uv.find_uv_bin())"
if ($LASTEXITCODE -ne 0) { throw 'Install build dependencies with: python -m pip install -r requirements.txt pyinstaller' }
$arguments = @('--noconfirm', '--windowed', '--name', 'UltimateTranscriber', '--collect-data', 'music21', '--add-data', 'ultimate/separate_worker.py;ultimate', '--add-binary', "$uv;.", 'portable_entry.py')
if ($Clean) { $arguments = @('--clean') + $arguments }
python -m PyInstaller @arguments
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }
Copy-Item -LiteralPath 'PORTABLE.txt' -Destination 'dist/UltimateTranscriber/PORTABLE.txt' -Force
Write-Host 'Portable build: dist/UltimateTranscriber/UltimateTranscriber.exe'
