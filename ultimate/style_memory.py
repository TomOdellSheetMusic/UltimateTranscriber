"""Reference-assisted, explicit-duration suggestions for piano notation.

The reference supplies training examples, never notes to insert or delete.
Beat grids and meter interpretation remain user-reviewable estimates.
"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
import math
import statistics
from . import score, cleanup
from .piano_layout import assign_hands_contextual, estimate_pedal_sounding_lengths


@dataclass(frozen=True)
class Alignment:
    anchor_index: int
    beats_per_detected: float
    matches: tuple  # (reference index, performance index)
    candidate_count: int
    runner_up_matches: int = 0


def _position(seconds, beats, anchor, factor):
    i=max(0,min(len(beats)-2,bisect_right(beats,seconds)-1))
    return (i+(seconds-beats[i])/(beats[i+1]-beats[i])-anchor)*factor


def _seconds(position, beats, anchor, factor):
    x=anchor+float(position)/factor; i=math.floor(x)
    if i < 0 or i+1 >= len(beats): return None
    fraction=x-i
    return beats[i]*(1-fraction)+beats[i+1]*fraction


def _valid_beats(values):
    beats=[float(x) for x in values]
    if len(beats)<4 or any(not math.isfinite(x) or x<0 for x in beats) or any(b<=a for a,b in zip(beats,beats[1:])):
        raise ValueError('At least four strictly increasing finite beat times are required.')
    return beats


def align_reference(reference, notes, tempo_map, beat_times, tolerance=.15, max_anchor_seconds=30, factors=(1.0,2.0,.5)):
    """Find a beat anchor and tempo level using one-to-one pitch/onset matches.

    This is reference-assisted evaluation, not blind inference. A high match
    count is evidence of correspondence, not proof of correct alignment.
    """
    beats=_valid_beats(beat_times)
    if not reference or not notes: raise ValueError('Reference and transcription must contain notes.')
    if not math.isfinite(tolerance) or tolerance<=0: raise ValueError('Tolerance must be positive.')
    if any(not math.isfinite(x) or x<=0 for x in factors): raise ValueError('Tempo factors must be positive.')
    buckets=defaultdict(list)
    for i,n in enumerate(notes): buckets[n.pitch].append((cleanup.beat_seconds(n.start,tempo_map),i))
    for values in buckets.values(): values.sort()
    best=None; attempts=0; scores=[]
    for factor in factors:
        for anchor,t in enumerate(beats[:-1]):
            if t > max_anchor_seconds: break
            remaining={pitch: values[:] for pitch,values in buckets.items()}; matches=[]
            for j,n in enumerate(reference):
                time=_seconds(n.onset,beats,anchor,factor)
                if time is None: continue
                values=remaining.get(n.pitch,[]); pos=bisect_left(values,(time,-1))
                candidates=[(abs(values[k][0]-time),k) for k in (pos-1,pos) if 0<=k<len(values) and abs(values[k][0]-time)<=tolerance]
                if candidates:
                    _,k=min(candidates); _,i=values.pop(k); matches.append((j,i))
            attempts+=1
            scores.append((len(matches),anchor,float(factor)))
            if best is None or len(matches)>len(best.matches): best=Alignment(anchor,float(factor),tuple(matches),attempts)
    if best is None: raise ValueError('No candidate anchor was available.')
    alternative=max((count for count,anchor,factor in scores if factor!=best.beats_per_detected or abs(anchor-best.anchor_index)*factor>4),default=0)
    return Alignment(best.anchor_index,best.beats_per_detected,best.matches,attempts,alternative)


def make_features(notes, tempo_map, events, beat_times, anchor_index, factor):
    """Compute performance-only features in score beat units, in input order."""
    beats=_valid_beats(beat_times)
    if not isinstance(anchor_index,int) or anchor_index>=len(beats)-1 or not math.isfinite(factor) or factor<=0: raise ValueError('Invalid beat-grid hypothesis.')
    extended=estimate_pedal_sounding_lengths(notes,events,max_extension=8)
    aligned=[]; sounding=[]
    for raw,ext in zip(notes,extended):
        start=cleanup.beat_seconds(raw.start,tempo_map);end=cleanup.beat_seconds(raw.start+raw.duration,tempo_map);end_sound=cleanup.beat_seconds(ext.start+ext.duration,tempo_map)
        position=_position(start,beats,anchor_index,factor)
        duration=max(.001,_position(end,beats,anchor_index,factor)-position)
        pedal=max(duration,_position(end_sound,beats,anchor_index,factor)-position)
        aligned.append(score.Note(raw.pitch,position,duration,raw.velocity,raw.track,raw.channel)); sounding.append(min(4,pedal))
    quantized=score.clean(aligned,grid=.25,strength=1)
    hands=assign_hands_contextual(quantized)
    attacks=defaultdict(list)
    for n in hands: attacks[n.track].append(n.start)
    for hand in attacks: attacks[hand]=sorted(set(attacks[hand]))
    features=[]
    for i,n in enumerate(hands):
        values=attacks[n.track];index=bisect_right(values,n.start+1e-8)
        gap=min(4,values[index]-n.start) if index<len(values) else 4
        features.append([n.pitch,n.track,n.start%4,aligned[i].duration,sounding[i],gap])
    return features, hands


def build_examples(reference, notes, tempo_map, events, beat_times, alignment):
    features,_=make_features(notes,tempo_map,events,beat_times,alignment.anchor_index,alignment.beats_per_detected)
    return [{'features':features[i], 'duration':float(reference[j].duration), 'beat':float(reference[j].onset)} for j,i in alignment.matches]


def distance(a,b):
    pitch,hand,phase,raw,pedal,gap=a; P,H,ph,R,Pe,G=b
    return abs(pitch-P)/12 + abs(hand-H)*3 + min(abs(phase-ph),4-abs(phase-ph)) + min(abs(raw-R),4)*.5 + min(abs(pedal-Pe),4) + min(abs(gap-G),4)


def predict(features, examples, neighbors=15, max_distance=2.0, max_spread=1.0):
    """Return a duration proposal and evidence, or abstain when uncertain."""
    if neighbors<1: raise ValueError('neighbors must be positive.')
    if len(examples)<neighbors: return {'duration':None,'reason':'not enough examples'}
    ranked=sorted(((distance(features,row['features']),row['duration']) for row in examples),key=lambda x:x[0])[:neighbors]
    values=sorted(x[1] for x in ranked); spread=values[(len(values)*3)//4]-values[len(values)//4]
    if ranked[-1][0]>max_distance or spread>max_spread:
        return {'duration':None,'reason':'examples are too distant or inconsistent','distance':round(ranked[-1][0],3),'spread':round(spread,3)}
    return {'duration':statistics.median(values),'distance':round(ranked[-1][0],3),'spread':round(spread,3),'support':len(values)}


def evaluate(examples, training=None, folds=5):
    """Score held-out durations, including baseline and abstention coverage."""
    if not examples: raise ValueError('No matched examples to evaluate.')
    if training is None and (folds<2 or len(examples)<folds*15): raise ValueError('Not enough examples for blocked cross-validation.')
    maxbeat=max(row['beat'] for row in examples) or 1
    errors=[];raw=[];pedal=[];covered=0;within=0
    for row in examples:
        if training is None:
            fold=min(folds-1,int(row['beat']/maxbeat*folds))
            source=[other for other in examples if min(folds-1,int(other['beat']/maxbeat*folds))!=fold]
        else: source=training
        prediction=predict(row['features'],source)
        if prediction['duration'] is None: continue
        target=row['duration'];candidate=prediction['duration'];covered+=1
        errors.append(abs(candidate-target));raw.append(abs(row['features'][3]-target));pedal.append(abs(row['features'][4]-target));within+=abs(candidate-target)<=.25
    return {'matched_examples':len(examples),'suggestions':covered,'coverage':round(covered/len(examples),4),
            'suggestion_mae_beats':round(statistics.mean(errors),4) if errors else None,
            'raw_mae_beats_on_same_examples':round(statistics.mean(raw),4) if raw else None,
            'pedal_mae_beats_on_same_examples':round(statistics.mean(pedal),4) if pedal else None,
            'within_quarter_beat':round(within/covered,4) if covered else None,
            'evaluation':'blocked sections of one song' if training is None else 'held-out song'}


def propose_short_left_duration(features, examples):
    """Propose only for unusually short left-hand key-down estimates.

    This is deliberately narrow: unmodified notes are not evidence of
    correctness, and proposals must be reviewed before use.
    """
    if int(features[1]) != 1: return {'duration':None,'reason':'not assigned to left hand'}
    if features[3] >= .35: return {'duration':None,'reason':'key duration is not unusually short'}
    suggestion=predict(features,examples)
    if suggestion['duration'] is not None:
        if suggestion['duration'] < features[3]+.25:
            return {'duration':None,'reason':'proposed change is too small'}
        if suggestion['duration'] <= features[4]+.125:
            return {'duration':None,'reason':'proposal does not extend the pedal-based estimate'}
        if suggestion['spread'] > .5:
            return {'duration':None,'reason':'reference durations disagree'}
    return suggestion


def evaluate_short_left(examples, training=None, folds=5):
    """Evaluate proposals against the pedal estimate on the same matched notes."""
    if not examples: raise ValueError('No matched examples to evaluate.')
    if training is None and (folds<2 or len(examples)<folds*15): raise ValueError('Not enough examples for blocked cross-validation.')
    maxbeat=max(row['beat'] for row in examples) or 1
    errors=[];raw=[];pedal=[]
    for row in examples:
        if training is None:
            fold=min(folds-1,int(row['beat']/maxbeat*folds))
            source=[other for other in examples if min(folds-1,int(other['beat']/maxbeat*folds))!=fold]
        else: source=training
        prediction=propose_short_left_duration(row['features'],source)
        if prediction['duration'] is None: continue
        target=row['duration']
        errors.append(abs(prediction['duration']-target))
        raw.append(abs(row['features'][3]-target));pedal.append(abs(row['features'][4]-target))
    count=len(errors)
    return {'matched_examples':len(examples),'suggestions':count,
            'coverage':round(count/len(examples),4),
            'suggestion_mae_beats':round(statistics.mean(errors),4) if count else None,
            'raw_mae_beats_on_same_examples':round(statistics.mean(raw),4) if count else None,
            'pedal_mae_beats_on_same_examples':round(statistics.mean(pedal),4) if count else None,
            'evaluation':'blocked sections of one song' if training is None else 'held-out song',
            'sufficient_independent_evidence':bool(training is not None and count>=30)}
