"""Context-aware, non-destructive piano staff assignment."""
from collections import defaultdict
from dataclasses import replace
import heapq
import math


def assign_hands_contextual(notes, preferences=None, beam_width=32):
    """Assign notes to two staves, using a beam search over hand positions.

    Preferences, if supplied, are 0 (right) or 1 (left) for each input note.
    Only staff assignments change; pitches, timing, velocity and channels stay
    intact. This is a heuristic and hand crossings still require review.
    """
    if preferences is not None and (len(preferences)!=len(notes) or any(p not in (0,1) for p in preferences)):
        raise ValueError('Hand predictions do not match the notes.')
    if beam_width < 1: raise ValueError('Beam width must be positive.')
    groups=defaultdict(list)
    for i,n in enumerate(notes): groups[n.start].append((i,n,preferences[i] if preferences is not None else None))
    # State: cost, serial, lower/upper anchor, their most recent attack times, path.
    states=[(0.0,0,None,None,None,None,None)]; serial=0
    for onset, group in sorted(groups.items()):
        group.sort(key=lambda x:(x[1].pitch,x[0])); candidates=[]
        for cost,_,left,right,left_time,right_time,path in states:
            for cut in range(len(group)+1):
                lower=group[:cut]; upper=group[cut:]; extra=0.0
                def hand_cost(selected,hand,anchor,last):
                    if not selected: return 0.0,anchor,last
                    pitches=[x[1].pitch for x in selected]; center=sum(pitches)/len(pitches)
                    span=max(pitches)-min(pitches)
                    value=3.0*max(0,span-12)**2+15.0*max(0,len(set(pitches))-5)**2
                    if hand==1: value+=sum(.55*max(0,p-70) for p in pitches)
                    else: value+=sum(.55*max(0,55-p) for p in pitches)
                    value+=sum(5.0 for _,_,pref in selected if pref is not None and pref!=hand)
                    if anchor is not None:
                        decay=math.exp(-max(0,onset-last)/4.0)
                        value+=.8*max(0,abs(center-anchor)-5)*decay
                    return value,center,onset
                a,newleft,newlt=hand_cost(lower,1,left,left_time)
                b,newright,newrt=hand_cost(upper,0,right,right_time)
                extra=a+b
                if newleft is not None and newright is not None and lower and upper:
                    extra+=3*max(0,max(x[1].pitch for x in lower)-min(x[1].pitch for x in upper))
                serial+=1
                candidates.append((cost+extra,serial,newleft,newright,newlt,newrt,(path,tuple((i,1 if j<cut else 0) for j,(i,_,_) in enumerate(group)))))
        states=heapq.nsmallest(beam_width,candidates,key=lambda s:(s[0],s[1]))
    if not states: return []
    labels=[None]*len(notes); path=states[0][-1]
    while path:
        path, assignments=path
        for i,hand in assignments: labels[i]=hand
    return [replace(n,track=labels[i]) for i,n in enumerate(notes)]


def estimate_pedal_sounding_lengths(notes, pedal_events, max_extension=4.0, left_hand_only=False):
    """Estimate sounding, not finger-held, durations from sustain pedal.

    Extend a note only while its channel's pedal is down, never beyond the
    pedal release, the next attack of the same pitch, or max_extension beats.
    Raw MIDI remains the authority for key-release timing. Intended for an
    opt-in notation candidate; do not combine this estimate with pedal playback
    and assume it represents the physical keys held.
    """
    from .cleanup import pedal_intervals
    if max_extension <= 0: raise ValueError('Maximum extension must be positive.')
    intervals = pedal_intervals(pedal_events)
    groups = defaultdict(list)
    for i, n in enumerate(notes): groups[(n.channel,n.pitch)].append((n.start,i))
    following = {}
    for group in groups.values():
        group.sort()
        for (start,i),(next_start,_) in zip(group,group[1:]): following[i] = next_start
    result=[]
    for i,n in enumerate(notes):
        end=n.start+n.duration; new_end=end
        if not left_hand_only or n.track==1:
            for down,up in intervals.get(n.channel,()):
                if down <= end < up and n.start < up:
                    new_end = min(up, following.get(i,up), n.start + max_extension)
                    new_end = max(end,new_end)
                    break
        result.append(replace(n,duration=new_end-n.start))
    return result


def review_hand_jumps(notes, threshold=19, max_gap=1.0):
    """Flag unusually large nearby staff-register changes for review."""
    groups = defaultdict(list)
    for note in notes: groups[(note.track,note.start)].append(note.pitch)
    by_hand = defaultdict(list)
    for (hand, onset), pitches in groups.items():
        ordered = sorted(pitches)
        center = ordered[len(ordered)//2]
        by_hand[hand].append((onset,center))
    warnings=[]
    for hand, attacks in by_hand.items():
        for (start,pitch),(next_start,next_pitch) in zip(sorted(attacks),sorted(attacks)[1:]):
            if next_start-start <= max_gap and abs(next_pitch-pitch) >= threshold:
                warnings.append(f'Beat {next_start:.2f}: staff {hand} jumps {abs(next_pitch-pitch)} semitones; review hand assignment.')
    return warnings
