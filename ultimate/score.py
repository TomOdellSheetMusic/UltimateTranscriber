from dataclasses import dataclass
from pathlib import Path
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


def save_midi(notes, path, bpm=120):
    midi = mido.MidiFile(ticks_per_beat=480)
    for track_id in sorted({n.track for n in notes} or {0}):
        track = mido.MidiTrack(); midi.tracks.append(track)
        if len(midi.tracks) == 1:
            track.append(mido.MetaMessage('set_tempo', tempo=mido.bpm2tempo(bpm)))
        events = []
        for n in notes:
            if n.track == track_id:
                events.extend([(round(n.start*480), 1, n), (round((n.start+n.duration)*480), 0, n)])
        last = 0
        for tick, on, n in sorted(events, key=lambda x: (x[0], x[1])):
            track.append(mido.Message('note_on' if on else 'note_off', note=n.pitch, velocity=n.velocity if on else 0, time=max(0,tick-last)))
            last = tick
    midi.save(path)


def save_musicxml(notes, path, bpm=120):
    from music21 import stream, note, tempo, instrument
    score = stream.Score()
    for track in sorted({n.track for n in notes}):
        part = stream.Part()
        part.insert(0, instrument.Piano())
        part.insert(0, tempo.MetronomeMark(number=bpm))
        for n in notes:
            if n.track == track:
                item = note.Note(n.pitch, quarterLength=n.duration)
                item.volume.velocity = n.velocity
                part.insert(n.start, item)
        score.insert(0, part)
    score.write('musicxml', fp=str(path))
