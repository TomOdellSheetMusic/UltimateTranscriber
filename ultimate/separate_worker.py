"""Run pymss in its own environment, keeping only selected stem outputs."""
import sys
import time
import re
from pymss.model_download import download_model

def download_with_progress(model):
    last_update = 0.0
    last_file = ''
    started = 0.0
    initial_done = 0
    def report(done, total, message):
        nonlocal last_update, last_file, started, initial_done
        now = time.monotonic()
        # aria2 may append its own changing speed to the message.
        message = re.sub(r' \([^()]+/s\)$', '', message)
        filename = re.sub(r'^Download(?:ing|ed) ', '', message)
        if filename != last_file or done < initial_done:
            last_file, started, initial_done, last_update = filename, now, done, 0.0
        if (not total or done < total) and last_update and now - last_update < 1:
            return
        last_update = now
        elapsed = now - started
        speed = (done - initial_done) / elapsed if elapsed > 0 else 0
        if speed > 0 and (not total or done < total):
            units = ('B/s', 'KiB/s', 'MiB/s', 'GiB/s')
            scaled = speed
            unit = 0
            while scaled >= 1024 and unit < len(units) - 1:
                scaled /= 1024; unit += 1
            message += f' · {scaled:.1f} {units[unit]}'
            if total:
                seconds = max(0, int((total - done) / speed))
                eta = f'{seconds // 3600}:{seconds % 3600 // 60:02}:{seconds % 60:02}' if seconds >= 3600 else f'{seconds // 60}:{seconds % 60:02}'
                message += f' · ETA {eta}'
        print(f'\nUT_PROGRESS|{done}|{total}|{message}', flush=True)
    print('\nUT_PROGRESS|0|0|Preparing download', flush=True)
    download_model(model, progress_callback=report)

if len(sys.argv) == 3 and sys.argv[1] == '--download':
    download_with_progress(sys.argv[2])
    sys.exit(0)

from pymss import MSSeparator
from pymss.model_registry import resolve_model

model, audio, output, device, *stems = sys.argv[1:]
stores = {name: output for name in stems} if stems else output
last_update = 0.0
active_device = "loading"

def progress(done, total, message):
    global last_update
    now = time.monotonic()
    if done < total and now - last_update < 1:
        return
    last_update = now
    print(f'\nUT_PROGRESS|{done}|{total}|{message or "Separating audio"} ({active_device})', flush=True)

print('Loading model and audio. The first inference step can take a while, especially on CPU.', flush=True)
try:
    resolve_model(model, require_supported=True, require_exists=True)
    print('Using locally available model files; no model download is needed.', flush=True)
except FileNotFoundError:
    print('Model files are missing; downloading them now.', flush=True)
    download_with_progress(model)
    print('\nUT_PROGRESS|0|0|Loading model', flush=True)
with MSSeparator.from_model_name(model, download=False, device=device, output_format='wav', store_dirs=stores, progress_callback=progress) as separator:
    active_device = str(separator.device).upper()
    print(f'\nUT_PROGRESS|0|0|Loading audio; using {active_device}', flush=True)
    print(f'Model loaded on {active_device}. Reading audio and starting separation.', flush=True)
    processed = separator.process_folder(audio)
    if not processed:
        raise RuntimeError('pymss did not process the input audio; check the warnings above.')
print('Separation complete; selected stems were saved.', flush=True)
