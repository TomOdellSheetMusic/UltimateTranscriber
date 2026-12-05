param([switch]$Clean, [string]$Destination = 'dist')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
foreach ($dataFolder in @((Join-Path $Destination 'UltimateTranscriber/data'), (Join-Path $Destination 'UltimateTranscriber/.runtimes'), (Join-Path $Destination 'UltimateTranscriber/outputs'))) {
    if (Test-Path -LiteralPath $dataFolder) { throw "Move or back up your portable data before rebuilding: $dataFolder" }
}
$uv = python -c "import uv; print(uv.find_uv_bin())"
if ($LASTEXITCODE -ne 0) { throw 'Install build dependencies with: python -m pip install -r requirements.txt pyinstaller' }
$arguments = @('--noconfirm', '--distpath', $Destination, '--windowed', '--name', 'UltimateTranscriber', '--collect-data', 'music21', '--add-data', 'ultimate/separate_worker.py;ultimate', '--add-data', 'ultimate/transkun_worker.py;ultimate', '--add-data', 'ultimate/youtube_worker.py;ultimate', '--add-data', 'ultimate/music_to_midi_setup.py;ultimate', '--add-data', 'MODEL_LICENSES.md;.', '--add-binary', "$uv;.", 'portable_entry.py')
if ($Clean) { $arguments = @('--clean') + $arguments }
python -m PyInstaller @arguments
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }
Copy-Item -LiteralPath 'PORTABLE.txt' -Destination (Join-Path $Destination 'UltimateTranscriber/PORTABLE.txt') -Force
Write-Host "Portable build: $Destination/UltimateTranscriber/UltimateTranscriber.exe"
