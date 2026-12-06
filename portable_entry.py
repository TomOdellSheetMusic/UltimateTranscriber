import json
import subprocess
import sys
from pathlib import Path
from ultimate import backends
backends.configure_portable_environment()

if '--portable-self-test' in sys.argv:
    import xml.etree.ElementTree as ET
    from ultimate import score, updates
    target = backends.ROOT / 'data' / 'self-test'
    target.mkdir(parents=True, exist_ok=True)
    notes = [score.Note(60, 0, 2, 80), score.Note(64, 0, 2, 80), score.Note(67, 1, 2, 80)]
    score.save_midi(notes, target / 'test.mid')
    score.save_musicxml(notes, target / 'test.musicxml')
    document = ET.parse(target / 'test.musicxml')
    if len(document.findall('.//note/pitch')) < len(notes) or any(v.text == '0' for v in document.findall('.//note/voice')):
        raise RuntimeError('The installed app produced an empty or incompatible MusicXML score.')
    if '--test-runtime' in sys.argv:
        runtime = backends.RUNTIMES / 'self-test'
        kwargs = {'check': True, 'capture_output': True, 'text': True, 'creationflags': getattr(subprocess, 'CREATE_NO_WINDOW', 0)}
        if not (runtime / 'Scripts' / 'python.exe').exists():
            subprocess.run(backends.uv_command()+['venv','--managed-python','--relocatable','--python','3.11',str(runtime)], **kwargs)
            subprocess.run(backends.uv_command()+['pip','install','--python',str(runtime / 'Scripts' / 'python.exe'),'mido'], **kwargs)
        subprocess.run([str(runtime / 'Scripts' / 'python.exe'),'-c','import mido'], **kwargs)
    version = subprocess.run(backends.uv_command()+['--version'], capture_output=True, text=True, check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout.strip()
    (target / 'result.json').write_text(json.dumps({'uv': version, 'worker': (backends.RESOURCES / 'ultimate' / 'separate_worker.py').is_file(), 'transkun_worker': (backends.RESOURCES / 'ultimate' / 'transkun_worker.py').is_file(), 'youtube_worker': (backends.RESOURCES / 'ultimate' / 'youtube_worker.py').is_file(), 'beat_worker': (backends.RESOURCES / 'ultimate' / 'beat_worker.py').is_file(), 'svsep_worker': (backends.RESOURCES / 'ultimate' / 'svsep_worker.py').is_file(), 'pdf_worker': (backends.RESOURCES / 'ultimate' / 'pdf_worker.py').is_file(), 'midi_notes': len(score.read_midi(target / 'test.mid')), 'xml_pitches': len(document.findall('.//note/pitch')), 'build_commit': updates.current_commit(backends.RESOURCES)}), encoding='utf-8')
else:
    from PySide6.QtWidgets import QApplication
    from ultimate.app import App
    application = QApplication(sys.argv)
    window = App()
    window.show()
    sys.exit(application.exec())
