# UltimateTranscriber

A standalone Qt for Python desktop workspace for separating audio, comparing transcription engines, and cleaning MIDI into editable MusicXML. It does not use Omnizart.

## Portable Windows build

Use `dist/UltimateTranscriber/UltimateTranscriber.exe` from a writable folder and keep `_internal` beside it. Model engines and weights download into `.runtimes` and `data` in that folder; output defaults to `outputs`. The portable build does not need system Python or Git. See `PORTABLE.txt` in the distribution for access and hardware notes. The folder can be moved; installed Python environments are repaired on startup.

To build from source on Windows, install the requirements and PyInstaller, then run `powershell -ExecutionPolicy Bypass -File build-portable.ps1`. The build script refuses to overwrite a distribution containing user data.

## Run from source

Python 3.11 or newer is required. On Windows:

```
python -m pip install -r requirements.txt
python -m ultimate
```

Install each model engine from the app. Each gets an isolated Python 3.11 environment in `.runtimes`; uv downloads Python when necessary. Installations and model downloads can require several gigabytes and internet access. Select CPU unless you have installed a compatible GPU build of PyTorch in the relevant environment. The default pip PyTorch build may not support your GPU. Consult the engine's installation instructions for your hardware.

Use Separate audio to browse the pymss catalog, then run a model. Choose listed stems to save, then select the resulting audio file in Transcribe, select one or more engines, and run them for separate outputs. Open a MIDI under Refine score, adjust cleanup settings, preview and edit note cells, then export MIDI or MusicXML. The cleanup operates in beats, assumes a constant export tempo, and does not preserve MIDI controllers, tempo maps, or instrument assignments. Keep your original MIDI.

MuScriptor weights require accepting the model license on Hugging Face and logging in (or setting HF_TOKEN); they are CC BY-NC 4.0; check upstream model licenses and access conditions before use. MT3-Infer wraps third-party implementations with differing licenses. Basic Pitch is best suited to a single instrument; Transkun targets piano. Model availability and supported devices vary by platform. Basic Pitch's standard Windows runtime is CPU-oriented. MuScriptor and MT3 may need additional platform-specific dependencies or gated model access.

Output and downloads belong to their respective upstream projects. See [pymss](https://github.com/pymss-project/pymss), [Transkun](https://github.com/yujia-yan/transkun), [Basic Pitch](https://github.com/spotify/basic-pitch), [MuScriptor](https://github.com/muscriptor/muscriptor), and [MT3-Infer](https://github.com/openmirlab/mt3-infer).

On native Windows, Transkun installation currently requires Microsoft C++ Build Tools to compile its ncls dependency. Some catalog entries do not declare their stem names, so their outputs cannot be preselected.
