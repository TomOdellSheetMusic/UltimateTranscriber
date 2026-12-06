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
        self.assertNotIn('verbose backend diagnostic',w.activity_detail.text())
        self.assertIn('Processing audio',w.activity_detail.text())
        self.assertTrue(w.log_window.isWindow())
        self.assertTrue(w.log_window.windowFlags() & Qt.WindowType.WindowMinMaxButtonsHint)
        w.open_log(); self.application.processEvents(); self.assertTrue(w.log_window.isVisible())
        w.log_window.close(); self.application.processEvents(); self.assertFalse(w.log_window.isVisible())
        w.close()

    def test_separation_prepares_missing_pymss_on_first_visit(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            w=App(); self.assertFalse(w.catalog_requested)
            with patch.object(backends, 'executable', return_value=Path(folder)/'missing.exe'), patch.object(w,'install') as install:
                w.navigate(1)
                install.assert_called_once_with('pymss')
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
                self.assertIn('Finished: Transcribing audio',w.status.text())
            w.close()

    def test_copy_error_includes_full_task_log_and_traceback(self):
        w=App()
        def fail():
            w.log('Backend detail before failure\n')
            raise RuntimeError('A useful failure')
        w.task(fail,'Test failure'); deadline=time.monotonic()+5
        while w.busy and time.monotonic()<deadline:
            self.application.processEvents(); time.sleep(.02)
        self.application.processEvents()
        self.assertFalse(w.busy)
        self.assertEqual(w.status.text(),'Task failed')
        self.assertTrue(w.copy_error_button.isEnabled())
        w.copy_error()
        copied=QApplication.clipboard().text()
        self.assertIn('Backend detail before failure',copied)
        self.assertIn('Traceback',copied)
        self.assertIn('A useful failure',copied)
        w.close()

    def test_selected_models_each_receive_the_same_audio(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            audio=Path(folder)/'song.wav'; audio.write_bytes(b'audio')
            w=App(); w.audio_path=str(audio); w.output_path=folder
            w.model_checks['Basic Pitch'].setChecked(True); w.model_checks['Transkun'].setChecked(True)
            calls=[]
            with patch.object(w,'prepare_backend'), patch.object(backends,'run',side_effect=lambda cmd,*args,**kw:calls.append(cmd)):
                w.run_transcription(); deadline=time.monotonic()+5
                while w.busy and time.monotonic()<deadline:
                    self.application.processEvents(); time.sleep(.02)
            self.assertEqual(len(calls),2)
            self.assertIn(str(audio), calls[0]); self.assertIn(str(audio), calls[1])
            self.assertTrue((Path(folder)/'Basic_Pitch').is_dir())
            self.assertTrue((Path(folder)/'Transkun').is_dir())
            w.close()

    def test_completed_transcription_selects_new_midi_for_cleanup(self):
        import tempfile
        from ultimate import score
        with tempfile.TemporaryDirectory() as folder, patch.object(backends,'ROOT',Path(folder)):
            audio=Path(folder)/'song.wav'; audio.write_bytes(b'audio')
            w=App(); w.audio_path=str(audio); w.output_path=folder; w.model_checks['Transkun'].setChecked(True)
            def produce(command,*args,**kwargs):
                score.save_midi([score.Note(60,0,1,80)],Path(folder)/'Transkun'/'song.mid')
            with patch.object(w,'prepare_backend'), patch.object(backends,'run',side_effect=produce):
                w.run_transcription(); deadline=time.monotonic()+5
                while w.busy and time.monotonic()<deadline:
                    self.application.processEvents(); time.sleep(.02)
                self.application.processEvents()
            self.assertEqual(w.midi_path,str(Path(folder)/'Transkun'/'song.mid'))
            self.assertEqual(w.notes_table.rowCount(),1)
            w.close()

if __name__ == '__main__': unittest.main()
