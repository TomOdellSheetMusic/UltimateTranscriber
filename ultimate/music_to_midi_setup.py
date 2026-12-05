"""Prepare the official Music-to-MIDI release in portable app storage."""
import hashlib
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = 'https://github.com/mason369/music-to-midi/releases/download/v1.11.0/'
TOOL_BASE = 'https://github.com/ip7z/7zip/releases/download/26.06/'
HASHES = [
    'f5eb0f04194a737d9bbec1b321f68fc3eb0fcabb9db26fa9f8d14847267eb2cb',
    '049deca8e06dfb1e513eb597a8485cdaba6166bbdd0a70e1ad9d3d0a1e2a237a',
    '62043aa2c732986bab2d88a5811a1ea5b197d4a4f50381b89f4f405703290a87',
    '9b66552cb25693d4c40076d4afe8e0684e6586084ef3d3274ec425d21de761c4',
    '476cb4c3e55881c5502d16e03de0a44f2c7d72dcd09ddff49c5cb315299353e4',
    '431f28299bf4adb5d33a280fabd34e379cd8f06afcbcc03b0b41a331fe2ac0c2',
    '27c083d101d7954dbd23b4b06d4134ebf99571ed68f304184e9625d1c721832f',
    '9fa960f615b91a28acd203d707f2916197fb266df197e2461b3fd4fd72cac8fa',
    '28069a81790606f5a596efce8bf122c7b22d4e3c3e8e1b8f2fede844c79555d9',
    '2b6db954d4f6ec1cbcc0b093750975c5e00f22810dca51bc4decc264c8e824dc',
    '38dfccbd68b8a65451903043185655a01f1fb989b349d7040902158b07e25080',
    '660d15afb4344afafd35c642b2135c5aa7550ca363843a6931566bfb66b52209',
    'ae731a9299e9d72aff5430891a986a4d1a76d21479905bfe0112ab2c89bb21e9',
    'ab12b0f2c91d48fa7f21b172ee3c72da6c663a4aa950d6390564dd02b2243399',
    '6851c0b3e85d282b0e3ced06617122cb208bfcf92d7eca01fe046718a3c88b9e',
]
PARTS = [(f'MusicToMidi-Windows-GPU-Portable.wim.{i:03}',
          792182300 if i == 15 else 1992294400, digest)
         for i, digest in enumerate(HASHES, 1)]
TOOLS = [('7zr.exe', 600064, 'e80db2dad715a6c5adabe292d31ed54e11f4e9b99ca349827b50573b175891bc'),
         ('7z2606-x64.exe', 1659704, '9b697f65ecc2d9b0152f5ee96d72dde522a7827690349d9307935dacf40f42ec')]


def valid(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest() == digest


def download(url, target, size, digest, offset=0, total=0):
    if valid(target, size, digest): return
    if target.exists(): raise RuntimeError(f'Existing file failed verification: {target}. Move it aside and retry.')
    partial = target.with_name(target.name + '.partial')
    start = partial.stat().st_size if partial.exists() else 0
    if start > size: raise RuntimeError(f'Partial download is too large: {partial}. Move it aside and retry.')
    if start < size:
        request = urllib.request.Request(url, headers={'Range': f'bytes={start}-'} if start else {})
        with urllib.request.urlopen(request, timeout=60) as response:
            if start and (response.status != 206 or not response.headers.get('Content-Range', '').startswith(f'bytes {start}-')):
                raise RuntimeError(f'Server cannot resume {target.name}; move {partial.name} aside and retry.')
            last_report = 0.0
            with partial.open('ab' if start else 'wb') as stream:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk: break
                    stream.write(chunk); start += len(chunk)
                    if start > size: raise RuntimeError(f'Download exceeded expected size: {target.name}')
                    now = time.monotonic()
                    if total and (now - last_report >= 1 or start == size):
                        print(f'UT_PROGRESS|{offset + start}|{total}|Downloading Music-to-MIDI', flush=True)
                        last_report = now
    if not valid(partial, size, digest): raise RuntimeError(f'Checksum failed for {partial}. Move it aside and retry.')
    if target.exists(): raise RuntimeError(f'Destination appeared during download: {target}')
    partial.rename(target)


def setup(root):
    root = Path(root); root.mkdir(parents=True, exist_ok=True)
    marker = root / '.ultimate-managed'
    if not marker.exists() and any(root.iterdir()): raise RuntimeError(f'Refusing to use existing unmanaged directory: {root}')
    marker.touch(exist_ok=True)
    archive = root / 'archives'; archive.mkdir(exist_ok=True)
    tools = root / 'tools'; tools.mkdir(exist_ok=True)
    extracted = root / 'extracted'; extracted.mkdir(exist_ok=True)
    cli = extracted / 'MusicToMidi-Windows-GPU-App' / 'MusicToMidiCLI.exe'
    complete = root / '.complete'
    if complete.exists() and cli.is_file() and (cli.parent / '_internal').is_dir(): return cli
    missing = sum(max(0, size - ((archive / (name + '.partial')).stat().st_size if (archive / (name + '.partial')).exists() else 0))
                  for name, size, _ in PARTS if not (archive / name).exists())
    if shutil.disk_usage(root).free < missing + 10 * 1024**3:
        raise RuntimeError('Not enough disk space: the download needs up to 26.71 GiB plus at least 10 GiB for extraction; more may be required.')
    for name, size, digest in TOOLS: download(TOOL_BASE + name, tools / name, size, digest)
    seven = tools / '7z.exe'
    if not seven.exists() or not (tools / '7z.dll').exists():
        print('Preparing portable 7-Zip...', flush=True)
        subprocess.run([str(tools / '7zr.exe'), 'x', str(tools / '7z2606-x64.exe'), '7z.exe', '7z.dll', 'License.txt', '-o' + str(tools), '-y'], check=True)
    total = sum(size for _, size, _ in PARTS); offset = 0
    for name, size, digest in PARTS:
        download(BASE + name, archive / name, size, digest, offset, total); offset += size
    print('UT_PROGRESS|0|0|Extracting Music-to-MIDI; this can take a while', flush=True)
    subprocess.run([str(seven), 'x', str(archive / PARTS[0][0]), 'MusicToMidi-Windows-GPU-App/*', '-o' + str(extracted), '-aoa', '-y'], check=True)
    if not cli.is_file() or not (cli.parent / '_internal').is_dir(): raise RuntimeError('The archive did not contain the expected Music-to-MIDI application.')
    complete.write_text('v1.11.0\n', encoding='utf-8')
    return cli


if __name__ == '__main__':
    try:
        print('UT_RESULT|' + json.dumps({'cli': str(setup(sys.argv[1]))}), flush=True)
    except Exception as exc:
        print('ERROR: ' + str(exc), flush=True)
        sys.exit(1)
