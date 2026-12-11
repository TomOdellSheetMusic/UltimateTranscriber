import unittest
from ultimate.score import Note
from ultimate.duet_proposals import apply_right_hand_durations, apply_local_right_hand_durations


class DuetProposalTests(unittest.TestCase):
    def test_only_agreeing_right_hand_changes_and_restrike_bounds(self):
        source=[Note(60,0,1,80,0,0),Note(64,1,1,80,0,0),Note(60,2,1,80,0,0),Note(48,3,1,80,0,0)]
        baseline=[Note(60,0,1,80,0,0),Note(64,1,1,80,0,0),Note(60,2,1,80,0,0),Note(48,3,1,80,1,0)]
        predictions=[(60,0,3,0),(64,1,2,1),(60,2,1,0),(48,3,3,0)]
        candidate,report=apply_right_hand_durations(source,baseline,predictions)
        self.assertEqual([x.duration for x in candidate],[2,1,1,1])
        self.assertEqual(len(report['changes']),1)
        self.assertEqual([x.duration for x in baseline],[1,1,1,1])

    def test_rejects_bad_identity_and_inconsistent_timing(self):
        source=[Note(60+i,i,1,80) for i in range(10)]
        bad=[(60+i,i*i,1,0) for i in range(10)]
        with self.assertRaisesRegex(ValueError,'timing'):
            apply_right_hand_durations(source,source,bad)
        bad=[(60+i,i,1,0) for i in range(10)]; bad[0]=(61,0,1,0)
        with self.assertRaisesRegex(ValueError,'identities'):
            apply_right_hand_durations(source,source,bad)

    def test_local_fit_handles_tempo_level_changes_and_preserves_left_hand(self):
        source=[Note(60+i%12,i,1,80,0,0) for i in range(160)]
        baseline=[Note(n.pitch,n.start,n.duration,n.velocity,int(i%3==0),n.channel) for i,n in enumerate(source)]
        predictions=[(n.pitch,float(i if i<80 else i/2+40),2 if i<80 else 1,0) for i,n in enumerate(source)]
        candidate,report=apply_local_right_hand_durations(source,baseline,predictions)
        self.assertGreater(len(report['changes']),60)
        self.assertTrue(all(c.duration==1 for b,c in zip(baseline,candidate) if b.track==1))
        self.assertTrue(all((b.pitch,b.start,b.velocity,b.track,b.channel)==(c.pitch,c.start,c.velocity,c.track,c.channel) for b,c in zip(baseline,candidate)))
        self.assertTrue(any(c.duration==1 for b,c in zip(baseline[65:95],candidate[65:95]) if b.track==0))

    def test_local_fit_abstains_for_short_or_ambiguous_input(self):
        source=[Note(60+i,i,1,80) for i in range(10)]
        candidate,report=apply_local_right_hand_durations(source,source,[(n.pitch,n.start,2,0) for n in source])
        self.assertEqual(candidate,source)
        self.assertFalse(report['changes'])
