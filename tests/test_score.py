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

    def test_trim_leading_bars_moves_notes_controls_and_tempo_together(self):
        from ultimate.score import trim_empty_leading_bars
        notes=[Note(60,8.5,1,80)]
        events=[(2,mido.Message('control_change',control=64,value=127)),(9,mido.Message('control_change',control=64,value=0))]
        tempos=[(0,500000),(4,600000),(10,550000)]
        shifted,controls,mapped,amount=trim_empty_leading_bars(notes,events,tempos,(4,4))
        self.assertEqual(amount,8)
        self.assertEqual(shifted[0].start,.5)
        self.assertEqual([x[0] for x in controls],[0,1])
        self.assertEqual(mapped,[(0,600000),(2,550000)])
        self.assertEqual(notes[0].start,8.5)

    def test_constant_tempo_copy_keeps_non_tempo_events_at_original_ticks(self):
        from ultimate.score import save_constant_tempo_copy
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'original.mid'; output=Path(folder)/'notation.mid'
            midi=mido.MidiFile(ticks_per_beat=480); track=mido.MidiTrack(); midi.tracks.append(track)
            track.extend([mido.MetaMessage('set_tempo',tempo=500000,time=0),mido.Message('note_on',note=60,velocity=80,time=120),mido.MetaMessage('set_tempo',tempo=600000,time=120),mido.Message('control_change',control=64,value=127,time=120),mido.Message('note_off',note=60,time=120),mido.MetaMessage('end_of_track',time=0)])
            midi.save(source); original=source.read_bytes(); save_constant_tempo_copy(source,output)
            def events(path):
                result=[]
                for t in mido.MidiFile(path).tracks:
                    tick=0
                    for msg in t:
                        tick+=msg.time
                        if msg.type not in ('set_tempo','end_of_track'): result.append((tick,msg.type,getattr(msg,'note',None),getattr(msg,'control',None)))
                return result
            self.assertEqual(events(source),events(output))
            self.assertEqual(source.read_bytes(),original)
            self.assertEqual(sum(m.type=='set_tempo' for t in mido.MidiFile(output).tracks for m in t),1)

    def test_half_bar_is_shown_by_tie_without_changing_note_length(self):
        from music21 import converter
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'meter.musicxml'
            save_musicxml([Note(60,1,2,80), Note(64,1,2,80)],path,meter=(4,4))
            tree=ET.parse(path)
            self.assertTrue(tree.findall('.//tie[@type="start"]'))
            self.assertTrue(tree.findall('.//tie[@type="stop"]'))
            parsed=converter.parse(str(path))
            self.assertTrue(parsed.recurse().getElementsByClass('Chord'))
            self.assertEqual(len([x for x in tree.findall('.//note/pitch') if x.findtext('step')=='C']),2)

    def test_overlapping_voices_keep_logical_pitches_and_durations(self):
        from ultimate.notation_verify import pitched_events
        notes=[Note(60,1,2,80), Note(64,1.5,.25,90), Note(67,2.25,1,90)]
        with tempfile.TemporaryDirectory() as folder:
            before=Path(folder)/'before.musicxml'; after=Path(folder)/'after.musicxml'
            save_musicxml(notes,before,clarify_meter=False)
            save_musicxml(notes,after,clarify_meter=True)
            self.assertEqual(pitched_events(before),pitched_events(after))

    def test_barline_starting_note_is_not_split_at_half_bar(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'whole.musicxml'; save_musicxml([Note(60,0,4,80)],path,meter=(4,4))
            tree=ET.parse(path)
            self.assertEqual(len(tree.findall('.//note/pitch')),1)
            self.assertFalse(tree.findall('.//tie'))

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
