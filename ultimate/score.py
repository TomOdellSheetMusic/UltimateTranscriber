from dataclasses import dataclass
from pathlib import Path
from bisect import bisect_right
from collections import Counter
import math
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


def read_midi(path):
    midi = mido.MidiFile(path)
    notes = []
    for track_no, track in enumerate(midi.tracks):
        ticks = 0
        active = {}
        for msg in track:
            ticks += msg.time
            if msg.type == "note_on" and msg.velocity:
                active.setdefault((msg.channel, msg.note), []).append((ticks, msg.velocity))
            elif msg.type in ("note_off", "note_on"):
                key = (msg.channel, msg.note)
                if active.get(key):
                    start, velocity = active[key].pop(0)
                    notes.append(Note(msg.note, start / midi.ticks_per_beat, (ticks-start) / midi.ticks_per_beat, velocity, track_no))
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
        aligned.append(Note(n.pitch,start,max(.001,end-start),n.velocity,n.track))
    tempos = {0.0: round(intervals[0]*1000000)}
    for i,interval in enumerate(intervals):
        pos = position(beats[i]); tempos[pos] = round(interval*1000000)
    return aligned, sorted(tempos.items()), (meter,4)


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
        result.append(Note(n.pitch, start, duration, n.velocity, (0 if n.pitch >= split else 1) if split is not None else n.track))
    if max_polyphony:
        selected = []
        for n in sorted(result, key=lambda x: (x.start, -x.velocity)):
            if sum(x.track == n.track and x.start <= n.start < x.start+x.duration for x in selected) < max_polyphony:
                selected.append(n)
        result = selected
    return result


def save_midi(notes, path, bpm=120, tempo_map=None, meter=(4,4)):
    midi = mido.MidiFile(ticks_per_beat=480)
    for track_id in sorted({n.track for n in notes} or {0}):
        track = mido.MidiTrack(); midi.tracks.append(track)
        events = []
        if len(midi.tracks) == 1:
            track.append(mido.MetaMessage('time_signature', numerator=meter[0], denominator=meter[1]))
            for position,tempo in (tempo_map or [(0,mido.bpm2tempo(bpm))]):
                events.append((round(position*480), -1, mido.MetaMessage('set_tempo', tempo=tempo)))
        for n in notes:
            if n.track == track_id:
                events.extend([(round(n.start*480), 1, n), (round((n.start+n.duration)*480), 0, n)])
        last = 0
        for tick, on, n in sorted(events, key=lambda x: (x[0], x[1])):
            msg = n.copy(time=max(0,tick-last)) if on == -1 else mido.Message('note_on' if on else 'note_off', note=n.pitch, velocity=n.velocity if on else 0, time=max(0,tick-last))
            track.append(msg)
            last = tick
    midi.save(path)


def save_musicxml(notes, path, bpm=120, title=None, tempo_map=None, meter=(4,4)):
    from music21 import stream, note, tempo, instrument, metadata, meter as music_meter
    if not notes: raise ValueError('The score has no notes to export.')
    score = stream.Score()
    score.metadata = metadata.Metadata()
    score.metadata.title = (title or Path(path).stem).strip() or 'Untitled score'
    for track in sorted({n.track for n in notes}):
        part = stream.Part()
        part.insert(0, instrument.Piano())
        part.insert(0, music_meter.TimeSignature(f'{meter[0]}/{meter[1]}'))
        for position, microseconds in (tempo_map or [(0,mido.bpm2tempo(bpm))]):
            part.insert(position, tempo.MetronomeMark(number=round(mido.tempo2bpm(microseconds), 4)))
        for n in notes:
            if n.track == track:
                item = note.Note(n.pitch, quarterLength=n.duration)
                item.volume.velocity = n.velocity
                part.insert(n.start, item)
        score.insert(0, part)
    destination = Path(path)
    with tempfile.NamedTemporaryFile(suffix='.musicxml', dir=destination.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        score.write('musicxml', fp=str(temporary))
        tree = ET.parse(temporary)
        if len(tree.findall('.//note/pitch')) < len(notes):
            raise ValueError('The MusicXML export is missing notes; the existing file was not replaced.')
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
