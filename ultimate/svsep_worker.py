"""Run the official Piano SVSep model on score-note chunks."""
import hashlib
import json
import os
from pathlib import Path
import sys
import urllib.request

URL='https://raw.githubusercontent.com/CPJKU/piano_svsep/1462e7c28d7adaae033150883a7cb00238ee364a/pretrained_models/model.ckpt'
DIGEST='1f71ab8b6c7cd271e18adfba5ccbcd634a8530a44e46aabede27e15ce84dbe32'


def sha256(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()


def prepare_checkpoint(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.is_file() and sha256(path)==DIGEST: return
    partial=path.with_suffix('.download'); print('Downloading Piano SVSep checkpoint...',flush=True)
    with urllib.request.urlopen(URL,timeout=120) as source, partial.open('wb') as target:
        for chunk in iter(lambda:source.read(1024*1024),b''): target.write(chunk)
    if sha256(partial)!=DIGEST: raise RuntimeError('Piano SVSep checkpoint failed SHA-256 verification.')
    os.replace(partial,path)


def main():
    import numpy as np
    import torch
    import torch_geometric as pyg
    from piano_svsep.models.pl_models import PLPianoSVSep
    from piano_svsep.utils import (hetero_graph_from_note_array, get_vocsep_features, score_graph_to_pyg,
                                    HeteroScoreGraph, get_measurewise_pot_edges, get_pot_chord_edges)
    request_path, checkpoint_path = map(Path,sys.argv[1:3])
    request=json.loads(request_path.read_text(encoding='utf-8')); notes=request['notes']; beats=request['beats']
    if beats not in (3,4): raise ValueError('Piano SVSep currently supports 3/4 or 4/4 scores.')
    prepare_checkpoint(checkpoint_path)
    print('UT_PROGRESS|0|0|Loading neural piano hand model on CPU',flush=True)
    model=PLPianoSVSep.load_from_checkpoint(str(checkpoint_path),map_location='cpu',strict=False,weights_only=False)
    model.module.eval(); predictions=[]; start=0
    while start < len(notes):
        end=min(start+1000,len(notes))
        while end < len(notes) and notes[end][0]==notes[end-1][0]: end+=1
        segment=notes[start:end]; array=np.empty(len(segment),dtype=[('onset_div','i4'),('duration_div','i4'),('onset_beat','f4'),('duration_beat','f4'),('ts_beats','i4'),('pitch','i4'),('staff','i4'),('voice','i4')])
        for i,(onset,duration,pitch) in enumerate(segment):
            onset_div=round(onset*4); duration_div=max(1,round(duration*4))
            array[i]=(onset_div,duration_div,onset_div/4,duration_div/4,beats,pitch,1,1)
        _, edges=hetero_graph_from_note_array(array,pot_edge_dist=0)
        graph=HeteroScoreGraph(get_vocsep_features(array),edges,name='score',labels=None,note_array=array)
        graph.pot_edges=torch.tensor(get_measurewise_pot_edges(array,array['onset_div']//(beats*4)))
        graph.pot_chord_edges=torch.tensor(get_pot_chord_edges(array,graph.get_edges_of_type('onset').numpy()))
        batch=pyg.data.Batch.from_data_list([score_graph_to_pyg(graph)])
        with torch.no_grad(): _,staff=model.predict_step(batch)
        predictions.extend(int(value) for value in staff.tolist()); start=end
        print(f'UT_PROGRESS|{end}|{len(notes)}|Assigning piano hands',flush=True)
    if len(predictions)!=len(notes) or any(x not in (0,1) for x in predictions): raise RuntimeError('Piano SVSep returned invalid hand assignments.')
    print('UT_RESULT|'+json.dumps({'hands':predictions}),flush=True)


if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('ERROR: '+str(exc),flush=True)
        raise
