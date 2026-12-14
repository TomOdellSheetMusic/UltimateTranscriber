import hashlib
import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from ultimate import updates


class Response(io.BytesIO):
    def geturl(self): return 'https://github.com/download'


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.commit = 'a' * 40
        self.payload = b'installer bytes'
        self.digest = hashlib.sha256(self.payload).hexdigest()
        name = updates.NAMES['installed']
        self.release = {'draft': False, 'prerelease': True, 'tag_name': 'nightly',
                        'body': f'Rolling build at commit `{self.commit}`',
                        'assets': [{'name': name, 'state': 'uploaded', 'size': len(self.payload),
                                    'digest': 'sha256:' + self.digest,
                                    'browser_download_url': f'https://github.com/{updates.REPO}/releases/download/nightly/{name}'}]}
        self.ref = {'object': {'sha': self.commit}}

    def test_up_to_date_and_pending_release(self):
        with patch.object(updates, 'get_json', side_effect=[self.release, self.ref]):
            self.assertIsNone(updates.find_nightly(True, self.commit))
        self.release['body'] = 'new build not yet published'
        with patch.object(updates, 'get_json', side_effect=[self.release, self.ref]):
            with self.assertRaisesRegex(RuntimeError, 'being updated'): updates.find_nightly(True, '')

    def test_checks_and_downloads_verified_installer(self):
        with patch.object(updates, 'get_json', side_effect=[self.release, self.ref]):
            asset = updates.find_nightly(True, 'b' * 40)
        with tempfile.TemporaryDirectory() as folder, patch.object(updates.urllib.request, 'urlopen', return_value=Response(self.payload)):
            path = updates.download_update(asset, folder, lambda *args: None, threading.Event())
            self.assertEqual(path.read_bytes(), self.payload)

    def test_portable_selects_zip_even_when_installer_is_available(self):
        name = updates.NAMES['portable']
        self.release['assets'].append({'name': name, 'state': 'uploaded', 'size': len(self.payload),
                                       'digest': 'sha256:' + self.digest,
                                       'browser_download_url': f'https://github.com/{updates.REPO}/releases/download/nightly/{name}'})
        with patch.object(updates, 'get_json', side_effect=[self.release, self.ref]):
            asset = updates.find_nightly(False, 'b' * 40)
        self.assertEqual(asset['name'], name)

    def test_rejects_bad_checksum_and_bad_url(self):
        self.release['assets'][0]['browser_download_url'] = 'https://example.com/installer.exe'
        with patch.object(updates, 'get_json', side_effect=[self.release, self.ref]):
            with self.assertRaisesRegex(RuntimeError, 'metadata'): updates.find_nightly(True, '')
        asset = {'commit': self.commit, 'name': 'update.exe', 'size': len(self.payload),
                 'digest': '0' * 64, 'url': 'https://example.com/update.exe'}
        with tempfile.TemporaryDirectory() as folder, patch.object(updates.urllib.request, 'urlopen', return_value=Response(self.payload)):
            with self.assertRaisesRegex(RuntimeError, 'SHA-256'): updates.download_update(asset, folder, lambda *args: None, threading.Event())
            self.assertFalse((Path(folder) / (self.commit + '-update.exe')).exists())

    def test_build_metadata_handles_windows_bom(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'build-info.json').write_text(json.dumps({'commit': self.commit}), encoding='utf-8-sig')
            self.assertEqual(updates.current_commit(folder), self.commit)

    @unittest.skipUnless(__import__('os').name == 'nt', 'Windows update interface')
    def test_portable_update_opens_folder_without_starting_installer(self):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from ultimate import backends
        from ultimate.app import App
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)), patch.object(backends, 'APP_DIR', Path(folder)):
            path = Path(folder) / 'update.zip'; path.write_bytes(self.payload)
            window = App()
            window.update_downloaded(str(path), self.digest)
            with patch('ultimate.app.QDesktopServices.openUrl', return_value=True) as open_url, patch('ultimate.app.QProcess.startDetached') as start:
                window.open_update()
                open_url.assert_called_once()
                self.assertEqual(Path(open_url.call_args.args[0].toLocalFile()), path.parent)
                start.assert_not_called()
            self.assertEqual(window.update_install_button.text(), 'Open download folder')
            window.close()

    @unittest.skipUnless(__import__('os').name == 'nt', 'Windows update interface')
    def test_ui_downloads_in_background_and_enables_update(self):
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from ultimate import backends
        from ultimate.app import App
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder, patch.object(backends, 'ROOT', Path(folder)):
            path = Path(folder) / 'update.zip'; path.write_bytes(self.payload)
            asset = {'digest': self.digest}
            window = App()
            with patch.object(updates, 'find_nightly', return_value=asset), patch.object(updates, 'download_update', return_value=path):
                window.check_updates()
                deadline = time.monotonic() + 5
                while not window.update_install_button.isEnabled() and time.monotonic() < deadline:
                    app.processEvents(); time.sleep(.01)
                self.assertEqual(window.update_path, str(path))
                self.assertTrue(window.update_install_button.isEnabled())
                self.assertFalse(window.update_channel.model().item(1).isEnabled())
            window.close()


if __name__ == '__main__': unittest.main()
