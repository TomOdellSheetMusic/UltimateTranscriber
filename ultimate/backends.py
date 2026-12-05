from pathlib import Path
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
RUNTIMES = ROOT / ".runtimes"
PACKAGES = {
    "pymss": "pymss",
    "transkun": "transkun",
    "basic-pitch": "basic-pitch",
    "muscriptor": "muscriptor",
    "mt3": "mt3-infer[torch] @ git+https://github.com/openmirlab/mt3-infer.git",
}

def python_for(name):
    return RUNTIMES / name / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

def executable(name, command):
    return python_for(name).parent / (command + (".exe" if os.name == "nt" else ""))

def setup_commands(name):
    # uv can acquire a supported interpreter even when the desktop uses a newer Python.
    python = str(python_for(name))
    return [[sys.executable, "-m", "uv", "venv", "--python", "3.11", str(RUNTIMES / name)],
            [sys.executable, "-m", "uv", "pip", "install", "--python", python, PACKAGES[name]]]

def command_for(model, audio, output, device):
    audio, output = str(audio), str(output)
    if model == "Transkun":
        return [str(executable("transkun", "transkun")), audio, output, "--device", "cpu" if device == "auto" else device]
    if model == "Basic Pitch":
        return [str(executable("basic-pitch", "basic-pitch")), str(Path(output).parent), audio]
    if model.startswith("MuScriptor"):
        size = model.split()[-1].lower()
        return [str(executable("muscriptor", "muscriptor")), "transcribe", audio, "--model", size, "--output", output, "--device", device]
    variants = {"MR-MT3": "mr_mt3", "MT3 PyTorch": "mt3_pytorch", "YourMT3": "yourmt3"}
    return [str(executable("mt3", "mt3-infer")), "transcribe", audio, "-o", output, "-m", variants[model], "--device", device]

def run(command, log):
    log("$ " + subprocess.list2cmdline(command) + "\n")
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", bufsize=1, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for line in process.stdout:
        log(line)
    code = process.wait()
    if code:
        raise RuntimeError(f"Command failed with exit code {code}. See the activity log above.")

