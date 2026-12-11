"""Read reference note events from a conservative subset of MuseScore 2/3.

This parser is for evaluation and style learning, never for rewriting a score.
It rejects notation it cannot interpret instead of silently inventing labels.
"""
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
import xml.etree.ElementTree as ET
from .sheet_library import score_xml


@dataclass(frozen=True)
class ReferenceNote:
    pitch: int
    onset: Fraction
    duration: Fraction
    hand: int


def read_reference(path):
    root=ET.fromstring(score_xml(Path(path))); version=root.get('version','').split('.')[0]
    if root.tag!='museScore' or version not in ('2','3'): raise ValueError('Only MuseScore 2 and 3 references are supported.')
    score=root.find('Score')
    if score is None: raise ValueError('No score found.')
    if list(score.iter('Tuplet')) or list(score.iter('tuplet')): raise ValueError('Tuplets require a more complete reference parser.')
    staffs=score.findall('Staff')
    if len(staffs)!=2: raise ValueError('A two-staff piano reference is required.')
    signatures={(t.findtext('sigN'),t.findtext('sigD')) for t in score.iter('TimeSig')}
    if signatures and signatures!={('4','4')}: raise ValueError('Only constant 4/4 references are supported.')
    division=int(score.findtext('Division') or 480)
    duration_types={'whole':Fraction(4),'half':Fraction(2),'quarter':Fraction(1),'eighth':Fraction(1,2),'16th':Fraction(1,4),'32nd':Fraction(1,8),'64th':Fraction(1,16),'measure':Fraction(4)}
    atoms=[]; rows=[]; pending={}
    for staff_index,staff in enumerate(staffs):
        for measure_index,measure in enumerate(staff.findall('Measure')):
            if measure.get('len'): raise ValueError('Irregular or pickup measures are not supported.')
            voices=measure.findall('voice') if version=='3' else [measure]
            for voice in voices:
                at=Fraction(measure_index*4)
                for element in voice:
                    if element.tag=='tick': at=Fraction(int(element.text),division)
                    elif element.tag=='location':
                        at+=4*int(element.findtext('measures') or 0)+4*Fraction(element.findtext('fractions') or '0')
                    elif element.tag in ('Rest','Chord'):
                        if element.find('Tuplet') is not None or element.find('tuplet') is not None: raise ValueError('Tuplet notation is not supported.')
                        kind=element.findtext('durationType')
                        if kind not in duration_types: raise ValueError(f'Unsupported duration type {kind!r}.')
                        dots=int(element.findtext('dots') or 0)
                        length=duration_types[kind]*sum((Fraction(1,2)**i for i in range(dots+1)),Fraction(0))
                        if element.tag=='Chord':
                            if any(element.find(x) is not None for x in ('grace','acciaccatura','appoggiatura')): raise ValueError('Grace notes are not supported.')
                            for note in element.findall('Note'):
                                pitch=int(note.findtext('pitch')); hand=staff_index
                                if version=='2':
                                    end=note.find('endSpanner'); tie=note.find('Tie')
                                    incoming=('id',end.get('id')) if end is not None else None
                                    outgoing=('id',tie.get('id')) if tie is not None else None
                                else:
                                    spans=[x for x in note.findall('Spanner') if x.get('type')=='Tie']
                                    stops=[x for x in spans if x.find('prev') is not None]
                                    starts=[x for x in spans if x.find('next') is not None]
                                    if len(stops)>1 or len(starts)>1: raise ValueError('Ambiguous reference tie.')
                                    incoming=('at',hand,pitch,at) if stops else None
                                    outgoing=None
                                    if starts:
                                        location=starts[0].find('next/location')
                                        if location is None: raise ValueError('Tie target is missing.')
                                        target=at+4*int(location.findtext('measures') or 0)+4*Fraction(location.findtext('fractions') or '0')
                                        outgoing=('at',hand,pitch,target)
                                atoms.append((at,pitch,hand,length,incoming,outgoing))
                        at+=length
    for at,pitch,hand,length,incoming,outgoing in sorted(atoms,key=lambda x:(x[0],x[1],x[2])):
        if incoming is not None:
            if incoming not in pending: raise ValueError(f'Unmatched reference tie end: {incoming}.')
            obj=pending.pop(incoming)
            if obj[0]!=pitch or obj[2]!=hand or obj[3]!=at: raise ValueError('Noncontiguous reference tie.')
            obj[3]=at+length
        else:
            obj=[pitch,at,hand,at+length];rows.append(obj)
        if outgoing is not None:
            if outgoing in pending: raise ValueError('Ambiguous reference tie.')
            pending[outgoing]=obj
    if pending: raise ValueError('Unclosed reference ties.')
    return sorted((ReferenceNote(pitch,onset,end-onset,hand) for pitch,onset,hand,end in rows),key=lambda n:(n.onset,n.pitch,n.hand))
