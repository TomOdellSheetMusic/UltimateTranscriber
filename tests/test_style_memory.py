import tempfile,unittest,xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from ultimate import score
from ultimate.piano_reference import ReferenceNote,read_reference
from ultimate.style_memory import align_reference, make_features, predict, propose_short_left_duration, evaluate_short_left

class ReferenceParsingTests(unittest.TestCase):
    def test_musescore_two_tie_survives_out_of_order_voice_serialization(self):
        xml='''<museScore version="2.06"><Score><Division>480</Division><Staff id="1"><Measure><tick>480</tick><Chord><durationType>quarter</durationType><Note><endSpanner id="1"/><pitch>60</pitch></Note></Chord><tick>0</tick><Chord><durationType>quarter</durationType><Note><Tie id="1"/><pitch>60</pitch></Note></Chord></Measure></Staff><Staff id="2"><Measure><Rest><durationType>measure</durationType></Rest></Measure></Staff></Score></museScore>'''
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'score.mscx';p.write_text(xml)
            self.assertEqual(read_reference(p),[ReferenceNote(60,Fraction(0),Fraction(2),0)])

    def test_musescore_three_tie_location_across_bar(self):
        xml='''<museScore version="3.01"><Score><Staff id="1"><Measure><voice><Chord><durationType>whole</durationType><Note><Spanner type="Tie"><next><location><measures>1</measures></location></next></Spanner><pitch>60</pitch></Note></Chord></voice></Measure><Measure><voice><Chord><durationType>whole</durationType><Note><Spanner type="Tie"><prev><location><measures>-1</measures></location></prev></Spanner><pitch>60</pitch></Note></Chord></voice></Measure></Staff><Staff id="2"><Measure><voice><Rest><durationType>measure</durationType></Rest></voice></Measure><Measure><voice><Rest><durationType>measure</durationType></Rest></voice></Measure></Staff></Score></museScore>'''
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'score.mscx';p.write_text(xml)
            self.assertEqual(read_reference(p),[ReferenceNote(60,Fraction(0),Fraction(8),0)])

    def test_unsupported_tuplet_is_rejected(self):
        xml='<museScore version="2.06"><Score><Tuplet/><Staff/><Staff/></Score></museScore>'
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'score.mscx';p.write_text(xml)
            with self.assertRaisesRegex(ValueError,'Tuplet'): read_reference(p)

class StyleMemoryTests(unittest.TestCase):
    def test_align_finds_double_beat_hypothesis(self):
        refs=[ReferenceNote(60,Fraction(0),Fraction(1),0),ReferenceNote(62,Fraction(1),Fraction(1),0),ReferenceNote(64,Fraction(2),Fraction(1),0)]
        notes=[score.Note(60,0,1,80),score.Note(62,1,1,80),score.Note(64,2,1,80)]
        alignment=align_reference(refs,notes,[(0,500000)],[0,1,2,3,4],factors=(1,2),max_anchor_seconds=0)
        self.assertEqual(alignment.beats_per_detected,2)
        self.assertEqual(len(alignment.matches),3)

    def test_short_left_proposals_abstain_when_evidence_is_inadequate(self):
        examples=[{'features':[48,1,0,.1,.7,1], 'duration':1,'beat':i} for i in range(15)]
        proposal=propose_short_left_duration([48,1,0,.1,.7,1],examples)
        self.assertEqual(proposal['duration'],1)
        self.assertIsNone(propose_short_left_duration([72,0,0,.1,.7,1],examples)['duration'])
        self.assertIsNone(propose_short_left_duration([48,1,0,1,.7,1],examples)['duration'])
        self.assertIsNone(propose_short_left_duration([48,1,0,.1,.7,1],examples[:3])['duration'])

    def test_short_evaluation_marks_single_example_as_insufficient(self):
        rows=[{'features':[48,1,0,.1,.7,1], 'duration':1, 'beat':i} for i in range(15)]
        result=evaluate_short_left(rows[:1],rows)
        self.assertEqual(result['suggestions'],1)
        self.assertFalse(result['sufficient_independent_evidence'])

    def test_candidate_requires_gate_and_never_extends_past_restrike(self):
        import mido
        from ultimate.style_candidates import duration_candidate
        notes=[score.Note(48,0,.1,80),score.Note(48,1.5,.1,80)]
        events=[(0,mido.Message('control_change',control=64,value=127)),(1,mido.Message('control_change',control=64,value=0))]
        beats=[0,.5,1,1.5,2,2.5]
        features,hands=make_features(notes,[(0,500000)],events,beats,0,1)
        baseline=[score.Note(n.pitch,n.start,1 if i==0 else .25,n.velocity,n.track,n.channel) for i,n in enumerate(hands)]
        rows=[{'features':features[0], 'duration':2, 'beat':i} for i in range(15)]
        profile={'version':1,'examples':rows}
        with self.assertRaisesRegex(ValueError,'not passed'):
            duration_candidate(notes,[(0,500000)],events,beats,0,1,baseline,profile)
        result,changes=duration_candidate(notes,[(0,500000)],events,beats,0,1,baseline,profile,experimental=True)
        self.assertEqual(result[0].duration,1.5)
        self.assertEqual(baseline[0].duration,1)
        self.assertEqual(changes[0]['before_beats'],1)
        self.assertEqual(changes[0]['after_beats'],1.5)

    def test_candidate_refuses_mismatched_baseline(self):
        from ultimate.style_candidates import duration_candidate
        notes=[score.Note(48,0,.1,80)]; beats=[0,.5,1,1.5,2]
        features,hands=make_features(notes,[(0,500000)],[],beats,0,1)
        rows=[{'features':features[0], 'duration':2, 'beat':i} for i in range(15)]
        with self.assertRaisesRegex(ValueError,'do not match'):
            duration_candidate(notes,[(0,500000)],[],beats,0,1,[score.Note(49,0,1,80,1)],{'version':1,'examples':rows},experimental=True)

    def test_preview_matching_finds_shifted_grid_without_changing_pitches(self):
        from ultimate.style_candidates import candidate_from_preview
        raw=[score.Note(48,0,.1,80),score.Note(72,0,.25,90)]
        beats=[0,.5,1,1.5,2,2.5]
        features,hands=make_features(raw,[(0,500000)],[],beats,-4,1)
        rows=[{'features':features[0], 'duration':2, 'beat':i} for i in range(15)]
        result,changes,origin=candidate_from_preview(raw,[(0,500000)],[],beats,hands,{'version':1,'examples':rows},experimental=True)
        self.assertEqual(origin,-4)
        self.assertEqual([(n.pitch,n.start,n.track) for n in result],[(n.pitch,n.start,n.track) for n in hands])
        self.assertEqual(changes[0]['source_index'],0)
