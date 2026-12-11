"""Independent, opt-in MIDI cleanup and review helpers."""
from collections import defaultdict
from bisect import bisect_right
from dataclasses import replace
from pathlib import Path
import statistics
import mido


def beat_seconds(position, tempos):
    total = 0.0
    tempos = sorted(tempos or [(0, 500000)])
    for i, (start, tempo) in enumerate(tempos):
        if position <= start: break
        end = min(position, tempos[i+1][0]) if i+1 < len(tempos) else position
        total += (end-start)*tempo/1000000
        if end == position: break
    return total


def expression_events(path):
    """Keep channel expression, instruments and pedal events for MIDI export."""
    midi=mido.MidiFile(path); result=[]; vocal_tracks=set()
    supported={'control_change','pitchwheel','program_change','aftertouch','polytouch'}
    for index,track in enumerate(midi.tracks):
        tick=0
        for msg in track:
            tick += msg.time
            if msg.type == 'track_name' and 'vocal' in msg.name.casefold(): vocal_tracks.add(index)
            if msg.type in supported: result.append((tick/midi.ticks_per_beat,msg.copy(time=0)))
    return sorted(result,key=lambda event:event[0]),vocal_tracks


def midi_key(path):
    midi=mido.MidiFile(path)
    for msg in mido.merge_tracks(midi.tracks):
        if msg.type == 'key_signature': return msg.key
    return None


def track_instruments(path):
    midi=mido.MidiFile(path); programs={}; tracks={}
    for msg in mido.merge_tracks(midi.tracks):
        if msg.type=='program_change': programs.setdefault(msg.channel,msg.program)
    for index,track in enumerate(midi.tracks):
        name=next((msg.name for msg in track if msg.type=='track_name' and msg.name),'')
        channel=next((msg.channel for msg in track if msg.type=='note_on' and msg.velocity),None)
        if channel is not None: tracks[index]={'name':name,'program':programs.get(channel,0),'channel':channel}
    return tracks


def pedal_intervals(events):
    starts={}; result=defaultdict(list)
    for beat,msg in events:
        if msg.type != 'control_change' or msg.control != 64: continue
        if msg.value >= 64: starts.setdefault(msg.channel,beat)
        elif msg.channel in starts: result[msg.channel].append((starts.pop(msg.channel),beat))
    return dict(result)


def smooth_fragments(notes, tempos, events, vocal_tracks, max_gap_ms=30):
    """Join close fragments only when one is short and expression is absent."""
    protected={msg.channel for _,msg in events if msg.type == 'pitchwheel' or
               (msg.type == 'control_change' and msg.control == 64)} | {9}
    groups=defaultdict(list)
    for note in notes: groups[(note.track,note.channel,note.pitch)].append(note)
    result=[]
    for (track,channel,_), group in groups.items():
        group=sorted(group,key=lambda n:n.start); current=group[0]
        for following in group[1:]:
            end=current.start+current.duration
            gap=beat_seconds(following.start,tempos)-beat_seconds(end,tempos)
            short=min(beat_seconds(end,tempos)-beat_seconds(current.start,tempos),
                      beat_seconds(following.start+following.duration,tempos)-beat_seconds(following.start,tempos))
            if track not in vocal_tracks and channel not in protected and 0 <= gap <= max_gap_ms/1000 and short <= .15:
                current=replace(current,duration=following.start+following.duration-current.start,velocity=max(current.velocity,following.velocity))
            else: result.append(current); current=following
        result.append(current)
    return sorted(result,key=lambda n:(n.start,n.pitch))


def remove_quiet(notes, tempos, events, vocal_tracks, threshold):
    protected={msg.channel for _,msg in events if msg.type == 'pitchwheel' or
               (msg.type == 'control_change' and msg.control == 64)} | {9}
    groups=defaultdict(list)
    for n in notes: groups[(n.track,n.channel,n.pitch)].append(n)
    result=[]
    for (track,channel,_), group in groups.items():
        kept=[]
        for n in sorted(group,key=lambda n:n.start):
            if track in vocal_tracks or channel==9 or n.velocity>threshold:
                kept.append(n); continue
            if kept and channel not in protected:
                prev=kept[-1]; gap=beat_seconds(n.start,tempos)-beat_seconds(prev.start+prev.duration,tempos)
                if 0 <= gap <= .08:
                    kept[-1]=replace(prev,duration=max(prev.duration,n.start+n.duration-prev.start)); continue
        result.extend(kept)
    return sorted(result,key=lambda n:(n.start,n.pitch))


def shorten_pedal(notes, events, tempos, vocal_tracks, clarify=False):
    intervals=pedal_intervals(events)
    if not intervals: raise ValueError('This MIDI has no complete sustain-pedal events to clean up.')
    attacks=defaultdict(set)
    for n in notes: attacks[n.channel].add(n.start)
    attacks={channel:sorted(values) for channel,values in attacks.items()}
    result=[]
    for n in notes:
        end=n.start+n.duration; updated=n
        if n.channel != 9 and n.track not in vocal_tracks:
            for down,up in intervals.get(n.channel,[]):
                release_near=abs(beat_seconds(up,tempos)-beat_seconds(end,tempos)) <= .02
                if down <= n.start < end <= up and (release_near or clarify):
                    following=attacks[n.channel]; index=bisect_right(following,n.start)
                    next_attack=following[index] if index<len(following) and following[index]<end else None
                    if next_attack is not None and beat_seconds(next_attack,tempos)-beat_seconds(n.start,tempos) >= .1:
                        updated=replace(n,duration=next_attack-n.start)
                    break
        result.append(updated)
    return result


def assign_hands(notes, prefer_right=False, move_left_chords=False, preferences=None):
    """Estimate hands, using context unless legacy preference options are selected."""
    if not prefer_right and not move_left_chords:
        from .piano_layout import assign_hands_contextual
        return sorted(assign_hands_contextual(notes, preferences), key=lambda n:(n.start,n.pitch))
    groups=defaultdict(list)
    if preferences is not None and len(preferences)!=len(notes): raise ValueError('Hand predictions do not match the notes.')
    for i,n in enumerate(notes): groups[n.start].append((n,preferences[i] if preferences is not None else None))
    active={0:[],1:[]}; result=[]
    for onset, attack in sorted(groups.items()):
        attack=sorted(attack,key=lambda pair:pair[0].pitch); group=[pair[0] for pair in attack]
        for hand in active: active[hand]=[n for n in active[hand] if n.start+n.duration>onset]
        candidates=[]
        for cut in range(len(group)+1):
            lower=active[1]+group[:cut]; upper=active[0]+group[cut:]
            def cost(hand):
                pitches={n.pitch for n in hand}
                span=max(pitches)-min(pitches) if pitches else 0
                return span+12*max(0,span-12)**2+20*max(0,len(pitches)-5)**2
            crossing=max(0,max(n.pitch for n in lower)-min(n.pitch for n in upper)) if lower and upper else 0
            register=sum(max(0,n.pitch-60) for n in group[:cut])+sum(max(0,60-n.pitch) for n in group[cut:])
            disagreement=sum(pref is not None and pref != (1 if i<cut else 0) for i,(_,pref) in enumerate(attack))
            candidates.append((cost(lower)+cost(upper)+3*crossing+.15*register+4*disagreement,cut))
        _,cut=min(candidates)
        lower=group[:cut]; upper=group[cut:]
        if prefer_right and upper and (move_left_chords or len(lower)==1):
            anchor=max(n.pitch for n in upper)
            for n in list(reversed(lower)):
                right=active[0]+upper+[n]; pitches={x.pitch for x in right}
                if 0 <= anchor-n.pitch <= 12 and len(pitches)<=5 and max(pitches)-min(pitches)<=12:
                    lower.remove(n); upper.append(n)
        for hand, selected in ((1,lower),(0,upper)):
            assigned=[replace(n,track=hand) for n in selected]
            active[hand].extend(assigned); result.extend(assigned)
    return sorted(result,key=lambda n:(n.start,n.pitch))


def simplify_hands(notes):
    """Keep outer notes first while limiting held notes and hand span."""
    groups=defaultdict(list)
    for n in notes: groups[(n.start,n.track)].append(n)
    active=defaultdict(list); result=[]
    for (onset,track),group in sorted(groups.items()):
        active[track]=[n for n in active[track] if n.start+n.duration>onset]
        for n in sorted(group,key=lambda n:n.pitch,reverse=(track==0)):
            held={x.pitch for x in active[track]} | {n.pitch}
            if len(held)<=5 and max(held)-min(held)<=12:
                result.append(n); active[track].append(n)
    return sorted(result,key=lambda n:(n.start,n.pitch))


def adaptive_quantize(notes, straight_grid, strength):
    """Use triplet timing only in beats with clear triplet-onset evidence."""
    evidence=defaultdict(int)
    for onset in {n.start for n in notes}:
        frac=onset%1
        if min(abs(frac-1/3),abs(frac-2/3)) < .045: evidence[int(onset)] += 1
    triplets={beat for beat,count in evidence.items() if count>=2}
    def snap(position):
        beat=int(position); unit=1/3 if beat in triplets else straight_grid
        return position if not unit else position+(round(position/unit)*unit-position)*strength
    result=[]
    for n in notes:
        start=max(0,snap(n.start)); end=snap(n.start+n.duration)
        result.append(replace(n,start=start,duration=max(.01,end-start)))
    return result


def estimate_tempo(notes, tempos):
    onsets=sorted({round(beat_seconds(n.start,tempos),3) for n in notes if n.channel!=9})
    gaps=[b-a for a,b in zip(onsets,onsets[1:]) if .12 <= b-a <= 2]
    if len(gaps)<4: raise ValueError('Not enough distinct note attacks to estimate a tempo.')
    beat=statistics.median(gaps)
    while beat < .3: beat*=2
    while beat > 1.2: beat/=2
    return round(60/beat)


def review(notes, tempos, meter=(4,4)):
    warnings=[]
    by_pitch=defaultdict(list)
    for n in notes:
        if beat_seconds(n.start+n.duration,tempos)-beat_seconds(n.start,tempos) < .04:
            warnings.append(f'Beat {n.start:.2f}: very short note {n.pitch}')
        by_pitch[(n.track,n.channel,n.pitch)].append(n)
    for (_,_,pitch),group in by_pitch.items():
        group.sort(key=lambda n:n.start)
        for a,b in zip(group,group[1:]):
            if b.start < a.start+a.duration: warnings.append(f'Beat {b.start:.2f}: overlapping repeated pitch {pitch}')
    active=defaultdict(list)
    for n in sorted(notes,key=lambda item:item.start):
        active[n.track]=[x for x in active[n.track] if x.start+x.duration>n.start]
        active[n.track].append(n); held=[x.pitch for x in active[n.track]]
        if len(set(held))>5 or max(held)-min(held)>12:
            warnings.append(f'Bar {int(n.start / (meter[0]*4/meter[1]))+1}: hand span or simultaneous notes need review')
    from .piano_layout import review_hand_jumps
    warnings.extend(review_hand_jumps(notes))
    return list(dict.fromkeys(warnings))


def compare_notes(notes, tempos, other_path, tolerance=.1):
    from .score import midi_timing, read_midi
    other=read_midi(other_path); other_tempos,_=midi_timing(other_path)
    remaining=defaultdict(list)
    for n in other:
        if n.channel != 9: remaining[n.pitch].append(beat_seconds(n.start,other_tempos))
    differences=[]; matched=0
    for n in sorted(notes,key=lambda x:x.start):
        if n.channel == 9: continue
        seconds=beat_seconds(n.start,tempos); options=remaining[n.pitch]
        candidates=[(abs(t-seconds),i) for i,t in enumerate(options) if abs(t-seconds)<=tolerance]
        if candidates: _,i=min(candidates); options.pop(i); matched+=1
        else: differences.append(f'{seconds:.2f}s: only in current score, pitch {n.pitch}')
    for pitch, times in remaining.items():
        differences.extend(f'{t:.2f}s: only in comparison MIDI, pitch {pitch}' for t in times)
    return matched, sorted(differences)


def estimate_key(notes):
    """Use a duration-weighted estimate only with sufficient pitched material."""
    pitched=[n for n in notes if n.channel != 9]
    if len(pitched)<8 or len({n.pitch % 12 for n in pitched})<4: return None
    from music21 import stream, note
    piece=stream.Stream()
    for n in pitched:
        piece.insert(n.start,note.Note(n.pitch,quarterLength=n.duration))
    candidate=piece.analyze('key')
    if candidate.correlationCoefficient is None or candidate.correlationCoefficient < .5: return None
    return candidate.tonic.name.replace('-','b') + ('m' if candidate.mode=='minor' else '')
