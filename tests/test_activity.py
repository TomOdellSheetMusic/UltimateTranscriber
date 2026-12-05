import sys,time,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from ultimate import backends
from ultimate.app import App

class ActivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        cls.application=QApplication.instance() or QApplication([])

    def test_activity_is_separate_from_diagnostic_window(self):
        w=App(); w.log('verbose backend diagnostic\n'); w.add_activity('Processing audio')
        self.application.processEvents()
        self.assertIn('verbose backend diagnostic',w.logview.toPlainText())
        self.assertNotIn('verbose backend diagnostic',w.activity_view.toPlainText())
        self.assertIn('Processing audio',w.activity_view.toPlainText())
        self.assertTrue(w.log_window.isWindow())
        self.assertTrue(w.log_window.windowFlags() & Qt.WindowType.WindowMinMaxButtonsHint)
        w.close()

    def test_transkun_uses_inference_dependencies_without_ncls(self):
        commands=backends.setup_commands('transkun'); flattened=[arg for command in commands for arg in command]
        self.assertNotIn('ncls',flattened)
        self.assertIn('--no-deps',flattened)
        self.assertIn('imageio-ffmpeg',flattened)
        with patch.object(backends, 'transkun_torch_backend', return_value='cu128'):
            gpu_commands=backends.setup_commands('transkun')
        self.assertTrue(any('cu128' in command for command in gpu_commands))
        command=backends.command_for('Transkun','input.mp3','output.mid','auto')
        self.assertTrue(command[1].endswith('transkun_worker.py'))
        self.assertEqual(command[-1],'auto')

    def test_transcription_prepares_missing_engine_automatically(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            audio=Path(folder)/'input.wav'; audio.write_bytes(b'audio')
            w=App(); w.audio_path=str(audio); w.output_path=folder; w.model_checks['Transkun'].setChecked(True)
            calls=[]
            with patch.object(w,'backend_available',return_value=False), patch.object(backends,'setup_commands',return_value=[['prepare-transkun']]), patch.object(backends,'run',side_effect=lambda cmd,*args,**kw:calls.append(cmd)):
                w.run_transcription(); deadline=time.monotonic()+5
                while w.busy and time.monotonic()<deadline:
                    self.application.processEvents(); time.sleep(.02)
                self.assertFalse(w.busy)
                self.assertEqual(calls[0],['prepare-transkun'])
                self.assertIn('transkun_worker.py',calls[1][1])
                self.assertIn('Preparing transkun',w.activity_view.toPlainText())
            w.close()

if __name__ == '__main__': unittest.main()
