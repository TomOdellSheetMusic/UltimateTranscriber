"""Conservative presentation changes for MusicXML notation."""
from pathlib import Path
import os
import tempfile
import xml.etree.ElementTree as ET


def hide_empty_voice_rests(source, destination):
    """Hide filler rests in voices with no notes on a staff in that measure.

    Keep every rest and its duration in MusicXML; only its display flag changes.
    Rests on a completely silent staff, and rests in active voices, stay visible.
    """
    if Path(source).resolve() == Path(destination).resolve():
        raise ValueError('Choose a different destination to preserve the original score.')
    tree=ET.parse(source); root=tree.getroot(); before=ET.tostring(root,encoding='utf-8'); changed=[]
    for measure in root.findall('.//part/measure'):
        notes=measure.findall('note')
        active={(n.findtext('staff'),n.findtext('voice')) for n in notes if n.find('pitch') is not None or n.find('unpitched') is not None}
        active_staves={staff for staff,voice in active if staff is not None and voice is not None}
        for note in notes:
            staff=note.findtext('staff'); voice=note.findtext('voice')
            if note.find('rest') is not None and staff in active_staves and voice is not None and (staff,voice) not in active and 'print-object' not in note.attrib:
                note.set('print-object','no'); changed.append(note)
    for note in changed: del note.attrib['print-object']
    if ET.tostring(root,encoding='utf-8') != before: raise ValueError('Score verification failed.')
    for note in changed: note.set('print-object','no')
    target=Path(destination)
    with tempfile.NamedTemporaryFile(suffix='.musicxml',dir=target.parent,delete=False) as handle: temp=Path(handle.name)
    try:
        tree.write(temp,encoding='utf-8',xml_declaration=True); ET.parse(temp); os.replace(temp,target)
    finally: temp.unlink(missing_ok=True)
    return len(changed)


def remove_hidden_tempo_changes(source, destination):
    """Create a notation copy without hidden tempo-only directions.

    This changes playback tempo; only directions with empty words and a tempo
    sound are removed. A visible tempo mark and every other direction stay.
    """
    if Path(source).resolve() == Path(destination).resolve():
        raise ValueError('Choose a different destination to preserve the original score.')
    tree=ET.parse(source); root=tree.getroot(); removed=0
    for measure in root.findall('.//part/measure'):
        for direction in list(measure.findall('direction')):
            kind=direction.find('direction-type'); sound=direction.find('sound')
            if kind is None or sound is None or set(sound.attrib) != {'tempo'} or len(sound): continue
            if len(kind)!=1 or kind[0].tag!='words' or (kind[0].text or '').strip() or kind[0].attrib or len(kind[0]): continue
            if any(child.tag not in ('direction-type','offset','staff','sound') for child in direction): continue
            measure.remove(direction); removed+=1
    target=Path(destination)
    with tempfile.NamedTemporaryFile(suffix='.musicxml',dir=target.parent,delete=False) as handle: temp=Path(handle.name)
    try:
        tree.write(temp,encoding='utf-8',xml_declaration=True); ET.parse(temp); os.replace(temp,target)
    finally: temp.unlink(missing_ok=True)
    return removed


def hide_redundant_secondary_rests(source, destination):
    """Hide a secondary-voice rest only when another voice sounds throughout it.

    This is a conservative presentation-only rule. Durations, notes and the
    rests themselves stay in the document. Tuplet timing is taken directly
    from MusicXML divisions; full-measure rests and primary-voice rests remain.
    """
    if Path(source).resolve() == Path(destination).resolve():
        raise ValueError('Choose a different destination to preserve the original score.')
    tree=ET.parse(source); root=tree.getroot(); before=ET.tostring(root,encoding='utf-8'); changed=[]
    for measure in root.findall('.//part/measure'):
        cursor=0; last_onset=0; events=[]
        for item in measure:
            if item.tag == 'backup': cursor-=int(item.findtext('duration') or 0)
            elif item.tag == 'forward': cursor+=int(item.findtext('duration') or 0)
            elif item.tag == 'note':
                duration=int(item.findtext('duration') or 0)
                chord=item.find('chord') is not None; onset=last_onset if chord else cursor
                if not chord: last_onset=onset
                events.append((item,onset,onset+duration,item.findtext('staff'),item.findtext('voice')))
                if not chord and item.find('grace') is None: cursor+=duration
        pitched=[(a,b,staff,voice) for n,a,b,staff,voice in events if n.find('pitch') is not None or n.find('unpitched') is not None]
        active={}
        for a,b,staff,voice in pitched:
            if staff is not None and voice is not None: active.setdefault(staff,set()).add(voice)
        for n,start,end,staff,voice in events:
            rest=n.find('rest')
            if rest is None or rest.get('measure')=='yes' or end<=start or staff not in active or voice is None or 'print-object' in n.attrib: continue
            # Primary voice keeps explicit silence; nonnumeric voice labels are left untouched.
            if not voice.isdecimal() or any(not v.isdecimal() for v in active[staff]): continue
            if int(voice) == min(map(int,active[staff])): continue
            spans=sorted((a,b) for a,b,other_staff,other_voice in pitched if other_staff==staff and other_voice!=voice and b>start and a<end)
            covered=start
            for a,b in spans:
                if a>covered: break
                covered=max(covered,b)
                if covered>=end: break
            if covered>=end:
                n.set('print-object','no'); changed.append(n)
    for n in changed: del n.attrib['print-object']
    if ET.tostring(root,encoding='utf-8') != before: raise ValueError('Score verification failed.')
    for n in changed: n.set('print-object','no')
    target=Path(destination)
    with tempfile.NamedTemporaryFile(suffix='.musicxml',dir=target.parent,delete=False) as handle: temp=Path(handle.name)
    try:
        tree.write(temp,encoding='utf-8',xml_declaration=True); ET.parse(temp); os.replace(temp,target)
    finally: temp.unlink(missing_ok=True)
    return len(changed)


def hide_all_secondary_voice_rests(source, destination):
    """Hide rests outside the first numbered voice on each staff.

    The smallest numeric voice number used on a staff is its first voice, so
    a second staff numbered 5?8 is handled correctly. Missing staff or voice
    values use MusicXML's usual single-staff, first-voice default. Rests and
    their durations remain in the file; existing explicit visibility on
    secondary rests is overridden. Nonnumeric voice labels are rejected rather
    than guessing which is the first voice.
    """
    if Path(source).resolve() == Path(destination).resolve():
        raise ValueError('Choose a different destination to preserve the original score.')
    tree=ET.parse(source); root=tree.getroot()
    if root.tag != 'score-partwise': raise ValueError('Only partwise MusicXML is supported.')
    changed=[]
    for part in root.findall('part'):
        notes=part.findall('./measure/note'); primary={}
        for note in notes:
            staff=note.findtext('staff') or '1'; voice=note.findtext('voice') or '1'
            if not voice.isdecimal(): raise ValueError(f'Cannot determine first voice on staff {staff}: {voice!r} is not numeric.')
            number=int(voice); primary[staff]=min(primary.get(staff,number),number)
        for note in notes:
            if note.find('rest') is None: continue
            staff=note.findtext('staff') or '1'; voice=int(note.findtext('voice') or '1')
            if voice != primary[staff] and note.get('print-object') != 'no':
                previous=note.get('print-object'); note.set('print-object','no'); changed.append((note,previous))
    target=Path(destination)
    with tempfile.NamedTemporaryFile(suffix='.musicxml',dir=target.parent,delete=False) as handle: temp=Path(handle.name)
    try:
        tree.write(temp,encoding='utf-8',xml_declaration=True); ET.parse(temp); os.replace(temp,target)
    finally: temp.unlink(missing_ok=True)
    return len(changed)
