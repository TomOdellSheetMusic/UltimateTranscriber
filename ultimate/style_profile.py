"""Calibrate and evaluate reference-derived duration proposals.

Profiles contain learned examples and diagnostics, never the source files.
No score notes are changed by training or validation.
"""
from pathlib import Path
import hashlib
import json
import os
import tempfile
import math
from . import score, cleanup
from .piano_reference import read_reference
from .style_memory import align_reference, build_examples, evaluate_short_left


def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()


def examples_from_files(reference_path, midi_path, beats):
    reference=read_reference(Path(reference_path))
    notes=score.read_midi(midi_path); tempo,_=score.midi_timing(midi_path)
    events,_=cleanup.expression_events(midi_path)
    alignment=align_reference(reference,notes,tempo,beats)
    coverage=len(alignment.matches)/len(reference) if reference else 0
    if len(alignment.matches)<30 or coverage<.30:
        raise ValueError(f'Weak reference alignment: {len(alignment.matches)} of {len(reference)} reference notes matched. Check the recording and beat grid.')
    examples=build_examples(reference,notes,tempo,events,beats,alignment)
    return examples, {'reference_notes':len(reference),'transcription_notes':len(notes),'matched_notes':len(alignment.matches),
                      'reference_coverage':round(coverage,4),'anchor_seconds':round(float(beats[alignment.anchor_index]),3),
                      'beats_per_detected':alignment.beats_per_detected,'candidates_tested':alignment.candidate_count,
                      'runner_up_matches':alignment.runner_up_matches,
                      'ambiguous_alignment':(len(alignment.matches)-alignment.runner_up_matches)<.05*len(reference),
                      'warning':'Anchor and beat level were selected to maximize matches on this same score.'}


def calibrate(reference_path,midi_path,beats):
    examples,alignment=examples_from_files(reference_path,midi_path,beats)
    result=evaluate_short_left(examples)
    return {'version':1, 'source':{'reference_sha256':sha256(reference_path),'midi_sha256':sha256(midi_path)},
            'alignment':alignment,'cross_validation':result,'independent_validation':None,'examples':examples}


def check_profile(profile):
    if not isinstance(profile,dict) or profile.get('version')!=1 or not isinstance(profile.get('examples'),list): raise ValueError('Invalid style profile.')
    rows=profile['examples']
    if not 15<=len(rows)<=5000: raise ValueError('Invalid profile example count.')
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('features'),list) or len(row['features'])!=6: raise ValueError('Invalid profile features.')
        vals=row['features']+[row.get('duration'),row.get('beat')]
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in vals): raise ValueError('Invalid profile numbers.')
        if (not 0<=row['features'][0]<=127 or row['features'][1] not in (0,1) or not 0<=row['features'][2]<4
                or not 0<row['features'][3]<=256 or not 0<row['features'][4]<=4 or not 0<=row['features'][5]<=4
                or not 0<row['duration']<=32 or row['beat']<0):
            raise ValueError('Profile example outside supported range.')
    return rows


def validate(profile,reference_path,midi_path,beats):
    check_profile(profile)
    reference_hash=sha256(reference_path);midi_hash=sha256(midi_path)
    if reference_hash==profile.get('source',{}).get('reference_sha256') or midi_hash==profile.get('source',{}).get('midi_sha256'):
        raise ValueError('Use a different reference score and MIDI for independent validation.')
    examples,alignment=examples_from_files(reference_path,midi_path,beats)
    report=evaluate_short_left(examples,profile['examples'])
    enough=report['sufficient_independent_evidence'];candidate=report['suggestion_mae_beats'];baseline=report['pedal_mae_beats_on_same_examples']
    passed=bool(enough and not alignment['ambiguous_alignment'] and not profile.get('alignment',{}).get('ambiguous_alignment',True) and candidate is not None and baseline is not None and baseline>0 and candidate <= .9*baseline)
    return {'reference_sha256':reference_hash,'midi_sha256':midi_hash,'alignment':alignment,'metrics':report,
            'gate_passed':passed,'gate_rule':'At least 30 suggestions, unambiguous training and test alignments, and at least 10% lower mean duration error than the pedal estimate on those same matched notes.',
            'warning':'One held-out song does not establish reliability on other music; matching hashes cannot prove recordings differ.'}


def write_profile(path, profile):
    target=Path(path);target.parent.mkdir(parents=True,exist_ok=True);temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',suffix='.json',dir=target.parent,delete=False) as handle:
            temp=Path(handle.name)
            json.dump(profile,handle,ensure_ascii=False,indent=2,allow_nan=False)
        os.replace(temp,target)
    finally:
        if temp is not None: temp.unlink(missing_ok=True)
