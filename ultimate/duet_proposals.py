"""Guarded, reversible use of DuET's per-input-note duration predictions.

DuET's separately installed model weights are CC BY-NC 4.0. Its rendered
score is not used: proposals are mapped back to the original MIDI attacks.
"""
from collections import Counter, defaultdict, deque
from dataclasses import replace
import json
import math
from pathlib import Path
import statistics
import mido


def load_predictions(midi_path, notes, output_dir):
    import numpy as np
    output_dir=Path(output_dir)
    records=json.loads((output_dir/'notes.json').read_text(encoding='utf-8'))
    report=json.loads((output_dir/'report.json').read_text(encoding='utf-8'))
    cleanup=report.get('midi_input_cleanup',{})
    if report.get('status')!='complete' or report.get('input_coverage')!=1.0 or any(cleanup.get(k)!=0 for k in ('nonpositive_duration_notes','unmatched_note_off_events','unclosed_note_on_events')):
        raise ValueError('DuET input coverage or MIDI cleanup is incomplete; predictions cannot be matched safely.')
    if cleanup.get('retained_notes')!=len(notes) or cleanup.get('input_note_on_events')!=len(notes):
        raise ValueError('DuET did not retain every MIDI attack.')
    with np.load(output_dir/'score.npz',allow_pickle=False) as archive:
        rows=archive['notes'].copy()
    midi=mido.MidiFile(midi_path); attacks=[]
    for track_no,track in enumerate(midi.tracks):
        tick=0
        for order,msg in enumerate(track):
            tick+=msg.time
            if msg.type=='note_on' and msg.velocity:
                attacks.append((tick,track_no,order,msg))
    buckets=defaultdict(deque)
    for i,n in enumerate(notes):
        buckets[(n.pitch,round(n.start,6),n.velocity,n.track,n.channel)].append(i)
    ids=[]
    for tick,track_no,_,msg in sorted(attacks,key=lambda x:x[:3]):
        key=(msg.note,round(tick/midi.ticks_per_beat,6),msg.velocity,track_no,msg.channel)
        if not buckets[key]: raise ValueError('MIDI attacks do not match parsed notes.')
        ids.append(buckets[key].popleft())
    if len(ids)!=len(notes) or len(rows)!=len(notes) or len(records)!=len(notes):
        raise ValueError('Model output does not cover every MIDI note.')
    result=[None]*len(notes)
    for row,record in zip(rows,records):
        identity=record.get('input_id')
        if not isinstance(identity,int) or not 0<=identity<len(ids): raise ValueError('Invalid model input identity.')
        index=ids[identity]
        if result[index] is not None or len(row)!=4 or not all(math.isfinite(float(x)) for x in row): raise ValueError('Invalid or duplicate model prediction.')
        if float(row[0])!=notes[index].pitch or record.get('pitch')!=notes[index].pitch: raise ValueError('Model pitch and source disagree.')
        result[index]=tuple(float(x) for x in row)
    if any(x is None for x in result): raise ValueError('Model predictions are incomplete.')
    return result


def order_preview(source, preview):
    """Match every source attack to an unchanged preview note, chronologically."""
    if len(source)!=len(preview): raise ValueError('The preview has added or removed notes.')
    groups=defaultdict(deque)
    for note in sorted(preview,key=lambda n:n.start):
        groups[(note.pitch,note.velocity,note.channel)].append(note)
    ordered=[]
    for note in source:
        group=groups[(note.pitch,note.velocity,note.channel)]
        if not group: raise ValueError('The preview has changed note identities.')
        ordered.append(group.popleft())
    if any(b.start>a.start+1e-8 for a,b in zip(ordered[1:],ordered[:-1])):
        raise ValueError('The preview changed note order; model identities cannot be matched safely.')
    return ordered


def apply_right_hand_durations(source, baseline, predictions, tolerance=.25):
    """Produce a separate candidate and audit trail, or reject weak alignment.

    Source and baseline must correspond in attack order. Onsets, pitch, staff,
    velocity and channel remain exactly as in the baseline. Left-hand lengths
    remain unchanged. The global timing fit uses no reference score.
    """
    if not source or len(source)!=len(baseline) or len(source)!=len(predictions): raise ValueError('Every source note must have one baseline and model prediction.')
    for s,b,p in zip(source,baseline,predictions):
        if (s.pitch,s.velocity,s.channel)!=(b.pitch,b.velocity,b.channel) or len(p)!=4 or p[0]!=s.pitch:
            raise ValueError('Source, baseline and model note identities differ.')
        if not all(math.isfinite(float(v)) for v in p) or b.track not in (0,1): raise ValueError('Invalid prediction or staff.')
    trials=[]
    for scale in (.5,1.,2.):
        offsets=[p[1]*scale-b.start for b,p in zip(baseline,predictions)]
        shift=statistics.median(offsets)
        residuals=[abs(x-shift) for x in offsets]
        trials.append((sum(x<=tolerance for x in residuals)/len(residuals),-statistics.median(residuals),scale,shift))
    trials.sort(reverse=True); coverage,neg_error,scale,shift=trials[0]
    if coverage<.6 or (len(trials)>1 and coverage-trials[1][0]<.1):
        raise ValueError(f'Model timing could not be aligned confidently with the preview: {trials!r}')
    next_attack={}; by_pitch=defaultdict(list)
    for i,n in enumerate(baseline): by_pitch[n.pitch].append((n.start,i))
    for group in by_pitch.values():
        group.sort()
        later=None
        for position in range(len(group)-1,-1,-1):
            start,i=group[position]
            if position+1<len(group) and group[position+1][0]>start: later=group[position+1][0]
            if later is not None: next_attack[i]=later
    result=[]; changes=[]
    for i,(b,p) in enumerate(zip(baseline,predictions)):
        duration=b.duration
        if b.track==0 and p[3]==0 and p[2]>0 and abs(p[1]*scale-shift-b.start)<=tolerance:
            proposed=max(.25,round(p[2]*scale*4)/4)
            if i in next_attack: proposed=min(proposed,next_attack[i]-b.start)
            if proposed>=.25 and abs(proposed-duration)>1e-8:
                duration=proposed
                changes.append({'source_index':i,'pitch':b.pitch,'onset':b.start,'before':b.duration,'after':duration})
        result.append(replace(b,duration=duration))
    return result,{'timing_scale':scale,'timing_offset':shift,'timing_coverage':coverage,'median_timing_error':-neg_error,'changes':changes}


def apply_local_right_hand_durations(source, baseline, predictions):
    """Use locally stable timing agreements; abstain across ambiguous sections.

    This experimental alternative handles tempo-level changes without using a
    reference score. Fitted scales and support accompany each changed note.
    """
    if not source or len(source)!=len(baseline) or len(source)!=len(predictions):
        raise ValueError('Every source note must have one baseline and model prediction.')
    for s,b,p in zip(source,baseline,predictions):
        if (s.pitch,s.velocity,s.channel)!=(b.pitch,b.velocity,b.channel) or len(p)!=4 or p[0]!=s.pitch:
            raise ValueError('Source, baseline and model note identities differ.')
        if not all(math.isfinite(float(v)) for v in p) or b.track not in (0,1) or not math.isfinite(b.start) or not math.isfinite(b.duration) or b.duration<=0:
            raise ValueError('Invalid prediction or staff.')
    if any(b.start>a.start for a,b in zip(baseline[1:],baseline[:-1])):
        raise ValueError('Baseline must be ordered by attack time.')
    by_pitch=defaultdict(list)
    for i,n in enumerate(baseline): by_pitch[n.pitch].append((n.start,i))
    next_attack={}
    for group in by_pitch.values():
        group.sort(); later=None
        for position in range(len(group)-1,-1,-1):
            start,i=group[position]
            if position+1<len(group) and group[position+1][0]>start: later=group[position+1][0]
            if later is not None: next_attack[i]=later
    result=[]; changes=[]; supported=0
    for i,(b,p) in enumerate(zip(baseline,predictions)):
        lo=max(0,i-40); hi=min(len(baseline),i+41); trials=[]
        if hi-lo>=20:
            for scale in (.5,1.,2.,4.):
                offsets=[round((predictions[k][1]*scale-baseline[k].start)*4)/4 for k in range(lo,hi)]
                offset,count=Counter(offsets).most_common(1)[0]
                trials.append((count/(hi-lo),scale,offset))
        trials.sort(reverse=True)
        duration=b.duration
        if trials:
            support,scale,offset=trials[0]
            if support>=.55 and support-trials[1][0]>=.15 and abs(p[1]*scale-offset-b.start)<=.25 and b.track==0 and p[3]==0 and p[2]>0:
                supported+=1
                proposed=max(.25,round(p[2]*scale*4)/4)
                if i in next_attack: proposed=min(proposed,next_attack[i]-b.start)
                if proposed>=.25 and abs(proposed-duration)>1e-8:
                    duration=proposed
                    changes.append({'source_index':i,'pitch':b.pitch,'onset':b.start,'before':b.duration,'after':duration,'local_scale':scale,'local_offset':offset,'local_support':support})
        result.append(replace(b,duration=duration))
    return result,{'method':'local timing consensus','supported_notes':supported,'changes':changes}
