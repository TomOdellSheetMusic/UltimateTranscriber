from pathlib import Path
import os
import subprocess
import sys
import time
import threading
import json
import hashlib
from collections import deque

FROZEN = getattr(sys, "frozen", False)
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent.parent

def data_root(app_dir, frozen, local_app_data=None):
    """An installer marker opts in to writable per-user data; portable is the default."""
    if frozen and (app_dir / "installed.flag").is_file():
        if not local_app_data:
            raise RuntimeError("LOCALAPPDATA is required for an installed build.")
        return Path(local_app_data) / "UltimateTranscriber"
    return app_dir

ROOT = data_root(APP_DIR, FROZEN, os.environ.get("LOCALAPPDATA"))
RESOURCES = Path(sys._MEIPASS) if FROZEN else ROOT
RUNTIMES = ROOT / ".runtimes"
PACKAGES = {
    "pymss": "pymss",
    "transkun": "transkun",
    "basic-pitch": "basic-pitch",
    "muscriptor": "muscriptor",
    "youtube": "yt-dlp[default]",
    "beat-this": "beat-this==1.1.0",
    "piano-svsep": "piano-svsep @ https://github.com/CPJKU/piano_svsep/archive/1462e7c28d7adaae033150883a7cb00238ee364a.zip",
    "score-pdf": "verovio==6.4.1",
    "duet": "duet-score @ https://github.com/wei-zeng98/DuET/archive/ba5a21466fba4c70c60e851cff65ae47c96de963.zip",
    "mt3": "mt3-infer[torch] @ https://github.com/openmirlab/mt3-infer/archive/2ea7d3ebbce9ea7bb65110a779e59ac357f2d7e4.zip",
}

def configure_portable_environment():
    """Keep backend downloads and managed interpreters beside the executable."""
    if not FROZEN:
        return
    data = ROOT / "data"
    paths = {
        "UV_CACHE_DIR": data / "cache" / "uv",
        "UV_DATA_DIR": data / "uv",
        "UV_PYTHON_INSTALL_DIR": data / "python",
        "XDG_CACHE_HOME": data / "cache",
        "HF_HOME": data / "huggingface",
        "HF_HUB_CACHE": data / "huggingface" / "hub",
        "HF_ASSETS_CACHE": data / "huggingface" / "assets",
        "MODELSCOPE_CACHE": data / "modelscope",
        "TORCH_HOME": data / "torch",
        "TORCHINDUCTOR_CACHE_DIR": data / "cache" / "torchinductor",
        "TRITON_CACHE_DIR": data / "cache" / "triton",
        "PYMSS_MODEL_DIR": data / "models" / "pymss",
        "MT3_CHECKPOINT_DIR": data / "models" / "mt3",
        "NUMBA_CACHE_DIR": data / "cache" / "numba",
        "DENO_DIR": data / "cache" / "deno",
    }
    for key, path in paths.items():
        os.environ[key] = str(path)
    os.environ["UV_NO_CONFIG"] = "1"
    os.environ["UV_PYTHON_DOWNLOADS"] = "automatic"
    os.environ["PYTHONUTF8"] = "1"
    repair_moved_environments(data / "python")


def repair_moved_environments(python_dir):
    """Point existing virtual environments to their moved managed Python."""
    for cfg in RUNTIMES.glob("*/pyvenv.cfg"):
        text = cfg.read_text(encoding="utf-8")
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if not line.lower().startswith("home ="):
                continue
            old_home = Path(line.split("=", 1)[1].strip())
            candidate = python_dir / old_home.name
            # Prefer the versioned directory over uv's absolute Windows junction,
            # which can still point to the old location after copying a folder.
            pattern = old_home.name.replace("-windows-", ".*-windows-")
            candidate = next((p for p in python_dir.glob(pattern)
                              if (p / "python.exe").exists() and not p.is_symlink()), candidate)
            if candidate != old_home and (candidate / "python.exe").exists():
                # Refresh uv's Python trampoline without removing installed packages.
                subprocess.run(uv_command() + ["venv", "--allow-existing", "--relocatable",
                               "--python", str(candidate / "python.exe"), str(cfg.parent)],
                               check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            break


def uv_command():
    return [str(RESOURCES / "uv.exe")] if FROZEN else [sys.executable, "-m", "uv"]


def python_for(name):
    return RUNTIMES / name / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

def executable(name, command):
    return python_for(name).parent / (command + (".exe" if os.name == "nt" else ""))


DUET_REVISION = '27e1ed4d66c5e36fdc656517317ffeb65e6fc58e'
DUET_FILES = {'config.json':'0ac449b9d9f7be4c689e9d4f85282aa97d3a0e2f31cd87de66cadf533acc5abc',
              'model.safetensors':'89e07104358ca55ed3c8048c3d83b224c28e4ee0aa59e76a0ab0a9189ad114e0'}


def duet_model_dir():
    return ROOT/'data'/'models'/'duet'/DUET_REVISION


def duet_model_ready():
    for name,digest in DUET_FILES.items():
        path=duet_model_dir()/name
        if not path.is_file(): return False
        with path.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=digest: return False
    return True

def transkun_torch_backend():
    """Use a CUDA index that supplies the pinned torch/torchaudio pair."""
    if sys.platform == 'darwin':
        return 'auto'
    try:
        import ctypes
        driver = ctypes.WinDLL('nvcuda.dll') if os.name == 'nt' else ctypes.CDLL('libcuda.so.1')
        return 'cu128' if driver.cuInit(0) == 0 else 'cpu'
    except (OSError, AttributeError):
        return 'cpu'


def setup_commands(name):
    # uv can acquire a supported interpreter even when the desktop uses a newer Python.
    python = str(python_for(name))
    commands = []
    if not python_for(name).exists():
        commands.append(uv_command() + ["venv", "--python", "3.11", "--relocatable"] + (["--managed-python"] if FROZEN else []) + [str(RUNTIMES / name)])
    if name == "music-to-midi-installer":
        pass
    elif name == "youtube":
        commands.append(uv_command() + ["pip", "install", "--python", python, "yt-dlp[default]", "deno", "imageio-ffmpeg"])
    elif name == "score-pdf":
        commands.append(uv_command() + ['pip','install','--python',python,'verovio==6.4.1','svglib==2.5.0','reportlab==5.1.3'])
    elif name == "piano-svsep":
        commands.append(uv_command() + ['pip','install','--python',python,'--torch-backend','cpu','torch==2.8.0','torch-geometric==2.8.0','partitura==1.8.0','torchmetrics==1.9.0','scipy','scikit-learn==1.6.0','pytorch-lightning==2.6.6','verovio==4.2.1','joblib','gitpython','tqdm','numpy','setuptools','pandas==2.2.3'])
        commands.append(uv_command() + ['pip','install','--python',python,'--find-links','https://data.pyg.org/whl/torch-2.8.0+cpu.html','torch-scatter==2.1.2+pt28cpu'])
        commands.append(uv_command() + ['pip','install','--python',python,'--no-deps','--no-build-isolation',PACKAGES[name]])
    elif name == "duet":
        commands.append(uv_command() + ['pip','install','--python',python,'--torch-backend','cpu','torch==2.8.0',PACKAGES['duet']])
    elif name == "beat-this":
        commands.append(uv_command() + ['pip', 'install', '--python', python, '--torch-backend', transkun_torch_backend(), 'beat-this==1.1.0', 'torch==2.11.0', 'torchaudio==2.11.0', 'soundfile', 'imageio-ffmpeg'])
    elif name == "transkun":
        # ncls is needed by upstream training/evaluation, not by inference.
        inference_deps = ["torch==2.11.0", "torchaudio==2.11.0", "scipy", "pretty-midi",
                          "mir-eval", "pydub", "soxr", "moduleconf", "setuptools<81", "imageio-ffmpeg"]
        commands.append(uv_command() + ["pip", "install", "--python", python, "--torch-backend", transkun_torch_backend(), *inference_deps])
        commands.append(uv_command() + ["pip", "install", "--python", python, "--no-deps", "transkun==2.0.1"])
    else:
        packages = [PACKAGES[name]] + (["numpy<2", "setuptools<81"] if name == "basic-pitch" else []) + (["transformers==4.57.6"] if name == "mt3" else [])
        commands.append(uv_command() + ["pip", "install", "--python", python] + (["--torch-backend", "auto"] if name == "pymss" else []) + packages)
    return commands

def managed_music_to_midi_cli():
    root = ROOT / 'data' / 'music-to-midi' / 'v1.11.0'
    cli = root / 'extracted' / 'MusicToMidi-Windows-GPU-App' / 'MusicToMidiCLI.exe'
    return cli if (root / '.complete').is_file() and cli.is_file() and (cli.parent / '_internal').is_dir() else None

def youtube_update_command():
    return uv_command() + ['pip', 'install', '--python', str(python_for('youtube')),
                           '--upgrade', 'yt-dlp[default]', 'deno']


def nvidia_setup_command():
    return uv_command() + ['pip', 'install', '--python', str(python_for('pymss')),
                           '--torch-backend', 'cu128', '--reinstall-package', 'torch', 'torch==2.9.1']


def gpu_check_command():
    script = ("import torch; print('PyTorch:', torch.__version__); "
              "print('CUDA runtime:', torch.version.cuda or 'not installed'); "
              "print('GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() "
              "else 'not available - check the NVIDIA driver and CUDA-enabled PyTorch')")
    return [str(python_for('pymss')), '-c', script]

def command_for(model, audio, output, device, music_to_midi_cli=""):
    audio, output = str(audio), str(output)
    if model.startswith("Music-to-MIDI - "):
        if not music_to_midi_cli:
            raise ValueError("Configure MusicToMidiCLI.exe in Settings first.")
        backend = {"Music-to-MIDI - YourMT3+": "yourmt3", "Music-to-MIDI - MIROS": "miros"}[model]
        return [music_to_midi_cli, "convert", audio, "--backend", backend, "--output", str(Path(output).parent), "--language", "en_US"]
    if model == "Transkun":
        return [str(python_for("transkun")), str(RESOURCES / "ultimate" / "transkun_worker.py"), audio, output, device]
    if model == "Basic Pitch":
        return [str(executable("basic-pitch", "basic-pitch")), str(Path(output).parent), audio]
    if model.startswith("MuScriptor"):
        size = model.split()[-1].lower()
        return [str(executable("muscriptor", "muscriptor")), "transcribe", audio, "--model", size, "--output", output, "--device", device]
    variants = {"MR-MT3": "mr_mt3", "MT3 PyTorch": "mt3_pytorch", "YourMT3": "yourmt3"}
    return [str(executable("mt3", "mt3-infer")), "transcribe", audio, "-o", output, "-m", variants[model], "--device", device]

class JobCancelled(Exception):
    """The user stopped the current operation."""


class Job:
    def __init__(self):
        self.cancelled = threading.Event()
        self._lock = threading.Lock()
        self._process = None

    def cancel(self):
        self.cancelled.set()
        with self._lock:
            process = self._process
        if process and process.poll() is None:
            if os.name == 'nt':
                result = subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=False)
                if result.returncode and process.poll() is None: process.terminate()
            else:
                process.terminate()

    def run(self, command, log, progress=None, capture=False, result=None):
        if self.cancelled.is_set():
            raise JobCancelled()
        log('$ ' + subprocess.list2cmdline(command) + '\n')
        env = os.environ.copy()
        env['PYTHONUNBUFFERED'] = '1'
        env['PYTHONUTF8'] = '1'
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE if capture else subprocess.STDOUT,
                                   text=True, encoding='utf-8', errors='replace', bufsize=1, env=env,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        with self._lock:
            self._process = process
        if self.cancelled.is_set():
            self.cancel()
        try:
            if capture:
                output, errors = process.communicate()
                if self.cancelled.is_set(): raise JobCancelled()
                if process.returncode: raise RuntimeError(errors.strip() or f'Command failed with exit code {process.returncode}.')
                return output
            last_progress = 0.0
            error_lines = deque(maxlen=12)
            untrusted_mount = False
            for line in process.stdout:
                if 'os error 448' in line.lower(): untrusted_mount = True
                if line.strip() and ("error:" in line.lower() or "failed" in line.lower()):
                    error_lines.append(line.strip())
                if line.startswith('UT_RESULT|'):
                    if result:
                        try: result(json.loads(line.removeprefix('UT_RESULT|')))
                        except (ValueError, TypeError): log('Invalid result from worker.\n')
                    continue
                if line.startswith('UT_PROGRESS|'):
                    parts = line.strip().split('|', 3)
                    if len(parts) == 4 and progress:
                        try:
                            progress(float(parts[1]), float(parts[2]), parts[3])
                            log(f'Progress: {parts[3]} ({parts[1]}/{parts[2]})\n')
                        except ValueError: pass
                    continue
                if line.startswith('[') and '%' in line:
                    now = time.monotonic()
                    if now - last_progress < 1: continue
                    last_progress = now
                log(line)
            code = process.wait()
            if self.cancelled.is_set(): raise JobCancelled()
            if code:
                if untrusted_mount:
                    raise RuntimeError('Windows blocked a Python runtime mount point (error 448). Close UltimateTranscriber and reopen it from the Start menu, then retry. If it still fails, check your Windows security or managed-device settings; see the detailed log.')
                detail = (': ' + error_lines[-1][:400]) if error_lines else ''
                raise RuntimeError(f'Command failed with exit code {code}{detail}. Open the detailed log for more information.')
        finally:
            if process.stdout: process.stdout.close()
            if process.stderr: process.stderr.close()
            with self._lock:
                self._process = None


def run(command, log, job=None, progress=None, result=None):
    return (job or Job()).run(command, log, progress=progress, result=result)
