import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QFileDialog
from ultimate import backends, score
from ultimate.app import App

class SettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        cls.application = QApplication.instance() or QApplication([])

    def test_locations_and_theme_are_independent_and_persistent(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            root = Path(folder)
            for name in ('audio','midi-in','midi-out','xml-out'): (root/name).mkdir()
            midi = root/'midi-in'/'input.mid'; score.save_midi([score.Note(60,0,1,80)], midi)
            window = App(); window.theme='Dark'; window.save_preferences()
            with patch.object(QFileDialog,'getOpenFileName',return_value=(str(root/'audio'/'song.wav'),'')):
                window.choose_audio()
            with patch.object(QFileDialog,'getOpenFileName',return_value=(str(midi),'')):
                window.open_midi()
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(root/'midi-out'/'score.mid'),'')):
                window.export(False)
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(root/'xml-out'/'score.musicxml'),'')):
                window.export(True)
            window.close(); restored = App()
            self.assertEqual(restored.theme, 'Dark')
            self.assertEqual(restored.locations['audio'], str(root/'audio'))
            self.assertEqual(restored.audio_path, str(root/'audio'/'song.wav'))
            self.assertEqual(restored.locations['midi_input'], str(root/'midi-in'))
            self.assertEqual(restored.locations['midi_export'], str(root/'midi-out'))
            self.assertEqual(restored.locations['musicxml_export'], str(root/'xml-out'))
            with patch.object(QFileDialog,'getOpenFileName',return_value=('', '')) as dialog:
                restored.choose_audio()
                self.assertEqual(dialog.call_args.args[2], str(root/'audio'))
            restored.close()

    def test_unavailable_network_audio_is_remembered(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            network_audio = r'\\server\music\song.wav'
            window = App()
            with patch.object(QFileDialog, 'getOpenFileName', return_value=(network_audio, '')):
                window.choose_audio()
            with self.assertRaisesRegex(ValueError, 'network share'):
                window.require_audio()
            window.close()
            restored = App()
            self.assertEqual(restored.audio_path, network_audio)
            self.assertEqual(restored.overview_source.text(), network_audio)
            restored.close()

    def test_music_to_midi_cli_arguments(self):
        command=backends.command_for('Music-to-MIDI - MIROS','song.wav',Path('out')/'song.mid','cuda',music_to_midi_cli='MusicToMidiCLI.exe')
        self.assertEqual(command[:5], ['MusicToMidiCLI.exe','convert','song.wav','--backend','miros'])
        self.assertIn('--output',command)

if __name__ == '__main__': unittest.main()
