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

    def test_export_applies_all_secondary_rests_and_midpoint_option(self):
        fixture = ('<score-partwise><part><measure>'
                   '<note><rest/><voice>1</voice><staff>1</staff></note>'
                   '<note><rest/><voice>2</voice><staff>1</staff></note>'
                   '<note><pitch><step>C</step><octave>4</octave></pitch><voice>2</voice><staff>1</staff></note>'
                   '</measure></part></score-partwise>')
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            window=App(); self.addCleanup(window.close)
            window.hide_all_secondary_rests_check.setChecked(True)
            window.clarify_meter_check.setChecked(False)
            target=Path(folder)/'result.musicxml'
            def fake_save(notes,path,*args,**kwargs): Path(path).write_text(fixture,encoding='utf-8')
            with patch.object(score,'save_musicxml',side_effect=fake_save) as save:
                window.write_score_xml([score.Note(60,0,1,80)],target)
            self.assertFalse(save.call_args.kwargs['clarify_meter'])
            notes=ET.parse(target).findall('.//note')
            self.assertIsNone(notes[0].get('print-object'))
            self.assertEqual(notes[1].get('print-object'),'no')
            self.assertIsNone(notes[2].get('print-object'))

    def test_duet_draft_exports_review_copy_and_change_report(self):
        import threading
        from types import SimpleNamespace
        import numpy as np
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            root=Path(folder); midi=root/'input.mid'; prediction=root/'predictions'; prediction.mkdir()
            score.save_midi([score.Note(60+i%8,i,.5,80,0,0) for i in range(24)],midi)
            raw=score.read_midi(midi)
            rows=np.array([[n.pitch,n.start,1,0] for n in raw],dtype=float)
            np.savez(prediction/'score.npz',notes=rows)
            (prediction/'notes.json').write_text(json.dumps([{'input_id':i,'pitch':n.pitch} for i,n in enumerate(raw)]))
            (prediction/'report.json').write_text(json.dumps({'status':'complete','input_coverage':1.0,'midi_input_cleanup':{'nonpositive_duration_notes':0,'unmatched_note_off_events':0,'unclosed_note_on_events':0,'input_note_on_events':len(raw),'retained_notes':len(raw)}}))
            window=App(); self.addCleanup(window.close); window.midi_path=str(midi); window.notes=raw; window.hands_assigned=True
            window.job=SimpleNamespace(cancelled=threading.Event())
            baseline=[score.Note(n.pitch,n.start,n.duration,n.velocity,int(i%3==0),n.channel) for i,n in enumerate(raw)]
            target=root/'draft.musicxml'
            with patch.object(window,'collect_preview_notes',return_value=baseline), patch.object(window,'task',side_effect=lambda fn,*args:fn()), patch.object(QFileDialog,'getExistingDirectory',return_value=str(prediction)), patch.object(QFileDialog,'getSaveFileName',return_value=(str(target),'')):
                window.duet_duration_draft()
            self.assertTrue(target.exists())
            changes=json.loads((root/'draft - changes.json').read_text())
            self.assertGreater(len(changes['changes']),0)
            self.assertEqual(len(score.read_midi(midi)),24)

    def test_duet_prediction_prepares_managed_model_without_executable_dialog(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends,'ROOT',Path(folder)):
            root=Path(folder); midi=root/'song.mid'; midi.write_bytes(b'midi')
            window=App(); self.addCleanup(window.close); window.midi_path=str(midi)
            calls=[]
            def execute(command,*args,**kwargs):
                calls.append(command); output=Path(command[command.index('-o')+1]); output.mkdir()
                for name in ('score.npz','notes.json','report.json'): (output/name).write_bytes(b'x')
            with patch.object(window,'prepare_duet') as prepare, patch.object(window,'task',side_effect=lambda fn,*args:fn()), patch.object(backends,'run',side_effect=execute), patch.object(QFileDialog,'getExistingDirectory',return_value=str(root)), patch.object(QFileDialog,'getOpenFileName') as prompt:
                window.generate_duet_predictions()
            prepare.assert_called_once(); prompt.assert_not_called()
            self.assertIn('--offline',calls[0]); self.assertEqual(calls[0][calls[0].index('--model')+1],str(backends.duet_model_dir()))

    def test_duet_prepare_downloads_missing_model_and_checks_result(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends,'ROOT',Path(folder)):
            window=App(); self.addCleanup(window.close); calls=[]
            with patch.object(window,'prepare_backend') as prepare, patch.object(backends,'duet_model_ready',side_effect=[False,True]), patch.object(backends,'run',side_effect=lambda cmd,*args,**kwargs:calls.append(cmd)):
                window.prepare_duet()
            prepare.assert_called_once_with('duet')
            self.assertEqual(len(calls),1)
            self.assertTrue(calls[0][1].endswith('duet_download_worker.py'))
            self.assertIn(backends.DUET_REVISION,calls[0])

    def test_piano_pedal_option_places_timed_transitions_once(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            window=App(); self.addCleanup(window.close)
            window.hands_assigned=True; window.pedal_marks_check.setChecked(True)
            window.preview_events=[(.25,mido.Message('control_change',control=64,value=127)),(1.5,mido.Message('control_change',control=64,value=0))]
            output=Path(folder)/'pedal.musicxml'
            window.write_score_xml([score.Note(72,0,1,80,0),score.Note(48,0,2,80,1)],output)
            root=ET.parse(output); pedals=root.findall('.//pedal')
            self.assertEqual([x.get('type') for x in pedals],['start','stop'])
            self.assertEqual([x.findtext('offset') for x in root.findall('.//direction') if x.find('direction-type/pedal') is not None],['2520','15120'])

    def test_unrepresentable_pedal_transition_does_not_replace_destination(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            window=App(); self.addCleanup(window.close)
            window.hands_assigned=True; window.pedal_marks_check.setChecked(True)
            window.hide_empty_voice_rests_check.setChecked(False); window.hide_covered_voice_rests_check.setChecked(False)
            window.preview_events=[(0,mido.Message('control_change',control=64,value=127)),(20,mido.Message('control_change',control=64,value=0))]
            output=Path(folder)/'existing.musicxml';output.write_text('existing')
            with self.assertRaisesRegex(ValueError,'outside the score'):
                window.write_score_xml([score.Note(72,0,1,80,0),score.Note(48,0,1,80,1)],output)
            self.assertEqual(output.read_text(),'existing')

    def test_trim_opening_option_updates_preview_and_controller_positions(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            path=Path(folder)/'input.mid'
            events=[(2,mido.Message('control_change',control=64,value=127)),(9,mido.Message('control_change',control=64,value=0))]
            score.save_midi([score.Note(60,8.5,1,80)],path,expression_events=events,tempo_map=[(0,500000),(4,600000),(10,550000)])
            window=App(); self.addCleanup(window.close); window.load_midi(str(path))
            window.trim_opening_bars_check.setChecked(True); window.preview()
            self.assertAlmostEqual(float(window.notes_table.item(0,1).text()),.5)
            self.assertEqual([x[0] for x in window.preview_events],[0,1])
            self.assertEqual(window.preview_tempos,[(0,600000),(2,550000)])
            self.assertAlmostEqual(score.read_midi(path)[0].start,8.5)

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
