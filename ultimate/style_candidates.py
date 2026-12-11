"""Produce explicit, reversible score-duration candidates from a style profile."""
from collections import Counter, defaultdict
from bisect import bisect_right
from . import cleanup
from dataclasses import replace
from .style_memory import make_features, propose_short_left_duration
from .style_profile import check_profile


def duration_candidate(raw_notes, raw_tempos, raw_events, beats, anchor_index, factor, baseline_notes, profile, experimental=False):
    """Return notes and a detailed change log; never modify inputs.

    The baseline must exactly match performance pitches, onsets, channels,
    velocities and assigned staves after the supplied beat-grid hypothesis.
    Only duration increases are proposed, never beyond a repeated pitch.
    """
    examples=check_profile(profile)
    if not experimental and not (profile.get('independent_validation') or {}).get('gate_passed'):
        raise ValueError('This profile has not passed independent validation; only an explicitly experimental candidate is available.')
    features,hands=make_features(raw_notes,raw_tempos,raw_events,beats,anchor_index,factor)
    def key(n): return (n.pitch,round(n.start,5),n.track,n.velocity,n.channel)
    source=defaultdict(list)
    for n in baseline_notes: source[key(n)].append(n)
    for values in source.values(): values.sort(key=lambda n:n.duration,reverse=True)
    if Counter(key(n) for n in hands)!=Counter(key(n) for n in baseline_notes):
        raise ValueError('Baseline notes do not match this transcription, beat grid and hand assignment; no candidate created.')
    ordered=[source[key(n)].pop() for n in hands]
    attacks=defaultdict(list)
    for n in ordered: attacks[(n.track,n.channel,n.pitch)].append(n.start)
    for values in attacks.values(): values.sort()
    result=[]; changes=[]
    for index,(n,feature) in enumerate(zip(ordered,features)):
        proposal=propose_short_left_duration(feature,examples)
        duration=proposal.get('duration')
        if duration is not None:
            subsequent=[x for x in attacks[(n.track,n.channel,n.pitch)] if x>n.start+1e-8]
            limit=min(subsequent)-n.start if subsequent else float('inf')
            value=min(round(duration*4)/4,limit)
            if value>n.duration+1e-8:
                changes.append({'source_index':index,'pitch':n.pitch,'start':n.start,'hand':n.track,
                                'before_beats':n.duration,'after_beats':value,'distance':proposal['distance'],
                                'spread':proposal['spread'],'support':proposal['support']})
                n=replace(n,duration=value)
        result.append(n)
    if Counter(key(n) for n in result)!=Counter(key(n) for n in baseline_notes): raise RuntimeError('Pitch, timing or staff changed unexpectedly.')
    return result,changes


def candidate_from_preview(raw_notes, raw_tempos, raw_events, beats, baseline_notes, profile, experimental=False):
    """Find the beat-origin corresponding exactly to a current app preview.

    This is limited to one score beat per detected beat and a straight
    sixteenth-note preview. If the preview was edited, uses another grid or
    another staff assignment, the fingerprint check refuses to apply changes.
    """
    check_profile(profile)
    if not experimental and not (profile.get('independent_validation') or {}).get('gate_passed'):
        raise ValueError('This profile has not passed independent validation; only an explicitly experimental candidate is available.')
    if len(beats)<4 or any(b<=a for a,b in zip(beats,beats[1:])): raise ValueError('A strictly increasing detected beat grid is required.')
    if not raw_notes or not baseline_notes: raise ValueError('A nonempty transcription and preview are required.')
    candidates=Counter(); indexed=defaultdict(list)
    for note in baseline_notes: indexed[(note.pitch,note.velocity,note.channel)].append(note)
    for n in raw_notes[:min(40,len(raw_notes))]:
        sec=cleanup.beat_seconds(n.start,raw_tempos)
        i=max(0,min(len(beats)-2,bisect_right(beats,sec)-1))
        position=i+(sec-beats[i])/(beats[i+1]-beats[i])
        for b in indexed[(n.pitch,n.velocity,n.channel)][:40]:
            value=round(position-b.start)
            if -100<=value<len(beats)-1: candidates[value]+=1
    for anchor,_ in candidates.most_common(24):
        try:
            result,changes=duration_candidate(raw_notes,raw_tempos,raw_events,beats,int(anchor),1.0,baseline_notes,profile,experimental)
            return result,changes,int(anchor)
        except ValueError as exc:
            if 'do not match' not in str(exc): raise
    raise ValueError('The preview does not match the detected beat grid and contextual hand assignment. Use full 1/16 quantization and automatic hands, then preview again.')
