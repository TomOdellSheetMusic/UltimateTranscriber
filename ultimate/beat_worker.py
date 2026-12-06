"""Detect musical beats and downbeats in audio with Beat This!."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request

URL = 'https://huggingface.co/MuScriptor/assets/resolve/main/beat_this-final0.ckpt'
SHA256 = '8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331'


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''): h.update(chunk)
    return h.hexdigest()


def checkpoint(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and sha256(path) == SHA256: return
    partial = path.with_suffix('.download')
    print('Downloading the Beat This! beat tracker...', flush=True)
    with urllib.request.urlopen(URL, timeout=120) as response, partial.open('wb') as output:
        total = int(response.headers.get('Content-Length') or 0); done = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk: break
            output.write(chunk); done += len(chunk)
            if total: print(f'UT_PROGRESS|{done}|{total}|Downloading beat tracker', flush=True)
    if sha256(partial) != SHA256: raise RuntimeError('Beat This! checkpoint failed SHA-256 verification.')
    os.replace(partial, path)


def main():
    import imageio_ffmpeg
    import soundfile
    import torch
    from beat_this.inference import Audio2Beats
    audio, model, choice = sys.argv[1:4]
    model = Path(model); checkpoint(model)
    if choice == 'auto': choice = 'cuda' if torch.cuda.is_available() else 'cpu'
    if choice not in ('cpu', 'cuda', 'mps'): raise ValueError(f'Beat This! does not support device {choice}; choose Auto, CPU or CUDA.')
    if choice == 'cuda' and not torch.cuda.is_available(): raise RuntimeError('CUDA is not available for Beat This!; choose CPU or install compatible NVIDIA drivers.')
    print(f'UT_PROGRESS|0|0|Detecting beats on {choice.upper()}; this can take several minutes', flush=True)
    with tempfile.TemporaryDirectory(prefix='ultimate-beats-') as folder:
        wav = str(Path(folder)/'audio.wav')
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-i', audio, '-vn', '-ac', '1', '-ar', '22050', wav], check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        signal, sample_rate = soundfile.read(wav, dtype='float32')
        beats, downbeats = Audio2Beats(checkpoint_path=str(model), device=choice)(signal, sample_rate)
    print('UT_RESULT|' + json.dumps({'beats': beats.tolist(), 'downbeats': downbeats.tolist()}), flush=True)


if __name__ == '__main__':
    try: main()
    except Exception as exc:
        print('ERROR: ' + str(exc), flush=True)
        raise
