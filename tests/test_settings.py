import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
import mido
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
            self.assertEqual(restored.midi_path, str(midi))
            self.assertEqual(restored.midi_label.text(), str(midi))
            self.assertEqual(restored.overview_midi.text(), str(midi))
            restored.navigate(3)
            self.assertEqual(restored.notes_table.rowCount(), 1)
            self.assertEqual(restored.locations['midi_input'], str(root/'midi-in'))
            self.assertEqual(restored.locations['midi_export'], str(root/'midi-out'))
            self.assertEqual(restored.locations['musicxml_export'], str(root/'xml-out'))
            with patch.object(QFileDialog,'getOpenFileName',return_value=('', '')) as dialog:
                restored.choose_audio()
                self.assertEqual(dialog.call_args.args[2], str(root/'audio'))
            restored.close()

    def test_transcription_result_becomes_cleanup_input(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            root=Path(folder); result=root/'result.mid'; score.save_midi([score.Note(72,0,1,80)],result)
            window=App()
            window.show_transcription_results({'paths':[str(result)],'previous':''})
            self.assertEqual(window.midi_path,str(result))
            self.assertEqual(window.overview_midi.text(),str(result))
            self.assertEqual(window.notes_table.rowCount(),1)
            self.assertEqual(window.result_picker.currentData(),str(result))
            window.close()

    def test_completed_results_do_not_override_a_changed_midi_selection(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            root=Path(folder); current=root/'current.mid'; result=root/'result.mid'
            score.save_midi([score.Note(60,0,1,80)],current); score.save_midi([score.Note(72,0,1,80)],result)
            window=App(); window.load_midi(str(current))
            window.show_transcription_results({'paths':[str(result)],'previous':'different.mid'})
            self.assertEqual(window.midi_path,str(current))
            window.use_transcription_result(0)
            self.assertEqual(window.midi_path,str(result))
            window.close()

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

    def test_score_export_contains_low_velocity_notes_and_title(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            root=Path(folder); source=root/'My piece.mid'; target=root/'cleaned.musicxml'
            score.save_midi([score.Note(60,0,.05,12)], source, bpm=90)
            window=App()
            with patch.object(QFileDialog,'getOpenFileName',return_value=(str(source),'')):
                window.open_midi()
            self.assertEqual(window.notes_table.rowCount(),1)
            self.assertEqual(window.settings['bpm'].value(),90)
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(target),'')):
                window.export(True)
            tree=ET.parse(target)
            self.assertEqual(tree.findtext('.//movement-title'),'My piece')
            self.assertTrue(tree.findall('.//note/pitch'))
            window.close()

    def test_default_midi_export_keeps_channel_pedal_and_tempos(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            source=Path(folder)/'input.mid'; target=Path(folder)/'output.mid'
            midi=mido.MidiFile(ticks_per_beat=480); track=mido.MidiTrack(); midi.tracks.append(track)
            track.append(mido.MetaMessage('set_tempo',tempo=500000,time=0))
            track.append(mido.Message('program_change',channel=2,program=3,time=0))
            track.append(mido.Message('control_change',channel=2,control=64,value=127,time=0))
            track.append(mido.Message('note_on',channel=2,note=60,velocity=80,time=0))
            track.append(mido.MetaMessage('set_tempo',tempo=600000,time=480))
            track.append(mido.Message('note_off',channel=2,note=60,velocity=0,time=480))
            track.append(mido.Message('control_change',channel=2,control=64,value=0,time=0)); midi.save(source)
            window=App()
            with patch.object(QFileDialog,'getOpenFileName',return_value=(str(source),'')): window.open_midi()
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(target),'')): window.export(False)
            result=mido.MidiFile(target); messages=[message for track in result.tracks for message in track]
            self.assertEqual([x.tempo for x in messages if x.type=='set_tempo'],[500000,600000])
            self.assertEqual([x.value for x in messages if x.type=='control_change'],[127,0])
            self.assertEqual([x.program for x in messages if x.type=='program_change'],[3])
            self.assertEqual(score.read_midi(target)[0].channel,2)
            xml=Path(folder)/'output.musicxml'
            window.xml_tempos_check.setChecked(False)
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(xml),'')): window.export(True)
            document=ET.parse(xml); instrument=document.findtext('.//midi-instrument/midi-program')
            self.assertEqual(instrument,'4')
            self.assertEqual(len(document.findall('.//sound[@tempo]')),1)
            window.close()

    def test_alignment_preview_and_clear_restore_tempo(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            root=Path(folder); source=root/'piece.mid'; audio=root/'piece.wav'
            score.save_midi([score.Note(60,2,1,80)],source,bpm=120); audio.write_bytes(b'audio')
            window=App(); window.audio_path=str(audio)
            with patch.object(QFileDialog,'getOpenFileName',return_value=(str(source),'')): window.open_midi()
            window.apply_alignment({'audio':str(audio),'midi':str(source),'data':{'beats':[0,.6,1.2,1.8,2.4,3,3.6,4.2,4.8], 'downbeats':[0,2.4,4.8]}})
            self.assertFalse(window.settings['bpm'].isEnabled())
            self.assertEqual(window.settings['bpm'].value(),100)
            self.assertEqual(window.notes_table.rowCount(),1)
            window.clear_alignment()
            self.assertFalse(window.settings['bpm'].isEnabled())
            self.assertEqual(window.settings['bpm'].value(),120)
            window.keep_tempos_check.setChecked(False)
            self.assertTrue(window.settings['bpm'].isEnabled())
            window.close()

    def test_alignment_fallback_is_applied_and_flagged(self):
        import time
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            root=Path(folder); source=root/'piece.mid'; audio=root/'piece.wav'
            score.save_midi([score.Note(60,0,1,80)],source); audio.write_bytes(b'audio')
            window=App(); window.audio_path=str(audio)
            with patch.object(QFileDialog,'getOpenFileName',return_value=(str(source),'')): window.open_midi()
            def result(command,log,**kwargs): kwargs['result']({'beats':[0,.5,1,1.3,1.8],'downbeats':[]})
            with patch.object(window,'prepare_backend'), patch.object(backends,'run',side_effect=result):
                window.align_bars(); deadline=time.monotonic()+5
                while window.busy and time.monotonic()<deadline:
                    self.application.processEvents(); time.sleep(.02)
                self.application.processEvents()
            self.assertIsNotNone(window.alignment)
            self.assertIn('uncertain',window.alignment_label.text())
            self.assertEqual(window.notes_table.rowCount(),1)
            window.close()

if __name__ == '__main__': unittest.main()
