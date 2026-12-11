import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from ultimate import score
from ultimate.notation_verify import pitched_events, half_bar_crossings
from ultimate.rhythm_readability import clarify_rhythm


class RhythmReadabilityTests(unittest.TestCase):
    def test_overlapping_voices_and_chords_keep_identical_tied_events(self):
        notes=[score.Note(60,.5,2,80,0),score.Note(64,.5,2,80,0),
               score.Note(67,1,3.5,80,0),score.Note(48,0,3.5,80,1),score.Note(55,4,1.75,80,1)]
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'before.musicxml'; b=Path(folder)/'after.musicxml'
            score.save_musicxml(notes,a,piano_hands=True,clarify_meter=False)
            before=pitched_events(a); report=clarify_rhythm(a,b)
            self.assertEqual(pitched_events(b),before)
            self.assertGreater(report['midpoint_groups_split'],0)
            self.assertEqual(half_bar_crossings(b),[])
            self.assertTrue(all(len(n.findall('dot'))<=1 for n in ET.parse(b).findall('.//note/pitch/..')))
            for n in ET.parse(b).findall('.//note'):
                tags=[x.tag for x in n]
                if 'tie' in tags: self.assertLess(tags.index('duration'),tags.index('tie'))

    def test_same_destination_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'score.musicxml'; score.save_musicxml([score.Note(60,0,1,80)],path)
            with self.assertRaises(ValueError): clarify_rhythm(path,path)
