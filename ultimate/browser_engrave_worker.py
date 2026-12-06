"""Render MusicXML with Verovio and Chromium, retaining vector music glyphs."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


def browser():
    candidates = [shutil.which(x) for x in ('chrome', 'chromium', 'chromium-browser', 'msedge')]
    for key in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
        base = os.environ.get(key)
        if base:
            candidates += [str(Path(base) / p) for p in ('Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe')]
    return next((x for x in candidates if x and Path(x).is_file()), None)


def main():
    import verovio
    source, target = map(Path, sys.argv[1:3])
    chrome = browser()
    if not chrome: raise RuntimeError('Chrome, Chromium or Microsoft Edge is required for vector PDF engraving.')
    root = ET.parse(source).getroot()
    expected = sum(1 for n in root.iter() if n.tag.split('}')[-1] == 'note' and any(c.tag.split('}')[-1] in ('pitch','unpitched') for c in n))
    engine = verovio.toolkit()
    engine.setOptions({'scale': 40, 'pageMarginLeft': 120, 'pageMarginRight': 120,
                       'pageMarginTop': 120, 'pageMarginBottom': 120, 'footer': 'none'})
    if not engine.loadFile(str(source)): raise RuntimeError('Verovio could not open this score.')
    pages = engine.getPageCount()
    if not pages: raise RuntimeError('No pages were rendered.')
    svg_pages = []
    for i in range(1, pages + 1):
        print(f'UT_PROGRESS|{i-1}|{pages}|Engraving score', flush=True)
        svg_pages.append(engine.renderToSVG(i))
    rendered = sum(svg.count('class="note"') for svg in svg_pages)
    if not expected or rendered != expected:
        raise RuntimeError(f'Note count check failed: source {expected}, rendered {rendered}. Review the score in a notation editor.')
    with tempfile.TemporaryDirectory(prefix='ultimate-engrave-', dir=target.parent) as tmp:
        directory = Path(tmp).resolve(); html = directory / 'score.html'; pdf = directory / 'score.pdf'
        css = '@page { size: A4; margin: 0 } html,body { margin: 0; padding: 0 } .page { width: 210mm; height: 297mm; overflow: hidden; break-after: page } .page:last-child { break-after: auto } svg { display: block; width: 100%; height: 100% }'
        html.write_text('<!doctype html><meta charset="utf-8"><style>'+css+'</style>'+''.join('<div class="page">'+svg+'</div>' for svg in svg_pages), encoding='utf-8')
        cmd = [chrome, '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
               '--disable-extensions', '--no-pdf-header-footer', f'--user-data-dir={directory / "profile"}',
               f'--print-to-pdf={pdf}', html.resolve().as_uri()]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
        if not pdf.exists() or pdf.stat().st_size == 0: raise RuntimeError('The browser did not produce a PDF.')
        os.replace(pdf, target)
    print(f'UT_PROGRESS|{pages}|{pages}|Engraving score ({rendered} notes checked)', flush=True)


if __name__ == '__main__':
    try: main()
    except Exception as exc:
        print('ERROR: '+str(exc), flush=True)
        raise
