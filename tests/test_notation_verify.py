import tempfile,unittest
from pathlib import Path
from ultimate import score
from ultimate.notation_verify import pitched_events, half_bar_crossings

class NotationVerifyTests(unittest.TestCase):
    def test_tied_split_preserves_logical_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            before=Path(tmp)/'before.musicxml'; after=Path(tmp)/'after.musicxml'
            notes=[score.Note(60,1,2,80),score.Note(64,1,2,80)]
            score.save_musicxml(notes,before,clarify_meter=False)
            score.save_musicxml(notes,after,clarify_meter=True)
            self.assertEqual(pitched_events(before),pitched_events(after))
    def test_open_tie_fails(self):
        xml='<score-partwise><part><measure><attributes><divisions>1</divisions></attributes><note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><tie type="start"/></note></measure></part></score-partwise>'
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'score.xml';p.write_text(xml)
            with self.assertRaisesRegex(ValueError,'Open tie'): pitched_events(p)

    def test_midbar_crossing_is_reported_then_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            before=Path(tmp)/'before.musicxml'; after=Path(tmp)/'after.musicxml'
            score.save_musicxml([score.Note(60,1,2,80)],before,clarify_meter=False)
            score.save_musicxml([score.Note(60,1,2,80)],after,clarify_meter=True)
            self.assertEqual(len(half_bar_crossings(before)),1)
            self.assertEqual(len(half_bar_crossings(after)),0)
