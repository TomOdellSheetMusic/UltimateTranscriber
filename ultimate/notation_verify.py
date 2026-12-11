"""Verify logical pitched events in regular, constant-meter MusicXML."""
from collections import Counter
from fractions import Fraction
import xml.etree.ElementTree as ET


def pitched_events(path, meter=(4,4)):
    """Return a multiset of (staff, pitch, start, end), merging tied notes.

    This checker deliberately rejects partial bars, changing meters, grace
    notes and unmatched ties. Positions are in quarter notes. It is not a
    comparison of dynamics, pedal or other notation.
    """
    root=ET.parse(path).getroot()
    if root.tag != 'score-partwise': raise ValueError('Only partwise MusicXML is supported.')
    length=Fraction(meter[0]*4,meter[1]); result=Counter(); open_ties={}
    for part_index, part in enumerate(root.findall('part')):
        divisions=1
        for index,measure in enumerate(part.findall('measure')):
            if measure.get('implicit') == 'yes': raise ValueError('Pickup measures need separate handling.')
            spec=measure.find('attributes/time')
            if spec is not None and (spec.findtext('beats'),spec.findtext('beat-type')) != (str(meter[0]),str(meter[1])):
                raise ValueError('Changing or unsupported meter.')
            divtext=measure.findtext('attributes/divisions')
            if divtext: divisions=int(divtext)
            if divisions <= 0: raise ValueError('Invalid divisions.')
            cursor=Fraction(0); previous=Fraction(0)
            for item in measure:
                if item.tag in ('backup','forward'):
                    delta=Fraction(int(item.findtext('duration')),divisions)
                    cursor += delta if item.tag=='forward' else -delta
                    if cursor < 0: raise ValueError('Invalid MusicXML cursor.')
                elif item.tag=='note':
                    if item.find('grace') is not None: raise ValueError('Grace notes need separate handling.')
                    duration=Fraction(int(item.findtext('duration') or 0),divisions)
                    is_chord=item.find('chord') is not None; onset=previous if is_chord else cursor
                    if not is_chord: previous=onset; cursor+=duration
                    pitch=item.find('pitch')
                    if pitch is None: continue
                    pitchid=(pitch.findtext('step'),pitch.findtext('alter') or '0',pitch.findtext('octave'))
                    staff=item.findtext('staff') or '1'; voice=item.findtext('voice') or '1'
                    key=(part_index,staff,voice,pitchid); start=index*length+onset
                    types={x.get('type') for x in item.findall('tie')}
                    if 'stop' in types:
                        if key not in open_ties: raise ValueError(f'Tie stop without start: {key}')
                        begin,last=open_ties.pop(key)
                        if last != start: raise ValueError(f'Noncontiguous tie: {key}')
                    else: begin=start
                    if 'start' in types:
                        if key in open_ties: raise ValueError(f'Overlapping tie chains: {key}')
                        open_ties[key]=(begin,start+duration)
                    else: result[(part_index,staff,pitchid,begin,start+duration)]+=1
    if open_ties: raise ValueError('Open tie chains remain.')
    return result


def half_bar_crossings(path):
    """List pitched fragments that start inside the first half of a 4/4 bar and cross its midpoint.

    This reports candidates for human review; context and engraving convention
    may justify an unsplit note. Unsupported meters and grace notes are rejected.
    """
    root=ET.parse(path).getroot()
    if root.tag != 'score-partwise': raise ValueError('Only partwise MusicXML is supported.')
    findings=[]
    for part in root.findall('part'):
        divisions=1
        for index,measure in enumerate(part.findall('measure')):
            if measure.get('implicit') == 'yes': raise ValueError('Pickup measures need separate handling.')
            spec=measure.find('attributes/time')
            if spec is not None and (spec.findtext('beats'),spec.findtext('beat-type')) != ('4','4'): raise ValueError('Only 4/4 is supported.')
            divtext=measure.findtext('attributes/divisions')
            if divtext: divisions=int(divtext)
            if divisions <= 0: raise ValueError('Invalid divisions.')
            cursor=Fraction(0); previous=Fraction(0)
            for item in measure:
                if item.tag in ('backup','forward'):
                    delta=Fraction(int(item.findtext('duration')),divisions); cursor+=delta if item.tag=='forward' else -delta
                    if cursor<0: raise ValueError('Invalid MusicXML cursor.')
                elif item.tag=='note':
                    if item.find('grace') is not None: raise ValueError('Grace notes need separate handling.')
                    duration=Fraction(int(item.findtext('duration') or 0),divisions)
                    is_chord=item.find('chord') is not None; onset=previous if is_chord else cursor
                    if not is_chord: previous=onset; cursor+=duration
                    if item.find('pitch') is not None and 0<onset<2<onset+duration:
                        findings.append({'measure':measure.get('number',str(index+1)),'staff':item.findtext('staff') or '1','voice':item.findtext('voice') or '1','onset_quarters':float(onset)})
    return findings


def verify_piano_notes(notes, path):
    """Check MIDI pitches, score onsets and durations against written tie chains."""
    expected=Counter((n.pitch,round(n.start,6),round(n.start+n.duration,6)) for n in notes)
    actual=Counter(); semitones={'C':0,'D':2,'E':4,'F':5,'G':7,'A':9,'B':11}
    for (_,_,(step,alter,octave),start,end),count in pitched_events(path).items():
        value=float(alter)
        if not value.is_integer(): raise ValueError('Microtonal pitch cannot be verified against MIDI.')
        midi=12*(int(octave)+1)+semitones[step]+int(value)
        actual[(midi,round(float(start),6),round(float(end),6))]+=count
    if actual != expected:
        raise ValueError(f'MusicXML note verification failed: {sum((expected-actual).values())} expected and {sum((actual-expected).values())} unexpected note events.')
    return sum(actual.values())
