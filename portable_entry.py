import json
import subprocess
import sys
from pathlib import Path
from ultimate import backends
backends.configure_portable_environment()

if '--portable-self-test' in sys.argv:
    from ultimate import score, updates
    target = backends.ROOT / 'data' / 'self-test'
    target.mkdir(parents=True, exist_ok=True)
    notes = [score.Note(60, 0, 1, 80)]
    score.save_midi(notes, target / 'test.mid')
    score.save_musicxml(notes, target / 'test.musicxml')
    if '--test-runtime' in sys.argv:
        runtime = backends.RUNTIMES / 'self-test'
        kwargs = {'check': True, 'capture_output': True, 'text': True, 'creationflags': getattr(subprocess, 'CREATE_NO_WINDOW', 0)}
        if not (runtime / 'Scripts' / 'python.exe').exists():
            subprocess.run(backends.uv_command()+['venv','--managed-python','--relocatable','--python','3.11',str(runtime)], **kwargs)
            subprocess.run(backends.uv_command()+['pip','install','--python',str(runtime / 'Scripts' / 'python.exe'),'mido'], **kwargs)
        subprocess.run([str(runtime / 'Scripts' / 'python.exe'),'-c','import mido'], **kwargs)
    version = subprocess.run(backends.uv_command()+['--version'], capture_output=True, text=True, check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout.strip()
    (target / 'result.json').write_text(json.dumps({'uv': version, 'worker': (backends.RESOURCES / 'ultimate' / 'separate_worker.py').is_file(), 'transkun_worker': (backends.RESOURCES / 'ultimate' / 'transkun_worker.py').is_file(), 'youtube_worker': (backends.RESOURCES / 'ultimate' / 'youtube_worker.py').is_file(), 'beat_worker': (backends.RESOURCES / 'ultimate' / 'beat_worker.py').is_file(), 'midi_notes': len(score.read_midi(target / 'test.mid')), 'build_commit': updates.current_commit(backends.RESOURCES)}), encoding='utf-8')
else:
    from PySide6.QtWidgets import QApplication
    from ultimate.app import App
    application = QApplication(sys.argv)
    window = App()
    window.show()
    sys.exit(application.exec())
