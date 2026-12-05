"""Run Transkun with its own FFmpeg binary and packaged checkpoint."""
import subprocess
import sys
import tempfile
from pathlib import Path

import imageio_ffmpeg
import torch

source, destination, device = sys.argv[1:]
if device == 'auto':
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
print(f'Transkun is using {device.upper()}. Preparing audio...', flush=True)
with tempfile.TemporaryDirectory(prefix='ultimate-transkun-') as folder:
    wav = Path(folder) / 'input.wav'
    command = [imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-i', source, '-vn', '-c:a', 'pcm_s16le', str(wav)]
    subprocess.run(command, check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    from transkun import transcribe
    sys.argv = ['transkun', str(wav), destination, '--device', device]
    print('Audio prepared. Transcribing piano...', flush=True)
    transcribe.main()
print('Transcription saved.', flush=True)
