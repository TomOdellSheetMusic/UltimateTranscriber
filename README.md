# UltimateTranscriber

A Windows desktop workspace for separating audio, transcribing music, refining piano notation and organizing sheet music.

## Features

- **Separate and transcribe:** extract stems with pymss, transcribe with engines including Transkun and Basic Pitch, and compare their MIDI outputs. Audio can also be imported from a YouTube link.
- **Refine scores:** preview and edit MIDI notes, align bars to matching audio, estimate piano hand assignments, and export MIDI, MusicXML or PDF.
- **Improve readability:** add pedal markings, clarify supported 4/4 rhythms with ties, control secondary-voice rests, and adjust tempo and key. Optional pedal-based left-hand sustain estimates and experimental DuET duration suggestions are available for review.
- **Learn from a finished score:** create and test an experimental duration-style profile, then produce a separate review draft with a change report.
- **Organize a library:** copy and inspect PDF, image, MuseScore, MusicXML and MIDI files, flag possible duplicates and produce reports. Originals are preserved.

## Get started

Download the Windows installer or portable package from [Releases](https://github.com/TomOdellSheetMusic/UltimateTranscriber/releases). The portable version runs from a writable folder; keep `_internal` beside the executable. Model engines and weights are downloaded on first use and can require several gigabytes and an internet connection.

1. Select an audio file and optionally separate its stems.
2. Transcribe the audio, or open an existing MIDI file.
3. Preview and edit the result in **Refine score**, then export it.

For setup, model-specific workflows, and troubleshooting, see the [user guide](docs/USER_GUIDE.md).

## Important notes

- Transcription, hand assignment, pedal and rhythm estimates need musical review. Keep your original files and compare exports against the recording. Some cleanup options can remove notes or hide meaningful rests and pedal marks.
- The library tool identifies possible issues; it does not recognize notes in scans, deskew pages or establish musical correctness.
- PDF export uses a downloaded renderer and Chrome, Chromium or Edge, or an installed MuseScore 4. MusicXML export does not preserve later instrument or time-signature changes, and percussion is shown as pitched notation.
- DuET and MuScriptor weights are licensed **CC BY-NC 4.0** and require attribution and noncommercial use; MuScriptor also requires Hugging Face access. Other models have different or unverified terms. See [model licenses](MODEL_LICENSES.md).
- The optional Music-to-MIDI integration requires a 26.71 GiB download, additional disk space and a compatible NVIDIA GPU. Windows builds are unsigned and may trigger SmartScreen.

## Run from source

Python 3.11 or newer is required:

```powershell
python -m pip install -r requirements.txt
python -m ultimate
```

To build the portable Windows app, install PyInstaller and run `powershell -ExecutionPolicy Bypass -File build-portable.ps1`. The [user guide](docs/USER_GUIDE.md) covers installer builds, data locations and updates.
