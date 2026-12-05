"""Validation for a single YouTube video link."""
from urllib.parse import parse_qs, urlsplit
import re


def normalize_video_url(value):
    value = value.strip()
    if not value:
        raise ValueError('Paste a YouTube video link first.')
    if '://' not in value:
        value = 'https://' + value
    parsed = urlsplit(value)
    host = (parsed.hostname or '').lower()
    if parsed.scheme != 'https' or parsed.username or parsed.password:
        raise ValueError('Use an HTTPS YouTube video link.')
    if host == 'youtu.be':
        video = parsed.path.strip('/').split('/')[0]
    elif host == 'youtube.com' or host.endswith('.youtube.com'):
        segments = parsed.path.strip('/').split('/')
        if parsed.path.rstrip('/') == '/watch':
            video = parse_qs(parsed.query).get('v', [''])[0]
        elif len(segments) >= 2 and segments[0] in ('shorts','live','embed'):
            video = segments[1]
        else:
            video = ''
    else:
        video = ''
    if not video or not re.fullmatch(r'[A-Za-z0-9_-]+', video):
        raise ValueError('Use a link to one YouTube video, not a playlist or channel.')
    return value
