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

The app prepares each model engine automatically on first use. Each gets an isolated Python 3.11 environment in `.runtimes`; uv downloads Python when necessary. Installations and model downloads can require several gigabytes and internet access. Select a compatible device in Settings. PyTorch GPU support depends on the relevant engine and hardware. Consult the engine's installation instructions for your hardware.

Use Separate audio to browse the pymss catalog, then run a model. Choose listed stems to save, then select the resulting audio file in Transcribe, select one or more engines, and run them for separate outputs. The newest transcription is selected for Refine score; use the result selector to switch between models. You can also choose a MIDI on Overview or Refine score; the selection is remembered. Adjust cleanup settings, preview and edit note cells, then export MIDI or MusicXML. MIDI export preserves channel expression and the original tempo map unless you choose a constant tempo. Always keep your original MIDI.

**More cleanup options** offers fragment smoothing, quiet and short note removal, sustain-pedal tail estimates and markings, context-aware or experimental Piano SVSep hand assignment, opt-in estimates of pedal-sustained left-hand sounding durations, hand-reach simplification, triplet detection, key and tempo options, and note-review or MIDI-comparison reports. PDF export can automatically download an isolated Verovio renderer and uses an installed Chrome, Chromium or Edge to preserve vector music glyphs; alternatively it can use an existing MuseScore 4 installation. The automatic renderer checks the number of rendered pitched notes against the MusicXML, but this count does not establish musical accuracy or verify every marking. These transformations and model predictions are estimates; compare the result with your original. Piano SVSep downloads its own CPU runtime and model on first use. Its code is MIT; a separate checkpoint license was not independently confirmed. MusicXML uses the first MIDI instrument for each track; later instrument changes and time-signature changes are not currently preserved. Percussion is shown as pitched notation rather than a full drum score.

For audio-based bar alignment, select the original matching audio, open its MIDI under Refine score, and choose **Align bars to selected audio**. The first run downloads Beat This!, PyTorch and its checkpoint into app data. Auto detects 3/4 or 4/4; alternatively choose a meter and optionally enter a known first downbeat in seconds. Detected beats map the MIDI's original tempo-based timing to bars, and the aligned MIDI and MusicXML include a playback tempo map. If detection is unreliable, an explicitly flagged constant-tempo estimate is used; review the bar lines and set a meter or downbeat manually when needed. The MIDI and selected audio must have matching start times. Use **Clear alignment** to return to the original MIDI timing. The original file is never modified. The editable score title defaults to the MIDI filename.

MuScriptor weights require accepting the model license on Hugging Face and logging in (or setting HF_TOKEN); they are CC BY-NC 4.0; check upstream model licenses and access conditions before use. MT3-Infer wraps third-party implementations with differing licenses. Basic Pitch is best suited to a single instrument; Transkun targets piano. Model availability and supported devices vary by platform. Basic Pitch's standard Windows runtime is CPU-oriented. MuScriptor and MT3 may need additional platform-specific dependencies or gated model access.

Output and downloads belong to their respective upstream projects. See [pymss](https://github.com/pymss-project/pymss), [Transkun](https://github.com/yujia-yan/transkun), [Basic Pitch](https://github.com/spotify/basic-pitch), [MuScriptor](https://github.com/muscriptor/muscriptor), and [MT3-Infer](https://github.com/openmirlab/mt3-infer).

Transkun uses an inference-only environment that does not require the ncls compiler dependency; FFmpeg is provided inside that environment. Some catalog entries do not declare their stem names, so their outputs cannot be preselected.

## Appearance and file locations

Choose **Settings > Appearance > Dark** to use dark mode. The choice and the last folders used for audio input, MIDI input, MIDI export and MusicXML export are saved independently in `data/settings.json`. The output folder is saved separately.

The selected audio file is remembered across restarts, including an SMB path. If its network share is disconnected, the path stays selected so it can be used after reconnecting; tasks report an error until the file is accessible again.

## Music-to-MIDI workflows

[Music-to-MIDI](https://github.com/mason369/music-to-midi) is a separate application which combines multiple models. Its YourMT3+ and MIROS workflows automatically download and extract its pinned official Windows GPU release on first use. The download is 26.71 GiB and requires additional extraction space and compatible NVIDIA CUDA hardware. All files remain in the portable data folder, including partial downloads for resuming. You can optionally select an existing `MusicToMidiCLI.exe` in Settings. Select `auto` or `cuda` as the device. The CLI writes results in the selected output folder, in its own job subfolders. The package includes components with non-commercial and unclear license terms; see [MODEL_LICENSES.md](MODEL_LICENSES.md) and upstream notices.

## Windows installer and release builds

The single-file setup installs for the current Windows user, with an optional desktop shortcut and no administrator access. The installed app stores runtimes, caches, models, settings and outputs under `%LOCALAPPDATA%\UltimateTranscriber`. Upgrades and uninstall preserve this folder; delete it manually if you want to remove downloaded models and user data. The separate portable distribution continues to store its data beside the executable.

Setup offers to start UltimateTranscriber when it finishes; the option is checked by default. It asks the Windows desktop shell to start the app so the app does not inherit the installer's RedirectionGuard restriction on uv's Python runtime junctions. If the Windows desktop shell is unavailable, start the app from the Start menu. If error 448 persists after starting from the Start menu, Windows or managed-device security settings may also block the runtime; use the detailed log to diagnose it.

To build the installer, first build a clean portable directory, install [Inno Setup 6](https://jrsoftware.org/isdl.php), and run `powershell -ExecutionPolicy Bypass -File build-installer.ps1 -Version 0.1.0`. The script rejects a source distribution containing user data. Use `-PortableDir`, `-Destination` and `-Compiler` to select other paths.

The GitHub Actions Windows workflow tests the app, builds the installer and portable ZIP, checks installation and data-preserving uninstall, and uploads both files with SHA-256 checksums. Successful builds on the default branch update one rolling **nightly** prerelease and move its `nightly` tag to that commit. Builds run on default-branch pushes, nightly at 02:17 UTC, or manually on the default branch. Pull requests and other branches produce workflow artifacts without publishing; version tags do not create releases. The nightly files have stable names, and an older build cannot replace a newer default-branch commit. GitHub may briefly remove an old asset while its replacement uploads. Existing releases under other tags are left alone.

The builds are unsigned; Windows SmartScreen may show a warning until a code-signing certificate and signing process are configured. Review the third-party distribution obligations in [MODEL_LICENSES.md](MODEL_LICENSES.md). Inno Setup's license must permit your intended build use, including commercial use where applicable.

## Application updates

Open **Updates** to check the Nightly channel. Windows builds also check automatically after launch and download a newer nightly in the background. Downloads are stored under the app's `data/updates` folder and verified against GitHub's SHA-256 asset digest. For an installed copy, choose **Install update** when ready; this closes the app and opens setup. For a portable copy, choose **Open download folder** and extract the ZIP over the application files while preserving your data. Stable is shown but unavailable until a stable release channel exists. Development builds without GitHub build metadata cannot identify their current commit and will offer the latest nightly.

For NVIDIA users, the separation page offers **Set up NVIDIA GPU** and **Check GPU**. The setup downloads a CUDA-enabled PyTorch build into the pymss runtime; a compatible NVIDIA driver and sufficient disk space are required. Choose Auto or CUDA in Settings. Auto reports the device actually used and can still select CPU if the driver or runtime is unavailable.

## Separation models offline

The separation browser has Downloaded and Available lists. It caches the pymss catalog under `data/pymss-catalog.json` and checks for all required local model files on each visit. The first list refresh reads the catalog bundled with your installed pymss engine; it does not require the internet. Use Refresh model lists after updating pymss or changing registered models. Downloaded models run without a model download or network connection; missing model files require a download.

## First-use setup and logs

The application prepares its model runtime and downloads weights automatically when a workflow needs them. Transkun uses a bundled FFmpeg binary and does not need system FFmpeg or Microsoft C++ Build Tools. Internet access and disk space are still needed for the initial downloads; the separate Music-to-MIDI integration has its own distribution and GPU requirements. Model-specific access conditions such as MuScriptor's Hugging Face license acceptance still apply.

The status area shows the current task, its latest step, and progress. When a task fails, **Copy error details** copies that task's full diagnostic output and exception details. Open detailed log launches an independent, resizable diagnostic window with minimize, maximize and close controls. The log window retains the most recent 20,000 lines for the current session and can be saved to a text file.

## YouTube links

Use **YouTube link** or **Import YouTube link** to download one video as WAV and select it as the current audio. By default the WAV goes into `outputs/YouTube`; its folder is remembered separately. The app installs yt-dlp, its JavaScript challenge components, Deno and FFmpeg in an isolated runtime on first use. Use **Update YouTube downloader** to update yt-dlp and Deno without updating the app or model runtimes. Downloads need internet; YouTube can change access requirements, and private, age-restricted, region-blocked or rate-limited videos may not work.

## Score notation options

Under **Refine score ? More cleanup options**, you can choose context-aware hand assignment, opt-in left-hand sounding-length estimates from sustain pedal, sustain-pedal markings, and whether to clarify supported 4/4 midpoint crossings and multiple-dotted notes using ties. The rhythm pass runs after voice assignment and verifies that the logical pitched events are unchanged; unsupported notation is left for review. An optional short-pedal display filter hides presses shorter than 3/8 of a quarter-note beat. Their transitions remain as MusicXML playback directions, but the printed score omits them; turn the option off to print every detected pedal mark. Three rest controls are available: hide filler rests in otherwise empty voices, hide secondary rests covered throughout by another voice, or **hide all rests outside the first voice on each staff**. The last option overrides the first two. Hidden rests remain in the MusicXML for timing; they may still be musically meaningful. Complete empty opening bars can also be removed with an explicit option, which shifts the output's playback start. The original MIDI stays unchanged. Performance-tempo and score-display tempo settings are separate; review any constant-tempo output against the recording. The both-hands pedal sounding-length experiment is not an application option.

The same options panel can learn a duration-style profile from a finished MuseScore 2/3 piano score and its corresponding MIDI and audio beat grid. Test the profile on a different finished score before using it. The draft action creates a separate MusicXML and a JSON list of duration changes; it does not overwrite the source or preview. Profiles that do not pass the independent quality gate require an explicit experimental override. The reference reader currently accepts only two-staff, constant-4/4 scores without tuplets or grace notes. The gate measures a limited set of matched attacks and does not establish overall transcription accuracy.

The experimental DuET review workflow sets up its own isolated CPU runtime and downloads pinned model weights. Choose **Download and prepare DuET model** (about 409 MiB of weights plus runtime and dependencies), then **Generate DuET predictions for the open MIDI**, followed by **Create AI duration review draft from DuET predictions**. Prediction generation also prepares the model automatically if needed. The draft checks note identities and uses only locally supported right-hand duration suggestions, leaving left-hand durations and all pitch and onset events unchanged. It writes a JSON change report and requires review. DuET model weights are distributed under CC BY-NC 4.0: attribution is required and use must be noncommercial. See the [DuET model card](https://huggingface.co/Wayne42/DuET). This experiment is not a finished-score generator.

## Sheet music library

Open **Organize sheets**, choose a source folder, then choose a different parent folder for the new `Sheet Music Library`. The tool copies supported PDF, image, MuseScore, MusicXML and MIDI files with their directory structure, verifies SHA-256 hashes, and writes `report.md` and `report.json`. It flags exact file duplicates and possible visually matching pages without removing them. PDF and image previews include annotations when rendered. Edge and blank-page warnings are rough image estimates: light pencil, colored marks and annotations can be missed, and matching previews do not prove pages are identical. Encrypted or unreadable files are copied and reported as uninspected. For opaque, single-frame RGB or grayscale PNG pages with marks near an edge, it also creates a separate print-ready copy with a white border and verifies that the original pixels remain unchanged. Other formats are not altered. Originals are never modified. MusicXML analysis flags measures with notes written as 64ths or shorter for review; these may be intentional. The optional MuseScore layout candidate removes simple forced system breaks, keeps page breaks, and checks the remaining XML and archive members. Compare each candidate visually against its original, especially page turns, before using it. The tool does not recognize notes in scans, deskew, re-engrave, remove artifacts, detect page-turn opportunities, or establish musical correctness; review scores manually.
