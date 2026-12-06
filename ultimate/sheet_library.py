"""Conservative, reversible sheet-music library preparation.

No recognition or musical rewriting is performed. Page diagnostics are estimates.
"""
from pathlib import Path
import hashlib
import json
import shutil
import tempfile
import zipfile
import re
import xml.etree.ElementTree as ET
import mido

import pymupdf
from PIL import Image, ImageChops, ImageOps

SUPPORTED = {'.pdf', '.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp', '.musicxml', '.mxl', '.xml', '.mscz', '.mscx', '.mid', '.midi'}


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def page_info(image):
    """Estimate visible ink and margins, without modifying the image."""
    image = ImageOps.exif_transpose(image).convert('RGB')
    image.thumbnail((1200, 1200))
    gray = ImageOps.grayscale(image)
    # Fixed conservative threshold: faint marks may be missed; never used for cropping.
    mask = gray.point(lambda v: 255 if v < 230 else 0)
    bbox = mask.getbbox()
    w, h = image.size
    result = {'size': [w, h], 'visible_ink_bounds_estimate': list(bbox) if bbox else None}
    if bbox:
        result['margins_estimate_percent'] = [round(100*x/y, 1) for x, y in zip((bbox[0], bbox[1], w-bbox[2], h-bbox[3]), (w,h,w,h))]
        if min(result['margins_estimate_percent']) < 2:
            result['review'] = 'Marks near an edge; check for clipping and printing margins.'
    else:
        result['review'] = 'No dark marks detected; inspect for faint notation or a blank page.'
    # Equality of rendered samples is a review hint, never a deletion decision.
    result['render_sample_sha256'] = hashlib.sha256(image.tobytes() + str(image.size).encode()).hexdigest()
    return result


def score_xml(path):
    """Read a bounded score payload without extracting archive paths."""
    if path.suffix.lower() in ('.mscz', '.mxl'):
        with zipfile.ZipFile(path) as archive:
            candidates = [i for i in archive.infolist() if not i.is_dir() and
                          (i.filename.lower().endswith('.mscx') if path.suffix.lower() == '.mscz'
                           else i.filename.lower().endswith(('.xml', '.musicxml')) and not i.filename.lower().startswith('meta-inf/'))]
            if len(candidates) != 1:
                raise ValueError('Archive does not have exactly one recognizable score; review manually.')
            info = candidates[0]
            if info.file_size > 50_000_000: raise ValueError('Score XML exceeds inspection limit.')
            data = archive.read(info)
    else:
        if path.stat().st_size > 50_000_000: raise ValueError('Score XML exceeds inspection limit.')
        data = path.read_bytes()
    if b'<!ENTITY' in data.upper(): raise ValueError('XML entities are not supported for inspection.')
    return data


def symbolic_info(path):
    if path.suffix.lower() in ('.mid', '.midi'):
        midi = mido.MidiFile(path)
        return {'format': 'MIDI', 'tracks': len(midi.tracks),
                'note_on_events': sum(1 for track in midi.tracks for msg in track if msg.type == 'note_on' and msg.velocity > 0),
                'review': 'MIDI is performance data, not a fully specified engraved score.'}
    data = score_xml(path)
    root = ET.fromstring(data)
    tag = root.tag.split('}')[-1]
    if tag not in ('museScore', 'score-partwise', 'score-timewise'):
        raise ValueError('Not a recognized MuseScore or MusicXML score.')
    counts = {}
    for element in root.iter():
        name = element.tag.split('}')[-1] if isinstance(element.tag, str) else ''
        if name in ('Note', 'Chord', 'Rest', 'note', 'rest', 'pitch', 'accidental', 'articulations', 'dynamics', 'lyric', 'measure', 'Measure'):
            counts[name] = counts.get(name, 0) + 1
    # Canonical XML preserves element order, values, attributes and whitespace within text.
    # It identifies exact structured payload matches, not musical equivalence.
    canonical = ET.canonicalize(data.decode('utf-8-sig'), strip_text=True)
    result = {'format': tag, 'element_counts': counts,
              'xml_canonical_sha256': hashlib.sha256(canonical.encode('utf-8')).hexdigest()}
    if tag == 'museScore':
        metadata = {e.get('name'): (e.text or '').strip() for e in root.findall('.//metaTag') if e.get('name') in ('workTitle', 'composer', 'lyricist')}
        result['metadata'] = {k: v for k, v in metadata.items() if v}
    if tag == 'score-partwise':
        metadata = {}
        title = root.findtext('./work/work-title') or root.findtext('./movement-title')
        if title: metadata['workTitle'] = title.strip()
        for creator in root.findall('./identification/creator'):
            if creator.get('type') in ('composer', 'lyricist') and creator.text:
                metadata[creator.get('type')] = creator.text.strip()
        result['metadata'] = metadata
        review = []
        short_types = {'64th', '128th', '256th', '512th', '1024th'}
        for part in root.findall('part'):
            for measure in part.findall('measure'):
                short = sum(1 for note in measure.findall('note') if note.find('rest') is None and note.findtext('type') in short_types)
                if short:
                    review.append({'part': part.get('id', ''), 'measure': measure.get('number', ''), 'short_notes': short})
        result['short_note_measures'] = review
        if review: result['review'] = 'Very short written notes occur; inspect these measures for transcription artifacts or legitimate ornamentation.'
    return result


def inspect_file(path):
    pages = []
    if path.suffix.lower() == '.pdf':
        with pymupdf.open(path) as doc:
            if doc.needs_pass: raise ValueError('Password-protected PDF; unlock a copy before analysis.')
            for i, page in enumerate(doc):
                scale = min(1, 1200 / max(page.rect.width, page.rect.height, 1))
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False, annots=True)
                im = Image.frombytes('RGB', [pix.width, pix.height], pix.samples)
                info = page_info(im); info['page'] = i + 1
                info['annotations'] = sum(1 for _ in (page.annots() or ()))
                pages.append(info)
    elif path.suffix.lower() in {'.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp'}:
        with Image.open(path) as im:
            for i in range(getattr(im, 'n_frames', 1)):
                im.seek(i); info = page_info(im.copy()); info['page'] = i + 1; pages.append(info)
    return pages


def padded_png(path, target):
    """Add a white border to an opaque PNG, retaining every original pixel."""
    with Image.open(path) as image:
        if image.format != 'PNG' or image.mode not in ('RGB', 'L') or image.getexif().get(274, 1) != 1:
            return None
        if image.info.get('transparency') is not None or getattr(image, 'n_frames', 1) != 1:
            return None
        info = page_info(image)
        if not info.get('margins_estimate_percent') or min(info['margins_estimate_percent']) >= 2:
            return None
        border = max(1, round(max(image.size) * .04))
        padded = ImageOps.expand(image, border=border, fill='white')
        target.parent.mkdir(parents=True, exist_ok=True)
        options = {k: image.info[k] for k in ('icc_profile', 'dpi') if k in image.info}
        padded.save(target, format='PNG', **options)
        with Image.open(target) as check:
            if check.mode != image.mode or ImageChops.difference(check.crop((border, border, border + image.width, border + image.height)), image).getbbox():
                raise IOError('Padded image verification failed')
        return border


def remove_forced_system_breaks(path, target):
    """Prepare a review candidate, removing only simple MuseScore line breaks.

    All other XML nodes/attributes, including comments, are compared, and all
    additional archive members are verified by content. Page breaks remain.
    """
    data = score_xml(path)
    pattern = rb'<LayoutBreak>\s*<subtype>line</subtype>\s*</LayoutBreak>'
    changed, count = re.subn(pattern, b'', data)
    if not count: return 0
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    before = ET.fromstring(data, parser=parser)
    removed = 0
    for parent in before.iter():
        for child in list(parent):
            if child.tag == 'LayoutBreak' and len(child) == 1 and child[0].tag == 'subtype' and child[0].text == 'line' and not child.attrib and not child[0].attrib:
                parent.remove(child); removed += 1
    if removed != count: raise ValueError('Ambiguous layout breaks; no candidate created.')
    expected = ET.canonicalize(ET.tostring(before, encoding='unicode'), strip_text=True, with_comments=True)
    actual = ET.canonicalize(changed.decode('utf-8-sig'), strip_text=True, with_comments=True)
    if expected != actual: raise ValueError('Layout verification failed; no candidate created.')
    target.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == '.mscx':
        target.write_bytes(changed)
    else:
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(target, 'w') as dst:
            dst.comment = src.comment
            score_names = [x.filename for x in src.infolist() if x.filename.lower().endswith('.mscx') and not x.is_dir()]
            if len(score_names) != 1: raise ValueError('Ambiguous MuseScore archive.')
            for info in src.infolist():
                content = src.read(info)
                dst.writestr(info, changed if info.filename == score_names[0] else content)
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(target) as dst:
            for info in src.infolist():
                expected_content = changed if info.filename == score_names[0] else src.read(info)
                if dst.read(info.filename) != expected_content: raise IOError('Candidate archive verification failed.')
    return count


def organize(source, destination, cancelled=lambda: False, reflow=False):
    """Create a new library with byte-identical copies and a diagnostic manifest.

    Destination must not exist. Build in a sibling temporary directory and publish
    by rename only after all copies and the manifest have been verified.
    """
    source = Path(source).resolve(strict=True); destination = Path(destination).resolve()
    if not source.is_dir(): raise ValueError('Source must be a directory.')
    if destination.exists(): raise ValueError('Destination already exists; choose a new folder.')
    if destination == source or source in destination.parents:
        raise ValueError('Destination must be outside the source folder.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    paths = sorted((p for p in source.rglob('*') if p.is_file() and not p.is_symlink() and p.suffix.lower() in SUPPORTED), key=lambda p: str(p).casefold())
    if not paths: raise ValueError('No supported sheet music files found.')
    with tempfile.TemporaryDirectory(prefix='.sheet-library-', dir=destination.parent) as tmp:
        root = Path(tmp); copies = root / 'Scores'; copies.mkdir()
        report = {'version': 1, 'source': str(source), 'files': [], 'limitations': ['Visual diagnostics are estimates, not optical music recognition.', 'No original pages are deleted, cropped, deskewed or transcribed. Optional layout candidates require visual review.', 'Page turns and musical correctness require human review.']}
        hashes = {}; pages_seen = {}; scores_seen = {}
        for path in paths:
            if cancelled(): raise InterruptedError('Cancelled')
            relative = path.relative_to(source)
            # Preserve folders and names to avoid collisions and unsupported metadata guesses.
            target = copies / relative; target.parent.mkdir(parents=True, exist_ok=True)
            original_hash = digest(path); shutil.copy2(path, target)
            if digest(target) != original_hash or digest(path) != original_hash:
                raise IOError(f'Copy verification failed or source changed: {relative}')
            derivative = None
            entry = {'source': str(relative), 'copy': str(Path('Scores') / relative), 'sha256': original_hash, 'pages': []}
            if original_hash in hashes: entry['exact_duplicate_of'] = hashes[original_hash]
            else: hashes[original_hash] = str(relative)
            try:
                entry['pages'] = inspect_file(target)
                if reflow and path.suffix.lower() in {'.mscz', '.mscx'}:
                    derivative = root / 'Review layouts' / relative
                    removed = remove_forced_system_breaks(target, derivative)
                    if removed:
                        entry['layout_candidate'] = str(Path('Review layouts') / relative)
                        entry['removed_system_breaks'] = removed
                if path.suffix.lower() in {'.mscz', '.mscx', '.musicxml', '.mxl', '.xml', '.mid', '.midi'}:
                    entry['score'] = symbolic_info(target)
                    key = entry['score'].get('xml_canonical_sha256')
                    if key and key in scores_seen: entry['same_score_xml_as'] = scores_seen[key]
                    elif key: scores_seen[key] = str(relative)
                if path.suffix.lower() == '.png':
                    derivative = root / 'Print-ready' / relative
                    border = padded_png(target, derivative)
                    if border is not None:
                        entry['padded_copy'] = str(Path('Print-ready') / relative)
                        entry['added_border_pixels'] = border
                for page in entry['pages']:
                    key = page['render_sample_sha256']
                    if key in pages_seen: page['possible_visual_duplicate_of'] = pages_seen[key]
                    else: pages_seen[key] = f'{relative} page {page["page"]}'
            except Exception as exc:
                if derivative is not None and derivative.is_file() and not entry.get('layout_candidate') and not entry.get('padded_copy'):
                    derivative.unlink()
                entry['inspection_error'] = str(exc)
            report['files'].append(entry)
        (root / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        lines = ['# Sheet music library report', '', 'All scores are verified byte-identical copies. Originals were left in place.', '', 'Visual findings are estimates; compare pages before making changes. Scanned notation is not recognized.', '']
        for entry in report['files']:
            lines.append(f"## {entry['source']}")
            if entry.get('exact_duplicate_of'): lines.append(f"- Exact file duplicate of: {entry['exact_duplicate_of']}")
            if entry.get('layout_candidate'): lines.append(f"- Review layout candidate: {entry['layout_candidate']}. Removed {entry['removed_system_breaks']} forced system breaks; all other score XML and archive content verified. Compare the engraving and page turns before use.")
            if entry.get('same_score_xml_as'): lines.append(f"- Same whitespace-normalized score XML as: {entry['same_score_xml_as']} (other archive contents may differ).")
            if entry.get('score'):
                score = entry['score']
                lines.append(f"- Score analysis: {score['format']}; {score.get('element_counts', {}) or str(score.get('note_on_events', 0)) + ' note-on events'}.")
                if score.get('metadata'): lines.append('- Embedded metadata: ' + ', '.join(f'{k}: {v}' for k, v in score['metadata'].items()))
                if score.get('short_note_measures'):
                    details = ', '.join(f"{x['part']} measure {x['measure']} ({x['short_notes']})" for x in score['short_note_measures'][:30])
                    lines.append(f"- Review very short notes (not necessarily errors): {details}" + ('; see JSON for all.' if len(score['short_note_measures']) > 30 else '.'))
            if entry.get('padded_copy'): lines.append(f"- Added white border of {entry['added_border_pixels']} pixels: {entry['padded_copy']} (original pixels verified).")
            if entry.get('inspection_error'): lines.append(f"- Could not inspect: {entry['inspection_error']}")
            if not entry['pages'] and entry.get('score'): lines.append('- Visual inspection unavailable; review engraving and page turns in a score editor.')
            for p in entry['pages']:
                findings = [p.get('review'), ('Possible visual duplicate of ' + p['possible_visual_duplicate_of']) if p.get('possible_visual_duplicate_of') else None]
                lines.append(f"- Page {p['page']}: " + ('; '.join(x for x in findings if x) or 'no edge warning detected') + '.')
            lines.append('')
        (root / 'report.md').write_text('\n'.join(lines), encoding='utf-8')
        if cancelled(): raise InterruptedError('Cancelled')
        # rename refuses to replace an existing directory on Windows; avoid an unchecked overwrite elsewhere.
        if destination.exists(): raise FileExistsError(destination)
        root.rename(destination)
    return report
