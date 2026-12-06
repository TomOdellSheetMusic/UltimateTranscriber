import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import fitz
from PIL import Image, ImageDraw
from ultimate import sheet_library


class SheetLibraryTests(unittest.TestCase):
    def test_copies_verified_and_duplicate_pages_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / 'source'; source.mkdir()
            im = Image.new('RGB', (100, 100), 'white')
            ImageDraw.Draw(im).line((0, 40, 90, 40), fill='black')
            im.save(source / 'one.png'); (source / 'two.png').write_bytes((source / 'one.png').read_bytes())
            doc = fitz.open(); page = doc.new_page(); page.insert_text((20, 20), 'Allegro'); doc.save(source / 'score.pdf'); doc.close()
            result = sheet_library.organize(source, root / 'library')
            self.assertEqual(len(result['files']), 3)
            self.assertEqual((root / 'library/Scores/one.png').read_bytes(), (source / 'one.png').read_bytes())
            self.assertEqual(result['files'][2]['exact_duplicate_of'], 'one.png')
            self.assertIn('review', result['files'][0]['pages'][0])
            self.assertEqual(result['files'][0]['added_border_pixels'], 4)
            with Image.open(root / 'library/Print-ready/one.png') as padded:
                self.assertEqual(padded.crop((4, 4, 104, 104)).tobytes(), im.tobytes())
            self.assertEqual(json.loads((root / 'library/report.json').read_text(encoding='utf-8'))['version'], 1)

    def test_rejects_nested_and_existing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source'; source.mkdir(); (source/'x.xml').write_text('<score/>')
            with self.assertRaises(ValueError): sheet_library.organize(source, source/'out')
            with self.assertRaises(ValueError): sheet_library.organize(source, root)

    def test_cancel_does_not_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source'; source.mkdir(); (source/'x.xml').write_text('<score/>')
            with self.assertRaises(InterruptedError): sheet_library.organize(source, root/'out', lambda: True)
            self.assertFalse((root/'out').exists())

    def test_corrupt_file_is_preserved_and_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'source'; source.mkdir(); (source/'bad.pdf').write_bytes(b'bad')
            result=sheet_library.organize(source, root/'out')
            self.assertIn('inspection_error', result['files'][0])
            self.assertEqual((root/'out/Scores/bad.pdf').read_bytes(), b'bad')


class ScoreLayoutTests(unittest.TestCase):
    def test_candidate_removes_only_simple_system_breaks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / 'source'; source.mkdir()
            xml = b'<museScore><Score><Measure><Note><pitch>60</pitch><Accidental>sharp</Accidental></Note><LayoutBreak><subtype>line</subtype></LayoutBreak><LayoutBreak><subtype>page</subtype></LayoutBreak></Measure></Score></museScore>'
            with zipfile.ZipFile(source / 'score.mscz', 'w') as archive:
                archive.writestr('score.mscx', xml); archive.writestr('picture.png', b'unchanged')
            result = sheet_library.organize(source, root / 'out', reflow=True)
            self.assertEqual(result['files'][0]['removed_system_breaks'], 1)
            with zipfile.ZipFile(root / 'out/Review layouts/score.mscz') as archive:
                self.assertEqual(archive.read('score.mscx'), xml.replace(b'<LayoutBreak><subtype>line</subtype></LayoutBreak>', b''))
                self.assertEqual(archive.read('picture.png'), b'unchanged')
            self.assertEqual((root / 'out/Scores/score.mscz').read_bytes(), (source / 'score.mscz').read_bytes())

    def test_break_in_comment_is_not_a_valid_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'in'; source.mkdir()
            (source/'score.mscx').write_bytes(b'<museScore><!-- <LayoutBreak><subtype>line</subtype></LayoutBreak> --><Score/></museScore>')
            result=sheet_library.organize(source, root/'out', reflow=True)
            self.assertIn('inspection_error', result['files'][0])
            self.assertFalse((root/'out/Review layouts/score.mscx').exists())

    def test_short_notes_are_reported_without_rewriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'in'; source.mkdir()
            raw=b'<score-partwise><part id="P1"><measure number="12"><note><pitch><step>C</step><octave>4</octave></pitch><type>64th</type></note></measure></part></score-partwise>'
            (source/'score.musicxml').write_bytes(raw)
            result=sheet_library.organize(source,root/'out')
            self.assertEqual(result['files'][0]['score']['short_note_measures'][0]['measure'],'12')
            self.assertEqual((root/'out/Scores/score.musicxml').read_bytes(),raw)
