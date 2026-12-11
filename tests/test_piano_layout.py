import unittest
import mido
from ultimate import score
from ultimate.piano_layout import assign_hands_contextual, estimate_pedal_sounding_lengths, review_hand_jumps

class PianoLayoutTests(unittest.TestCase):
    def test_staff_assignment_preserves_notes_and_continuity(self):
        notes=[score.Note(45,0,1,80),score.Note(76,0,1,80),score.Note(46,1,1,80),score.Note(77,1,1,80)]
        result=assign_hands_contextual(notes,[1,0,1,0])
        self.assertEqual([n.track for n in result],[1,0,1,0])
        self.assertEqual([(n.pitch,n.start,n.duration,n.velocity,n.channel) for n in result],[(n.pitch,n.start,n.duration,n.velocity,n.channel) for n in notes])
    def test_sounding_length_respects_restrike_release_and_channel(self):
        notes=[score.Note(48,0,.2,80,1,0),score.Note(48,1,.2,80,1,0),score.Note(55,0,.2,80,1,1)]
        events=[(0,mido.Message('control_change',channel=0,control=64,value=127)),(2,mido.Message('control_change',channel=0,control=64,value=0))]
        result=estimate_pedal_sounding_lengths(notes,events)
        self.assertEqual([round(x.duration,2) for x in result],[1,1,.2])
        self.assertEqual(notes[0].duration,.2)
    def test_bad_preferences_are_rejected(self):
        with self.assertRaises(ValueError): assign_hands_contextual([score.Note(60,0,1,80)],[2])

    def test_large_close_jump_is_flagged_for_review(self):
        notes=[score.Note(40,0,.5,80,1),score.Note(75,.5,.5,80,1)]
        self.assertIn('35 semitones',review_hand_jumps(notes)[0])
        self.assertEqual(review_hand_jumps([score.Note(40,0,.5,80,1),score.Note(75,4,.5,80,1)]),[])
