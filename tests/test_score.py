import tempfile
import unittest
from pathlib import Path
from ultimate.score import Note, clean, read_midi, save_midi, save_musicxml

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
            self.assertIn('score-partwise', xml.read_text(encoding='utf-8'))

if __name__ == '__main__': unittest.main()
