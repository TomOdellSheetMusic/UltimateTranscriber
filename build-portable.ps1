param([switch]$Clean, [string]$Destination = 'dist')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
foreach ($dataFolder in @((Join-Path $Destination 'UltimateTranscriber/data'), (Join-Path $Destination 'UltimateTranscriber/.runtimes'), (Join-Path $Destination 'UltimateTranscriber/outputs'))) {
    if (Test-Path -LiteralPath $dataFolder) { throw "Move or back up your portable data before rebuilding: $dataFolder" }
}
$uv = python -c "import uv; print(uv.find_uv_bin())"
if ($LASTEXITCODE -ne 0) { throw 'Install build dependencies with: python -m pip install -r requirements.txt pyinstaller' }
New-Item -ItemType Directory -Force -Path 'build' | Out-Null
$commit = if ($env:GITHUB_SHA -match '^[a-f0-9]{40}$') { $env:GITHUB_SHA } else { '' }
@{ commit = $commit } | ConvertTo-Json -Compress | Set-Content 'build/build-info.json' -Encoding utf8
$arguments = @('--noconfirm', '--distpath', $Destination, '--windowed', '--name', 'UltimateTranscriber', '--collect-data', 'music21', '--add-data', 'ultimate/separate_worker.py;ultimate', '--add-data', 'ultimate/transkun_worker.py;ultimate', '--add-data', 'ultimate/youtube_worker.py;ultimate', '--add-data', 'ultimate/beat_worker.py;ultimate', '--add-data', 'ultimate/svsep_worker.py;ultimate', '--add-data', 'ultimate/pdf_worker.py;ultimate', '--add-data', 'ultimate/browser_engrave_worker.py;ultimate', '--add-data', 'ultimate/duet_download_worker.py;ultimate', '--add-data', 'ultimate/music_to_midi_setup.py;ultimate', '--add-data', 'installer/launch-from-shell.ps1;ultimate', '--add-data', 'MODEL_LICENSES.md;.', '--add-data', 'build/build-info.json;.', '--add-binary', "$uv;.", 'portable_entry.py')
if ($Clean) { $arguments = @('--clean') + $arguments }
python -m PyInstaller @arguments
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }
Copy-Item -LiteralPath 'PORTABLE.txt' -Destination (Join-Path $Destination 'UltimateTranscriber/PORTABLE.txt') -Force
Write-Host "Portable build: $Destination/UltimateTranscriber/UltimateTranscriber.exe"
