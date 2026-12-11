"""Conservative MusicXML rhythm rewriting after voice assignment.

Only pitched notes in constant 4/4, using simple binary durations, are
changed. Ties are checked against the original score before it is saved.
"""
from copy import deepcopy
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
import os
import tempfile
import xml.etree.ElementTree as ET
from .notation_verify import pitched_events

_VALUES=[(Fraction(4),'whole',0),(Fraction(3),'half',1),(Fraction(2),'half',0),
         (Fraction(3,2),'quarter',1),(Fraction(1),'quarter',0),
         (Fraction(3,4),'eighth',1),(Fraction(1,2),'eighth',0),
         (Fraction(3,8),'16th',1),(Fraction(1,4),'16th',0),
         (Fraction(3,16),'32nd',1),(Fraction(1,8),'32nd',0),
         (Fraction(3,32),'64th',1),(Fraction(1,16),'64th',0),
         (Fraction(1,32),'128th',0)]


@lru_cache(maxsize=1024)
def _spell(duration):
    if duration==0: return ()
    candidates=[]
    for value,kind,dots in _VALUES:
        if value>duration: continue
        rest=_spell(duration-value)
        if rest is not None: candidates.append(((value,kind,dots),)+rest)
    return min(candidates,key=lambda x:(len(x),sum(v[2] for v in x),tuple(-v[0] for v in x))) if candidates else None


def _set_ties(note, stop, start):
    for item in list(note.findall('tie')): note.remove(item)
    position=list(note).index(note.find('duration'))+1
    for offset,value in enumerate((['stop'] if stop else [])+(['start'] if start else [])):
        note.insert(position+offset,ET.Element('tie',{'type':value}))
    notations=note.find('notations')
    if notations is None:
        notations=ET.SubElement(note,'notations')
    for item in list(notations.findall('tied')): notations.remove(item)
    for value in (['stop'] if stop else [])+(['start'] if start else []):
        ET.SubElement(notations,'tied',{'type':value})
    if not len(notations): note.remove(notations)


def _piece(note, duration, kind, dots, divisions, first, last):
    part=deepcopy(note)
    existing={x.get('type') for x in note.findall('tie')}
    if not first:
        part.attrib.pop('id',None)
        for tag in ('accidental','beam','lyric'):
            for item in list(part.findall(tag)): part.remove(item)
        for item in list(part.findall('notations')): part.remove(item)
    part.find('duration').text=str(int(duration*divisions))
    oldtype=part.find('type')
    if oldtype is None: raise ValueError('A pitched note has no written type.')
    oldtype.text=kind
    for item in list(part.findall('dot')): part.remove(item)
    insert=list(part).index(oldtype)+1
    for _ in range(dots): part.insert(insert,ET.Element('dot')); insert+=1
    _set_ties(part, 'stop' in existing or not first, 'start' in existing or not last)
    return part


def clarify_rhythm(source,destination):
    """Split midpoint crossings and multiple dots; preserve all logical pitches.

    Unsupported tuplets and ornaments are left unchanged and counted. This
    creates a separate file and refuses to save if pitch/timing ties differ.
    """
    source=Path(source); destination=Path(destination)
    if source.resolve()==destination.resolve(): raise ValueError('Choose a separate output file.')
    before=pitched_events(source); tree=ET.parse(source); root=tree.getroot()
    counts={'midpoint_groups_split':0,'multi_dot_groups_split':0,'unsupported_groups':0}
    for part in root.findall('part'):
        divisions=1
        for measure in part.findall('measure'):
            div=measure.findtext('attributes/divisions')
            if div: divisions=int(div)
            children=list(measure); cursor=Fraction(0); replacements=[]; i=0
            while i<len(children):
                node=children[i]
                if node.tag in ('backup','forward'):
                    amount=Fraction(int(node.findtext('duration')),divisions); cursor+=amount if node.tag=='forward' else -amount
                elif node.tag=='note' and node.find('chord') is None:
                    duration=Fraction(int(node.findtext('duration') or 0),divisions); start=cursor; cursor+=duration
                    group=[node]; j=i+1
                    while j<len(children) and children[j].tag=='note' and children[j].find('chord') is not None:
                        group.append(children[j]); j+=1
                    crossing=0<start<2<start+duration
                    multidot=any(len(n.findall('dot'))>1 for n in group)
                    if (crossing or multidot) and node.find('pitch') is not None:
                        unsupported=any(n.find('pitch') is None or n.find('grace') is not None or n.find('time-modification') is not None or n.findtext('duration')!=node.findtext('duration') or n.find('type') is None or n.find('lyric') is not None or any(x.tag!='tied' for notation in n.findall('notations') for x in notation) for n in group)
                        parts=[Fraction(2)-start,duration-(Fraction(2)-start)] if crossing else [duration]
                        spells=[_spell(x) for x in parts] if not unsupported else []
                        if unsupported or any(x is None for x in spells) or any((v*divisions).denominator!=1 for spell in spells for v,_,_ in spell):
                            counts['unsupported_groups']+=1
                        else:
                            pieces=[v for spell in spells for v in spell]; new=[]
                            for k,(value,kind,dots) in enumerate(pieces):
                                new.extend(_piece(n,value,kind,dots,divisions,k==0,k==len(pieces)-1) for n in group)
                            replacements.append((group,new))
                            counts['midpoint_groups_split']+=int(crossing); counts['multi_dot_groups_split']+=int(multidot)
                    i=j-1
                i+=1
            for group,new in replacements:
                index=list(measure).index(group[0])
                for n in group: measure.remove(n)
                for k,n in enumerate(new): measure.insert(index+k,n)
    with tempfile.NamedTemporaryFile(dir=destination.parent,suffix='.musicxml',delete=False) as handle: tmp=Path(handle.name)
    try:
        tree.write(tmp,encoding='utf-8',xml_declaration=True)
        if pitched_events(tmp)!=before: raise ValueError('Rhythm rewriting changed logical pitched events.')
        os.replace(tmp,destination)
    finally: tmp.unlink(missing_ok=True)
    return counts
