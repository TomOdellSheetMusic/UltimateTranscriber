import hashlib
import os
import http.server
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
import shutil

from ultimate import music_to_midi_setup as setup


class RangeHandler(http.server.BaseHTTPRequestHandler):
    payload = b'portable model download' * 1000

    def do_GET(self):
        start = int(self.headers.get('Range', 'bytes=0-')[6:-1])
        self.send_response(206 if start else 200)
        if start: self.send_header('Content-Range', f'bytes {start}-{len(self.payload)-1}/{len(self.payload)}')
        self.end_headers(); self.wfile.write(self.payload[start:])

    def log_message(self, *args): pass


class MusicSetupTests(unittest.TestCase):
    def test_resume_and_verify_download(self):
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), RangeHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / 'part'
                partial = target.with_name('part.partial')
                partial.write_bytes(RangeHandler.payload[:100])
                digest = hashlib.sha256(RangeHandler.payload).hexdigest()
                setup.download(f'http://127.0.0.1:{server.server_port}/part', target, len(RangeHandler.payload), digest)
                self.assertEqual(target.read_bytes(), RangeHandler.payload)
                self.assertFalse(partial.exists())
                target.write_bytes(b'wrong')
                with self.assertRaisesRegex(RuntimeError, 'failed verification'):
                    setup.download('unused', target, len(RangeHandler.payload), digest)
        finally:
            server.shutdown(); server.server_close(); thread.join()

    def test_unmanaged_directory_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            existing = Path(directory) / 'existing'; existing.write_text('keep')
            with self.assertRaisesRegex(RuntimeError, 'unmanaged'):
                setup.setup(directory)
            self.assertEqual(existing.read_text(), 'keep')

    def test_official_part_manifest(self):
        self.assertEqual(len(setup.PARTS), 15)
        self.assertEqual(sum(size for _, size, _ in setup.PARTS), 14 * 1992294400 + 792182300)
        self.assertTrue(all(len(digest) == 64 for _, _, digest in setup.PARTS))

    @unittest.skipUnless(os.environ.get('UT_7ZIP_FIXTURE'), 'optional local 7-Zip integration fixture')
    def test_real_split_archive_extraction(self):
        fixture = Path(os.environ['UT_7ZIP_FIXTURE']).resolve()
        parts = []
        for path in sorted(fixture.glob('relative-fixture.wim.*')):
            data = path.read_bytes(); parts.append((path.name, len(data), hashlib.sha256(data).hexdigest()))
        self.assertTrue(parts)
        def copy_fixture(url, target, size, digest, *args):
            source = fixture / ('7z-installer.exe' if target.name == '7z2606-x64.exe' else target.name)
            shutil.copyfile(source, target)
            self.assertTrue(setup.valid(target, size, digest))
        with tempfile.TemporaryDirectory() as directory, patch.object(setup, 'PARTS', parts), patch.object(setup, 'download', copy_fixture):
            cli = setup.setup(Path(directory) / 'managed')
            self.assertTrue(cli.is_file())
            self.assertEqual(setup.setup(Path(directory) / 'managed'), cli)


if __name__ == '__main__': unittest.main()
