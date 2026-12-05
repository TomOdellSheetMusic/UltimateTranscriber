# UltimateTranscriber

A standalone desktop workspace for separating audio, comparing transcription engines, and cleaning MIDI into editable MusicXML. It does not use Omnizart.

## Run

Python 3.11 or newer and Git are required. On Windows:

```
python -m pip install -r requirements.txt uv
python -m ultimate
```

Install each model engine from the app. Each gets an isolated Python 3.11 environment in `.runtimes`; uv downloads Python when necessary. Installations and model downloads can require several gigabytes and internet access. Select CPU unless you have installed a compatible GPU build of PyTorch in the relevant environment. The default pip PyTorch build may not support your GPU. Consult the engine's installation instructions for your hardware.

Use the Separate tab to browse the pymss catalog, then run a model. Choose listed stems to save, then select the resulting audio file in Transcribe, select one or more engines, and run them for separate outputs. Open a MIDI on the Score tab, adjust cleanup settings, preview or double-click notes to edit them, and export MIDI or MusicXML. The cleanup operates in beats, assumes a constant export tempo, and does not preserve MIDI controllers, tempo maps, or instrument assignments. Keep your original MIDI.

MuScriptor weights require accepting the model license on Hugging Face and logging in (or setting HF_TOKEN); they are CC BY-NC 4.0; check upstream model licenses and access conditions before use. MT3-Infer wraps third-party implementations with differing licenses. Basic Pitch is best suited to a single instrument; Transkun targets piano. Model availability and supported devices vary by platform. Basic Pitch's standard Windows runtime is CPU-oriented. MuScriptor and MT3 may need additional platform-specific dependencies or gated model access.

Output and downloads belong to their respective upstream projects. See [pymss](https://github.com/pymss-project/pymss), [Transkun](https://github.com/yujia-yan/transkun), [Basic Pitch](https://github.com/spotify/basic-pitch), [MuScriptor](https://github.com/muscriptor/muscriptor), and [MT3-Infer](https://github.com/openmirlab/mt3-infer).

On native Windows, Transkun installation currently requires Microsoft C++ Build Tools to compile its ncls dependency. Some catalog entries do not declare their stem names, so their outputs cannot be preselected.
