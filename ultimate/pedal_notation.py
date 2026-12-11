"""Add explicit sustain-pedal directions to a separate MusicXML score copy."""
from copy import deepcopy
from pathlib import Path
import math
import os
import tempfile
import xml.etree.ElementTree as ET


def add_pedal_directions(source, destination, events, meter, minimum_visible_press=0):
    """Place CC64 state transitions in a regular, single-part piano score.

    ``events`` use score quarter-note positions, already aligned and shifted.
    Existing score XML is compared after removing the inserted elements. The
    number of dropped transitions is returned for explicit reporting.
    """
    tree = ET.parse(source); root = tree.getroot()
    parts = root.findall('part')
    if len(parts) != 1: raise ValueError('Pedal notation requires one MusicXML part.')
    measures = parts[0].findall('measure')
    if not measures: raise ValueError('Score contains no measures.')
    divisions = measures[0].findtext('attributes/divisions')
    if not divisions: raise ValueError('Score does not specify divisions.')
    divisions = int(divisions)
    if any(m.find('attributes/divisions') is not None and int(m.findtext('attributes/divisions')) != divisions for m in measures):
        raise ValueError('Changing divisions are not supported for pedal directions.')
    length = meter[0] * 4 / meter[1]
    if not math.isfinite(minimum_visible_press) or minimum_visible_press<0: raise ValueError('Minimum pedal press must be non-negative.')
    per_measure = {}; ordered=[]
    state = {}; transitions = 0; skipped = 0
    for position, msg in sorted(events, key=lambda event: event[0]):
        if msg.type != 'control_change' or msg.control != 64: continue
        down = msg.value >= 64
        if state.get(msg.channel, False) == down: continue
        state[msg.channel] = down
        index = math.floor(max(0,position) / length)
        if index >= len(measures): skipped += 1; continue
        transitions += 1
        ordered.append((position,down,msg.channel,index))
    hidden=set(); short_presses=[]; pending={}
    for i,(position,down,channel,index) in enumerate(ordered):
        if down: pending[channel]=(i,position)
        elif channel in pending:
            start_index,start=pending.pop(channel)
            if position-start < minimum_visible_press:
                hidden.update((start_index,i)); short_presses.append({'channel':channel,'start':start,'end':position})
    for i,(position,down,channel,index) in enumerate(ordered):
        per_measure.setdefault(index, []).append((position - index * length, down, i in hidden))
    original = ET.tostring(root, encoding='utf-8')
    inserted=[]
    def direction_for(offset,down,invisible):
        direction=ET.Element('direction', {'placement':'below'})
        kind=ET.SubElement(direction,'direction-type')
        if invisible:
            ET.SubElement(kind,'words',{'print-object':'no'})
        else:
            ET.SubElement(kind,'pedal', {'type':'start' if down else 'stop','line':'yes'})
        ET.SubElement(direction,'offset').text=str(max(0,round(offset*divisions)))
        ET.SubElement(direction,'staff').text='2'
        if invisible: ET.SubElement(direction,'sound',{'damper-pedal':'yes' if down else 'no'})
        return direction
    for index, actions in per_measure.items():
        measure = measures[index]
        at = 1 if len(measure) and measure[0].tag == 'attributes' else 0
        for offset, down, invisible in actions:
            direction=direction_for(offset,down,invisible)
            measure.insert(at,direction); at+=1; inserted.append((measure,direction))
    for parent,direction in inserted: parent.remove(direction)
    if ET.tostring(root, encoding='utf-8') != original:
        raise ValueError('Non-pedal score content changed unexpectedly.')
    for index, actions in per_measure.items():
        measure=measures[index]; at=1 if len(measure) and measure[0].tag=='attributes' else 0
        for offset,down,invisible in actions:
            direction=direction_for(offset,down,invisible)
            measure.insert(at,direction); at+=1
    destination=Path(destination)
    with tempfile.NamedTemporaryFile(dir=destination.parent,suffix='.musicxml',delete=False) as f: temporary=Path(f.name)
    try:
        tree.write(temporary,encoding='utf-8',xml_declaration=True)
        ET.parse(temporary)
        os.replace(temporary,destination)
    finally: temporary.unlink(missing_ok=True)
    return {'directions': transitions, 'outside_score': skipped,'hidden_short_presses':short_presses}
