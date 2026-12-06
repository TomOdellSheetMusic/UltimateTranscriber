import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
import mido
from ultimate.score import Note, align_to_audio, clean, midi_timing, read_midi, save_midi, save_musicxml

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

    def test_empty_export_does_not_replace_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'score.musicxml'; path.write_text('existing')
            with self.assertRaisesRegex(ValueError,'no notes'): save_musicxml([],path)
            self.assertEqual(path.read_text(),'existing')

if __name__ == '__main__': unittest.main()
