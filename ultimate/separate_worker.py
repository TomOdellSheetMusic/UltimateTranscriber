"""Run pymss in its own environment, keeping only selected stem outputs."""
import sys
from pymss import MSSeparator

model, audio, output, device, *stems = sys.argv[1:]
stores = {name: output for name in stems} if stems else output
with MSSeparator.from_model_name(model, download=True, device=device, output_format='wav', store_dirs=stores) as separator:
    processed = separator.process_folder(audio)
    if not processed:
        raise RuntimeError('pymss did not process the input audio')
