from dataclasses import dataclass, replace
from pathlib import Path
from bisect import bisect_right
from collections import Counter, defaultdict
import math
import heapq
import os
import statistics
import tempfile
import xml.etree.ElementTree as ET
import mido

@dataclass
class Note:
    pitch: int
    start: float
    duration: float
    velocity: int
    track: int = 0
    channel: int = 0


def read_midi(path):
    midi = mido.MidiFile(path)
    notes = []; events=[]
    for track_no, track in enumerate(midi.tracks):
        ticks = 0
        for order,msg in enumerate(track):
            ticks += msg.time
            if msg.type in ('note_on','note_off'): events.append((ticks,track_no,order,msg))
    active=defaultdict(list)
    for ticks,track_no,_,msg in sorted(events,key=lambda event:(event[0],event[1],event[2])):
        key=(msg.channel,msg.note)
        if msg.type=='note_on' and msg.velocity:
            active[key].append((ticks,msg.velocity,track_no))
        elif active[key]:
            # Prefer the same track, but MIDI channel events can span tracks.
            index=next((i for i,entry in enumerate(active[key]) if entry[2]==track_no),0)
            start,velocity,origin=active[key].pop(index)
            notes.append(Note(msg.note,start/midi.ticks_per_beat,(ticks-start)/midi.ticks_per_beat,velocity,origin,msg.channel))
    return sorted(notes, key=lambda n: (n.start, n.pitch))


def midi_timing(path):
    """Return the MIDI tempo map in quarter-note positions and first meter."""
    midi = mido.MidiFile(path)
    if midi.type == 2: raise ValueError('Asynchronous type-2 MIDI files are not supported.')
    changes = {0.0: 500000}; meter = None; tick = 0
    for msg in mido.merge_tracks(midi.tracks):
        tick += msg.time
        if msg.type == 'set_tempo': changes[tick / midi.ticks_per_beat] = msg.tempo
        elif msg.type == 'time_signature' and meter is None: meter = (msg.numerator, msg.denominator)
    return sorted(changes.items()), meter or (4, 4)


def align_to_audio(notes, tempo_map, beats, downbeats, meter=None, downbeat=None):
    """Map MIDI performance time onto detected beats, retaining a tempo map."""
    beats = [float(t) for t in beats]
    if len(beats) < 4 or any(not math.isfinite(t) or t < 0 for t in beats):
        raise ValueError('Not enough valid audio beats were detected for alignment.')
    intervals = [b-a for a,b in zip(beats, beats[1:])]
    if any(d < .2 or d > 2 for d in intervals): raise ValueError('The detected beat intervals are irregular or out of range.')
    median = statistics.median(intervals)
    if sum(not .55 * median <= d <= 1.8 * median for d in intervals) > len(intervals) * .15:
        raise ValueError('The detected beats are too inconsistent for reliable bar alignment.')
    matched = []
    for value in downbeats:
        t = float(value)
        if not math.isfinite(t) or t < 0: continue
        i = min(range(len(beats)), key=lambda n: abs(beats[n]-t))
        if abs(beats[i]-t) <= min(.1, median*.25) and i not in matched: matched.append(i)
    matched.sort()
    if not matched and downbeat is None: raise ValueError('No reliable downbeats were detected. Set the first downbeat manually and try again.')
    if meter is None:
        distances = [b-a for a,b in zip(matched, matched[1:])]
        counts = Counter(d for d in distances if d in (3, 4))
        if not counts or counts.most_common(1)[0][1] / max(1,len(distances)) < .7:
            raise ValueError('The time signature could not be determined. Choose 3/4 or 4/4 and try again.')
        meter = counts.most_common(1)[0][0]
    if meter not in (3,4): raise ValueError('Choose a 3/4 or 4/4 time signature.')
    def raw_position(seconds):
        i = max(0, min(len(beats)-2, bisect_right(beats,seconds)-1))
        return i + (seconds-beats[i]) / intervals[i]
    if downbeat is not None:
        if not math.isfinite(float(downbeat)) or float(downbeat) < 0: raise ValueError('The first downbeat must be a non-negative time in seconds.')
        anchor = raw_position(float(downbeat))
    else:
        phase = Counter(i % meter for i in matched).most_common(1)[0][0]
        if sum(i % meter == phase for i in matched) / len(matched) < .7:
            raise ValueError('Detected downbeats do not agree. Set the first downbeat manually and try again.')
        anchor = next(i for i in matched if i % meter == phase)
    origin = math.floor((raw_position(0)-anchor)/meter) * meter
    def position(seconds): return max(0.0, raw_position(seconds)-anchor-origin)
    tempo_map = sorted(tempo_map or [(0.0,500000)])
    def midi_seconds(beat):
        seconds = 0.0
        for i,(start,tempo) in enumerate(tempo_map):
            if beat <= start: break
            end = min(beat, tempo_map[i+1][0]) if i+1 < len(tempo_map) else beat
            seconds += (end-start)*tempo/1000000
            if end == beat: break
        return seconds
    aligned = []
    for n in notes:
        start = position(midi_seconds(n.start)); end = position(midi_seconds(n.start+n.duration))
        aligned.append(Note(n.pitch,start,max(.001,end-start),n.velocity,n.track,n.channel))
    tempos = {0.0: round(intervals[0]*1000000)}
    for i,interval in enumerate(intervals):
        pos = position(beats[i]); tempos[pos] = round(interval*1000000)
    return aligned, sorted(tempos.items()), (meter,4)


def fallback_audio_grid(beats, downbeats, tempo_map, duration, meter, downbeat=None):
    """Produce a clearly flagged constant grid when beat detection is unreliable."""
    valid=sorted(set(float(t) for t in beats if math.isfinite(float(t)) and float(t)>=0))
    steps=[b-a for a,b in zip(valid,valid[1:]) if .2<=b-a<=2]
    period=statistics.median(steps) if steps else (tempo_map[0][1]/1000000 if tempo_map else .5)
    period=max(.2,min(2,period)); meter=meter if meter in (3,4) else 4
    anchors=[float(t) for t in downbeats if math.isfinite(float(t)) and float(t)>=0]
    anchor=float(downbeat) if downbeat is not None else (anchors[0] if anchors else (valid[0] if valid else 0.0))
    start=anchor-math.floor(anchor/period)*period
    end=max(float(duration),valid[-1] if valid else 0,anchor)+period*meter*2
    count=max(4,math.ceil((end-start)/period)+1)
    if count>100000: raise ValueError('The estimated beat grid is too long to align safely.')
    grid=[start+i*period for i in range(count)]
    phase=round((anchor-start)/period)%meter
    bars=[t for i,t in enumerate(grid) if i%meter==phase]
    return {'beats':grid,'downbeats':bars,'meter_override':meter,
            'warning':'Beat detection was uncertain; using an estimated constant-tempo grid. Review the bar lines.'}


def clean(notes, min_duration=0, min_velocity=0, grid=0, strength=1, split=None, max_polyphony=0):
    result = []
    for n in notes:
        if n.duration < min_duration or n.velocity < min_velocity:
            continue
        start, end = n.start, n.start+n.duration
        if grid:
            start += (round(start/grid)*grid-start)*strength
            end += (round(end/grid)*grid-end)*strength
        start = max(0, start)
        duration = max(grid if grid else 0.01, end-start)
        result.append(Note(n.pitch, start, duration, n.velocity, (0 if n.pitch >= split else 1) if split is not None else n.track,n.channel))
    if max_polyphony:
        selected = []; active = defaultdict(list)
        for n in sorted(result, key=lambda x: (x.start, -x.velocity)):
            ends=active[n.track]
            while ends and ends[0] <= n.start: heapq.heappop(ends)
            if len(ends) < max_polyphony:
                selected.append(n)
                heapq.heappush(ends,n.start+n.duration)
        result = selected
    return result


def save_midi(notes, path, bpm=120, tempo_map=None, meter=(4,4), expression_events=None, key_signature=None):
    midi = mido.MidiFile(ticks_per_beat=480)
    for track_id in sorted({n.track for n in notes} or {0}):
        track = mido.MidiTrack(); midi.tracks.append(track)
        events = []
        if len(midi.tracks) == 1:
            track.append(mido.MetaMessage('time_signature', numerator=meter[0], denominator=meter[1]))
            if key_signature: track.append(mido.MetaMessage('key_signature', key=key_signature))
            for position,tempo in (tempo_map or [(0,mido.bpm2tempo(bpm))]):
                events.append((round(position*480), -1, mido.MetaMessage('set_tempo', tempo=tempo)))
            for position,message in (expression_events or []):
                events.append((round(position*480), -1, message))
        for n in notes:
            if n.track == track_id:
                events.extend([(round(n.start*480), 1, n), (round((n.start+n.duration)*480), 0, n)])
        last = 0
        for tick, on, n in sorted(events, key=lambda x: (x[0], x[1])):
            msg = n.copy(time=max(0,tick-last)) if on == -1 else mido.Message('note_on' if on else 'note_off', channel=n.channel, note=n.pitch, velocity=n.velocity if on else 0, time=max(0,tick-last))
            track.append(msg)
            last = tick
    midi.save(path)


def trim_empty_leading_bars(notes, events, tempo_map, meter):
    """Shift complete empty opening bars, preserving relative event timing.

    Earlier controller events are moved to time zero in their original order
    so that their state is established before the first note. Playback starts
    earlier; the input objects are not modified.
    """
    if not notes: return list(notes), list(events), tempo_map, 0.0
    bar_length = meter[0] * 4 / meter[1]
    if not math.isfinite(bar_length) or bar_length <= 0: raise ValueError('Invalid meter.')
    shift=math.floor(min(n.start for n in notes)/bar_length)*bar_length
    if not shift: return list(notes), list(events), tempo_map, 0.0
    shifted=[replace(n,start=n.start-shift) for n in notes]
    controls=[(max(0.0,position-shift),msg) for position,msg in events]
    mapped=tempo_map
    if tempo_map:
        ordered=sorted(tempo_map); active=ordered[0][1]
        for position,tempo in ordered:
            if position<=shift: active=tempo
            else: break
        mapped=[(0.0,active)]+[(position-shift,tempo) for position,tempo in ordered if position>shift]
    return shifted, controls, mapped, shift


def save_constant_tempo_copy(source, destination, bpm=None):
    """Write a MIDI copy with one tempo while preserving all other events and ticks.

    This changes playback timing and is intended as an explicitly selected
    notation-import alternative; preserve the performance-tempo original.
    """
    if Path(source).resolve() == Path(destination).resolve(): raise ValueError('Choose a different destination to preserve the original MIDI.')
    midi = mido.MidiFile(source)
    if midi.type == 2: raise ValueError('Asynchronous type-2 MIDI files are not supported.')
    if not midi.tracks: raise ValueError('The MIDI has no tracks.')
    tempos = [msg.tempo for track in midi.tracks for msg in track if msg.type == 'set_tempo']
    if bpm is None:
        tempo = round(statistics.median(tempos)) if tempos else 500000
    else:
        if not math.isfinite(float(bpm)) or not 1 <= float(bpm) <= 1000:
            raise ValueError('Tempo must be between 1 and 1000 BPM.')
        tempo = mido.bpm2tempo(float(bpm))
    output = mido.MidiFile(type=midi.type, ticks_per_beat=midi.ticks_per_beat)
    for index, track in enumerate(midi.tracks):
        new = mido.MidiTrack(); output.tracks.append(new)
        if index == 0: new.append(mido.MetaMessage('set_tempo', tempo=tempo, time=0))
        elapsed = 0
        for msg in track:
            elapsed += msg.time
            if msg.type == 'set_tempo': continue
            new.append(msg.copy(time=elapsed)); elapsed = 0
        if elapsed:
            if new and new[-1].type == 'end_of_track': new[-1].time += elapsed
            else: new.append(mido.MetaMessage('end_of_track', time=elapsed))
    destination = Path(destination)
    with tempfile.NamedTemporaryFile(suffix='.mid', dir=destination.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        output.save(temporary)
        mido.MidiFile(temporary)
        os.replace(temporary, destination)
    finally: temporary.unlink(missing_ok=True)
    return tempo


def save_musicxml(notes, path, bpm=120, title=None, tempo_map=None, meter=(4,4), key_signature=None, freely=False, pedal_events=None, hide_performance_tempos=False, piano_hands=False, track_instruments=None, clarify_meter=True):
    from music21 import stream, note, chord, tempo, instrument, metadata, expressions, key, layout, meter as music_meter
    from .cleanup import pedal_intervals
    if not notes: raise ValueError('The score has no notes to export.')
    score = stream.Score()
    score.metadata = metadata.Metadata()
    score.metadata.title = (title or Path(path).stem).strip() or 'Untitled score'
    hands=[]
    for part_index, track in enumerate(sorted({n.track for n in notes})):
        part = stream.PartStaff() if piano_hands and track in (0,1) else stream.Part()
        info=(track_instruments or {}).get(track,{})
        if piano_hands and track in (0,1): voice_instrument=instrument.Piano()
        elif info.get('channel')==9: voice_instrument=instrument.Percussion()
        else: voice_instrument=instrument.instrumentFromMidiProgram(info.get('program',0))
        if info.get('name'): voice_instrument.partName=info['name']
        part.insert(0,voice_instrument)
        part.insert(0, music_meter.TimeSignature(f'{meter[0]}/{meter[1]}'))
        if key_signature: part.insert(0,key.Key(key_signature))
        if freely and part_index == 0: part.insert(0,expressions.TextExpression('Freely'))
        for index,(position, microseconds) in enumerate(tempo_map or [(0,mido.bpm2tempo(bpm))]):
            mark=tempo.MetronomeMark(number=round(mido.tempo2bpm(microseconds), 4))
            if hide_performance_tempos and index: mark.style.hideObjectOnPrint=True
            part.insert(position,mark)
        groups = defaultdict(list)
        for n in notes:
            if n.track == track: groups[(n.start,n.duration)].append(n)
        created=[]
        for (start,duration), group in groups.items():
            items=[]
            for n in group:
                item = note.Note(n.pitch, quarterLength=duration)
                item.volume.velocity = n.velocity
                items.append(item)
            notation=items[0] if len(items) == 1 else chord.Chord(items, quarterLength=duration)
            # In 4/4, reveal the half-bar when an attack within the first
            # half continues across beat three. Bar-line attacks and long
            # notes starting there are left to the notation engine.
            measure_start = math.floor(start / 4) * 4
            half = measure_start + 2
            if (clarify_meter and meter == (4,4) and start > measure_start + 1e-8
                    and start < half - 1e-8 and start + duration > half + 1e-8
                    and not any(other_start < start + duration - 1e-8 and other_start + other_duration > start + 1e-8
                                for other_start,other_duration in groups if (other_start,other_duration) != (start,duration))):
                left, right = notation.splitAtQuarterLength(half - start)
                part.insert(start,left); part.insert(half,right)
                created.append((start,half-start,{n.channel for n in group},left))
                created.append((half,start+duration-half,{n.channel for n in group},right))
            else:
                part.insert(start,notation); created.append((start,duration,{n.channel for n in group},notation))
        for channel,intervals in pedal_intervals(pedal_events or []).items():
            for down,up in intervals:
                affected=sorted((entry for entry in created if channel in entry[2] and down<=entry[0]<up),key=lambda entry:entry[0])
                if affected:
                    pedal=expressions.PedalMark(affected[0][3],affected[-1][3])
                    part.insert(0,pedal)
        score.insert(0, part)
        if piano_hands and track in (0,1): hands.append(part)
    if len(hands)==2: score.insert(0,layout.StaffGroup(hands,symbol='brace',barTogether=True))
    destination = Path(path)
    with tempfile.NamedTemporaryFile(suffix='.musicxml', dir=destination.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        score.write('musicxml', fp=str(temporary))
        tree = ET.parse(temporary)
        if len(tree.findall('.//note/pitch')) < len(notes):
            raise ValueError('The MusicXML export is missing notes; the existing file was not replaced.')
        # Music21 numbers overlapping voices from zero. Some notation programs
        # interpret voice 0 as no voice and omit those notes on import.
        for part in tree.findall('./part'):
            voices=part.findall('.//voice')
            if any(voice.text == '0' for voice in voices):
                for voice in voices:
                    if voice.text and voice.text.isdecimal(): voice.text=str(int(voice.text)+1)
            if hide_performance_tempos:
                seen_tempo=False
                for direction in part.findall('.//direction'):
                    kind=direction.find('direction-type'); sound=direction.find('sound')
                    mark=kind.find('metronome') if kind is not None else None
                    if mark is not None and sound is not None and sound.get('tempo'):
                        if seen_tempo:
                            index=list(kind).index(mark); kind.remove(mark); kind.insert(index,ET.Element('words'))
                        seen_tempo=True
        with temporary.open('wb') as output:
            output.write(b'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">\n')
            tree.write(output, encoding='utf-8')
        # Verify the logical pitch and duration of quantized grand-staff MIDI
        # before replacing the destination. Other score types retain their
        # existing export path because their semantics need a broader checker.
        if (piano_hands and meter == (4,4)
                and all(n.track in (0,1) and n.channel != 9 and
                        abs(n.start*4-round(n.start*4)) < 1e-7 and
                        abs(n.duration*4-round(n.duration*4)) < 1e-7 for n in notes)):
            from .notation_verify import verify_piano_notes
            verify_piano_notes(notes,temporary)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
