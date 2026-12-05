"""Run pymss in its own environment, keeping only selected stem outputs."""
import sys
import time
from pymss import MSSeparator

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
with MSSeparator.from_model_name(model, download=True, device=device, output_format='wav', store_dirs=stores, progress_callback=progress) as separator:
    active_device = str(separator.device).upper()
    print(f'\nUT_PROGRESS|0|0|Loading audio; using {active_device}', flush=True)
    print(f'Model loaded on {active_device}. Reading audio and starting separation.', flush=True)
    processed = separator.process_folder(audio)
    if not processed:
        raise RuntimeError('pymss did not process the input audio; check the warnings above.')
print('Separation complete; selected stems were saved.', flush=True)
