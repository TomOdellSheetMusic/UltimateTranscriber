import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import pymupdf
from ultimate import score
from ultimate.browser_engrave_worker import browser

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / '.runtimes' / 'score-pdf' / 'Scripts' / 'python.exe'


@unittest.skipUnless(PYTHON.is_file() and browser(), 'Verovio runtime and Chromium browser required')
class EngravingIntegrationTests(unittest.TestCase):
    def test_pitched_score_produces_visible_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); xml = tmp/'source.musicxml'; pdf = tmp/'score.pdf'
            score.save_musicxml([score.Note(60,0,1,80),score.Note(64,1,1,80)],xml,title='Test')
            result = subprocess.run([str(PYTHON), str(ROOT/'ultimate/browser_engrave_worker.py'), str(xml), str(pdf)], capture_output=True, timeout=60)
            self.assertEqual(result.returncode,0,result.stdout.decode(errors='replace')+result.stderr.decode(errors='replace'))
            with pymupdf.open(pdf) as doc:
                self.assertEqual(len(doc),1)
                self.assertGreater(len(doc[0].get_drawings()),10)
                self.assertIn('Test',doc[0].get_text())

    def test_empty_score_does_not_replace_existing_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); xml = tmp/'source.musicxml'; pdf = tmp/'score.pdf'
            xml.write_text('<score-partwise version="4.0"><part-list/></score-partwise>',encoding='utf-8')
            pdf.write_bytes(b'original')
            result = subprocess.run([str(PYTHON), str(ROOT/'ultimate/browser_engrave_worker.py'), str(xml), str(pdf)], capture_output=True, timeout=60)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(pdf.read_bytes(),b'original')
