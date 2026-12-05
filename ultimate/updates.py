"""Check and download the project's rolling Windows nightly release."""
import hashlib
import json
import os
import re
import urllib.request
from pathlib import Path

REPO = 'TomOdellSheetMusic/UltimateTranscriber'
API = f'https://api.github.com/repos/{REPO}'
NAMES = {'installed': 'UltimateTranscriber-Setup-nightly.exe',
         'portable': 'UltimateTranscriber-Portable-nightly.zip'}


def get_json(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'UltimateTranscriber', 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def current_commit(resource_dir):
    try:
        info = json.loads((Path(resource_dir) / 'build-info.json').read_text(encoding='utf-8-sig'))
        value = info.get('commit', '')
        return value if re.fullmatch(r'[0-9a-f]{40}', value) else ''
    except (OSError, ValueError, TypeError):
        return ''


def find_nightly(installed, current):
    release = get_json(API + '/releases/tags/nightly')
    ref = get_json(API + '/git/ref/tags/nightly')
    commit = ref.get('object', {}).get('sha', '')
    if not re.fullmatch(r'[0-9a-f]{40}', commit): raise RuntimeError('The nightly tag did not identify a valid commit.')
    if release.get('draft') or not release.get('prerelease') or release.get('tag_name') != 'nightly':
        raise RuntimeError('The nightly release is not ready yet. Try again shortly.')
    if f'commit `{commit}`' not in (release.get('body') or ''):
        raise RuntimeError('The nightly release is being updated. Try again shortly.')
    if commit == current: return None
    name = NAMES['installed' if installed else 'portable']
    asset = next((a for a in release.get('assets', []) if a.get('name') == name and a.get('state') == 'uploaded'), None)
    if not asset: raise RuntimeError(f'The nightly release does not yet include {name}.')
    digest = asset.get('digest') or ''
    size = asset.get('size')
    expected_url = f'https://github.com/{REPO}/releases/download/nightly/{name}'
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', digest) or not isinstance(size, int) or size <= 0 or asset.get('browser_download_url') != expected_url:
        raise RuntimeError('The update does not have valid GitHub download and checksum metadata.')
    return {'commit': commit, 'name': name, 'url': expected_url, 'digest': digest[7:], 'size': size}


def download_update(asset, destination, progress, cancelled):
    destination = Path(destination); destination.mkdir(parents=True, exist_ok=True)
    target = destination / (asset['commit'] + '-' + asset['name'])
    if target.is_file() and target.stat().st_size == asset['size'] and file_hash(target) == asset['digest']:
        return target
    partial = target.with_name(target.name + '.partial')
    request = urllib.request.Request(asset['url'], headers={'User-Agent': 'UltimateTranscriber'})
    digest = hashlib.sha256(); received = 0
    with urllib.request.urlopen(request, timeout=60) as response, partial.open('wb') as output:
        if not response.geturl().startswith('https://'): raise RuntimeError('The update download did not use HTTPS.')
        while True:
            if cancelled.is_set(): raise InterruptedError('Update download cancelled.')
            chunk = response.read(1024 * 1024)
            if not chunk: break
            received += len(chunk)
            if received > asset['size']: raise RuntimeError('The update download exceeded its expected size.')
            digest.update(chunk); output.write(chunk); progress(received, asset['size'])
    if received != asset['size'] or digest.hexdigest() != asset['digest']:
        raise RuntimeError('The downloaded update failed its SHA-256 verification. Please try again.')
    os.replace(partial, target)
    return target


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''): digest.update(chunk)
    return digest.hexdigest()
