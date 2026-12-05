"""Download one audio source with an independently installed yt-dlp runtime."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import deno
import imageio_ffmpeg
import yt_dlp
from yt_dlp.utils import sanitize_filename

url, destination, cache_dir = sys.argv[1:]
destination = Path(destination); destination.mkdir(parents=True, exist_ok=True)
cache_dir = Path(cache_dir); cache_dir.mkdir(parents=True, exist_ok=True)
last_report = 0.0

class Log:
    def debug(self, message):
        if not message.startswith('[debug] '): print(message, flush=True)
    def info(self, message): print(message, flush=True)
    def warning(self, message): print('WARNING: '+message, flush=True)
    def error(self, message): print('ERROR: '+message, flush=True)


def progress(event):
    global last_report
    if event.get('status') == 'downloading':
        now = time.monotonic()
        if now-last_report < 1: return
        last_report = now
        done = event.get('downloaded_bytes') or 0
        total = event.get('total_bytes') or event.get('total_bytes_estimate') or 0
        print(f'\nUT_PROGRESS|{done}|{total}|Downloading audio', flush=True)
    elif event.get('status') == 'finished':
        print('\nUT_PROGRESS|0|0|Download complete; preparing audio', flush=True)


def unique_output(directory, name):
    path = directory / (name+'.wav'); index=2
    while path.exists():
        path = directory / f'{name} ({index}).wav'; index += 1
    return path

with tempfile.TemporaryDirectory(prefix='youtube-', dir=cache_dir) as work:
    work = Path(work)
    options = {
        'format':'bestaudio/best', 'noplaylist':True, 'outtmpl':str(work/'source.%(ext)s'),
        'logger':Log(), 'progress_hooks':[progress], 'quiet':True,
        'js_runtimes':{'deno':{'path':deno.find_deno_bin()}},
        'ffmpeg_location':imageio_ffmpeg.get_ffmpeg_exe(),
        'cachedir':str(cache_dir/'yt-dlp'),
    }
    print('Opening link and downloading audio...', flush=True)
    with yt_dlp.YoutubeDL(options) as downloader:
        info=downloader.extract_info(url, download=True)
        if not info or info.get('_type') in ('playlist','multi_video'):
            raise RuntimeError('The link did not resolve to a single video.')
        requested=info.get('requested_downloads') or []
        downloaded = Path(requested[0]['filepath']) if requested and requested[0].get('filepath') else Path(downloader.prepare_filename(info))
    if not downloaded.is_file(): raise RuntimeError('The downloaded audio file could not be found.')
    print('\nUT_PROGRESS|0|0|Converting audio to WAV', flush=True)
    converted=work/'audio.wav'
    command=[imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-hide_banner','-loglevel','error','-y','-i',str(downloaded),'-vn','-c:a','pcm_s16le',str(converted)]
    subprocess.run(command,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    safe_title=sanitize_filename(str(info.get('title') or 'YouTube audio'), restricted=True).strip('._')[:100] or 'YouTube audio'
    safe_id=sanitize_filename(str(info.get('id') or 'video'),restricted=True).strip('._')[:30] or 'video'
    target=unique_output(destination, f'{safe_title} [{safe_id}]')
    # Exclusive creation avoids replacing an existing file if a name is taken.
    with target.open('xb') as output:
        try:
            with converted.open('rb') as source: shutil.copyfileobj(source,output)
        except BaseException:
            output.close(); target.unlink(missing_ok=True); raise
    print('Audio saved successfully.', flush=True)
    print('UT_RESULT|'+json.dumps({'audio':str(target.resolve())},ensure_ascii=False), flush=True)
