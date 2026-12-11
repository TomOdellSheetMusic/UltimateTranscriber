"""Download a pinned DuET model bundle and verify each file before use."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from urllib.request import Request, urlopen


def sha256(path):
    with path.open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()


def download_bundle(destination,revision,files):
    destination=Path(destination); destination.mkdir(parents=True,exist_ok=True)
    if not revision.isalnum() or not all(name in ('config.json','model.safetensors') for name in files):
        raise ValueError('Invalid model bundle specification.')
    for name,digest in files.items():
        target=destination/name
        if target.is_file() and sha256(target)==digest:
            print(f'Already verified: {name}',flush=True); continue
        url=f'https://huggingface.co/Wayne42/DuET/resolve/{revision}/{name}'
        request=Request(url,headers={'User-Agent':'UltimateTranscriber/duet-model-download'})
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(prefix='.duet-',suffix='.partial',dir=destination,delete=False) as out:
                temporary=Path(out.name)
                with urlopen(request,timeout=60) as response:
                    total=int(response.headers.get('Content-Length') or 0); received=0; check=hashlib.sha256(); last_percent=-1
                    while True:
                        block=response.read(1024*1024)
                        if not block: break
                        out.write(block);check.update(block);received+=len(block)
                        if total and int(received*100/total)!=last_percent:
                            last_percent=int(received*100/total)
                            print(f'UT_PROGRESS|{received}|{total}|Downloading DuET {name}',flush=True)
                out.flush()
                if check.hexdigest()!=digest: raise ValueError(f'Checksum failed for {name}.')
            os.replace(temporary,target)
        finally:
            if temporary is not None: temporary.unlink(missing_ok=True)
        print(f'Verified: {name}',flush=True)


if __name__=='__main__':
    download_bundle(sys.argv[1],sys.argv[2],json.loads(sys.argv[3]))
