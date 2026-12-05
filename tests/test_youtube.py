import json, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from ultimate import backends, youtube
from ultimate.app import App

class YouTubeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        cls.application=QApplication.instance() or QApplication([])

    def test_video_links_and_playlist_rejection(self):
        for link in ['youtube.com/watch?v=jNQXAC9IVRw','https://youtu.be/jNQXAC9IVRw','https://music.youtube.com/watch?v=jNQXAC9IVRw','https://youtube.com/shorts/jNQXAC9IVRw']:
            self.assertTrue(youtube.normalize_video_url(link).startswith('https://'))
        for link in ['', 'http://youtube.com/watch?v=abc', 'https://youtube.com/playlist?list=abc','https://youtube.com.evil.test/watch?v=abc','https://user:pass@youtube.com/watch?v=abc']:
            with self.assertRaises(ValueError): youtube.normalize_video_url(link)

    def test_updates_are_independent_of_model_environments(self):
        command=backends.youtube_update_command()
        self.assertIn(str(backends.python_for('youtube')),command)
        self.assertIn('--upgrade',command)
        self.assertIn('yt-dlp[default]',command)
        self.assertNotIn('torch',command)
        setup=[arg for cmd in backends.setup_commands('youtube') for arg in cmd]
        self.assertIn('deno',setup); self.assertIn('imageio-ffmpeg',setup)

    def test_structured_worker_result(self):
        import sys
        result=[]; logs=[]
        backends.Job().run([sys.executable,'-c','print(\'UT_RESULT|{"audio":"file.wav"}\')'],logs.append,result=result.append)
        self.assertEqual(result,[{'audio':'file.wav'}])

    def test_download_result_becomes_selected_audio(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends,'ROOT',Path(folder)):
            root=Path(folder); out=root/'downloads'; out.mkdir(); audio=out/'video.wav'; audio.write_bytes(b'fake')
            window=App(); window.locations['audio']='previous-local-folder'
            def run(command, log, **kwargs): kwargs['result']({'audio':str(audio)})
            with patch.object(window,'prepare_backend'), patch.object(backends,'run',side_effect=run):
                window.download_youtube('https://youtu.be/abc',out)
                deadline=time.monotonic()+5
                while window.busy and time.monotonic()<deadline:
                    self.application.processEvents(); time.sleep(.02)
                self.application.processEvents()
                self.assertFalse(window.busy)
                # Windows may return the long path for a file created via an 8.3 path.
                self.assertTrue(Path(window.audio_path).samefile(audio))
                self.assertEqual(window.locations['audio'],'previous-local-folder')
                self.assertIn('ready to use',window.activity_view.toPlainText())
            window.close()

if __name__ == '__main__': unittest.main()
