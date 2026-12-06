import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
import mido
from ultimate.score import Note, align_to_audio, fallback_audio_grid, clean, midi_timing, read_midi, save_midi, save_musicxml

class ScoreTests(unittest.TestCase):
    def test_round_trip_and_cleanup(self):
        notes = [Note(48, .12, .5, 80), Note(72, 1.13, .6, 90), Note(60, 2, .02, 10)]
        cleaned = clean(notes, min_duration=.1, min_velocity=20, grid=.25, split=60)
        self.assertEqual([(n.pitch,n.start,n.track) for n in cleaned], [(48,0,1),(72,1.25,0)])
        with tempfile.TemporaryDirectory() as folder:
            midi = Path(folder)/'score.mid'; xml = Path(folder)/'score.musicxml'
            save_midi(cleaned, midi); reread = read_midi(midi)
            self.assertEqual(sorted(n.pitch for n in reread), [48,72])
            save_musicxml(cleaned, xml)
            tree=ET.parse(xml)
            self.assertGreaterEqual(len(tree.findall('.//note/pitch')), len(cleaned))
            self.assertEqual(tree.findtext('.//movement-title'), 'score')
            self.assertNotIn('Music21 Fragment',xml.read_text(encoding='utf-8'))
            from music21 import converter
            loaded=converter.parse(str(xml))
            self.assertTrue(list(loaded.recurse().notes))

    def test_alignment_preserves_audio_time_and_tempo_changes(self):
        # MIDI at 120 BPM: note starts at 1 s; audio beats slow after 1 s.
        notes=[Note(60,2,1,80), Note(64,4,1,90)]
        beats=[0,.5,1,1.6,2.2,2.8,3.4,4,4.6]
        aligned, tempos, meter=align_to_audio(notes,[(0,500000)],beats,[0,2.2,4.6],4)
        self.assertAlmostEqual(aligned[0].start,2)
        self.assertAlmostEqual(aligned[1].start,2+1/.6)
        self.assertEqual(meter,(4,4))
        self.assertIn(600000,[tempo for _,tempo in tempos])
        with tempfile.TemporaryDirectory() as folder:
            midi=Path(folder)/'aligned.mid'; xml=Path(folder)/'aligned.musicxml'
            save_midi(aligned,midi,tempo_map=tempos,meter=meter)
            saved_tempos,saved_meter=midi_timing(midi)
            self.assertEqual(saved_meter,(4,4))
            self.assertIn(600000,[tempo for _,tempo in saved_tempos])
            save_musicxml(aligned,xml,title='My song',tempo_map=tempos,meter=meter)
            tree=ET.parse(xml)
            self.assertEqual(tree.findtext('.//movement-title'),'My song')
            self.assertGreaterEqual(len(tree.findall('.//note/pitch')),2)
            self.assertGreaterEqual(len(tree.findall('.//sound[@tempo]')),2)

    def test_manual_downbeat_and_invalid_grid(self):
        beats=[.25,.75,1.25,1.75,2.25,2.75,3.25,3.75,4.25]
        notes=[Note(60,.5,1,70)]
        aligned,_,meter=align_to_audio(notes,[(0,500000)],beats,[],4,downbeat=.25)
        self.assertEqual(meter,(4,4))
        self.assertAlmostEqual(aligned[0].start,4)
        with self.assertRaisesRegex(ValueError,'downbeat'):
            align_to_audio(notes,[(0,500000)],beats,[],4)
        with self.assertRaisesRegex(ValueError,'irregular'):
            align_to_audio(notes,[(0,500000)],[0,.5,1,.9],[],4,0)

    def test_uncertain_beats_can_use_explicitly_flagged_constant_grid(self):
        grid=fallback_audio_grid([0,.5,1,1.3,1.8],[],[(0,500000)],4,4)
        self.assertIn('uncertain',grid['warning'])
        aligned,_,meter=align_to_audio([Note(60,0,1,80)],[(0,500000)],grid['beats'],grid['downbeats'],grid['meter_override'])
        self.assertEqual(len(aligned),1)
        self.assertEqual(meter,(4,4))

    def test_empty_export_does_not_replace_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'score.musicxml'; path.write_text('existing')
            with self.assertRaisesRegex(ValueError,'no notes'): save_musicxml([],path)
            self.assertEqual(path.read_text(),'existing')

    def test_overlapping_notes_use_importable_voice_numbers(self):
        notes=[Note(60,0,2,80), Note(64,0,2,90), Note(67,1,2,100)]
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'overlap.musicxml'; save_musicxml(notes,path,title='Overlap')
            tree=ET.parse(path)
            self.assertGreaterEqual(len(tree.findall('.//note/pitch')),len(notes))
            voices=[v.text for v in tree.findall('.//part//voice')]
            self.assertTrue(voices)
            self.assertNotIn('0',voices)
            self.assertTrue(all(int(v)>0 for v in voices))
            self.assertTrue(tree.findall('.//note/chord'))

    def test_reads_notes_whose_channel_events_span_tracks(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'split-events.mid'; midi=mido.MidiFile(ticks_per_beat=480)
            first=mido.MidiTrack(); second=mido.MidiTrack(); midi.tracks.extend([first,second])
            first.append(mido.Message('note_on',channel=2,note=60,velocity=75,time=0))
            second.append(mido.Message('note_off',channel=2,note=60,velocity=0,time=480)); midi.save(path)
            notes=read_midi(path)
            self.assertEqual(len(notes),1)
            self.assertEqual((notes[0].pitch,notes[0].duration,notes[0].track,notes[0].channel),(60,1,0,2))

if __name__ == '__main__': unittest.main()
