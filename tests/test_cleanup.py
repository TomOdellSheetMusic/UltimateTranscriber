import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
import mido
from ultimate import cleanup, score


class CleanupTests(unittest.TestCase):
    def test_fragment_smoothing_respects_pedal_and_vocals(self):
        notes=[score.Note(60,0,.2,80,0,0),score.Note(60,.22,.4,70,0,0)]
        tempos=[(0,500000)]
        self.assertEqual(len(cleanup.smooth_fragments(notes,tempos,[],set(),30)),1)
        pedal=[(0,mido.Message('control_change',channel=0,control=64,value=127))]
        self.assertEqual(len(cleanup.smooth_fragments(notes,tempos,pedal,set(),30)),2)
        self.assertEqual(len(cleanup.smooth_fragments(notes,tempos,[],{0},30)),2)

    def test_quiet_repeat_extends_louder_note_but_preserves_drums(self):
        notes=[score.Note(60,0,1,80),score.Note(60,1.05,.5,10),score.Note(36,2,.2,5,1,9)]
        result=cleanup.remove_quiet(notes,[(0,500000)],[],set(),15)
        self.assertEqual(len(result),2)
        self.assertAlmostEqual(next(n.duration for n in result if n.pitch==60),1.55)
        self.assertTrue(any(n.channel==9 for n in result))

    def test_pedal_cleanup_preserves_controller_events(self):
        notes=[score.Note(60,0,4,80,0,2),score.Note(64,2,1,80,0,2)]
        controls=[(0,mido.Message('control_change',channel=2,control=64,value=127)),(4,mido.Message('control_change',channel=2,control=64,value=0))]
        cleaned=cleanup.shorten_pedal(notes,controls,[(0,500000)],set())
        self.assertEqual(cleaned[0].duration,2)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'clean.mid'; score.save_midi(cleaned,path,expression_events=controls)
            midi=mido.MidiFile(path)
            self.assertEqual([msg.value for track in midi.tracks for msg in track if msg.type=='control_change'],[127,0])
            self.assertTrue(all(n.channel==2 for n in score.read_midi(path)))
            xml=Path(folder)/'score.musicxml'
            score.save_musicxml(cleaned,xml,pedal_events=controls,freely=True,key_signature='G')
            tree=ET.parse(xml)
            self.assertTrue(tree.findall('.//pedal'))
            self.assertEqual(tree.findtext('.//key/fifths'),'1')
            self.assertIn('Freely',xml.read_text(encoding='utf-8'))

    def test_hands_preserve_all_notes_and_review_flags_short(self):
        notes=[score.Note(45,0,1,80),score.Note(76,0,1,90),score.Note(78,2,.03,80)]
        assigned=cleanup.assign_hands(notes)
        self.assertEqual(sorted(n.pitch for n in assigned),[45,76,78])
        self.assertNotEqual(next(n.track for n in assigned if n.pitch==45),next(n.track for n in assigned if n.pitch==76))
        self.assertTrue(any('short' in w for w in cleanup.review(assigned,[(0,500000)])))

    def test_compare_matches_with_tempo_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'reference.mid'; score.save_midi([score.Note(60,1,1,80)],path,bpm=120)
            matched,differences=cleanup.compare_notes([score.Note(60,2,1,80)],[(0,250000)],path)
            self.assertEqual((matched,differences),(1,[]))

    def test_piano_hands_export_as_grand_staff(self):
        notes=[score.Note(72,0,1,80,0),score.Note(48,0,1,80,1)]
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'piano.musicxml'; score.save_musicxml(notes,path,piano_hands=True)
            tree=ET.parse(path)
            self.assertEqual(tree.findtext('.//staves'),'2')
            self.assertEqual({n.text for n in tree.findall('.//note/staff')},{'1','2'})
            self.assertEqual(len(tree.findall('.//note/pitch')),2)

    def test_triplets_and_reach_simplification(self):
        notes=[score.Note(48,0,1,80),score.Note(60,0,1,80),score.Note(75,0,1,80),
               score.Note(72,1/3,.2,80),score.Note(74,2/3,.2,80)]
        quantized=cleanup.adaptive_quantize(notes,.25,1)
        self.assertAlmostEqual(next(n.start for n in quantized if n.pitch==72),1/3)
        simplified=cleanup.simplify_hands(quantized)
        self.assertLess(len(simplified),len(notes))

    def test_hidden_performance_tempos_keep_playback_without_extra_marks(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'tempo.musicxml'
            score.save_musicxml([score.Note(60,0,4,80)],path,tempo_map=[(0,500000),(2,600000)],hide_performance_tempos=True)
            tree=ET.parse(path)
            self.assertEqual(len(tree.findall('.//metronome')),1)
            self.assertEqual(len(tree.findall('.//sound[@tempo]')),2)


if __name__ == '__main__': unittest.main()
