import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ultimate import backends, duet_download_worker


class Response(io.BytesIO):
    def __init__(self,data):
        super().__init__(data); self.headers={'Content-Length':str(len(data))}


class DuetSetupTests(unittest.TestCase):
    def test_setup_pins_upstream_code_and_cpu_torch(self):
        commands=backends.setup_commands('duet')
        flattened=[arg for cmd in commands for arg in cmd]
        self.assertIn('cpu',flattened)
        self.assertTrue(any('ba5a21466fba4c70c60e851cff65ae47c96de963' in x for x in flattened))

    def test_verified_download_and_existing_file_is_reused(self):
        payload=b'valid model'; digest=hashlib.sha256(payload).hexdigest()
        with tempfile.TemporaryDirectory() as folder, patch.object(duet_download_worker,'urlopen',return_value=Response(payload)) as request:
            duet_download_worker.download_bundle(folder,'abcdef',{'model.safetensors':digest})
            self.assertEqual((Path(folder)/'model.safetensors').read_bytes(),payload)
            duet_download_worker.download_bundle(folder,'abcdef',{'model.safetensors':digest})
            self.assertEqual(request.call_count,1)

    def test_corrupt_download_does_not_replace_existing_file(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(duet_download_worker,'urlopen',return_value=Response(b'incorrect')):
            target=Path(folder)/'model.safetensors'; target.write_bytes(b'old')
            with self.assertRaisesRegex(ValueError,'Checksum'):
                duet_download_worker.download_bundle(folder,'abcdef',{'model.safetensors':'0'*64})
            self.assertEqual(target.read_bytes(),b'old')
            self.assertEqual(list(Path(folder).glob('*.partial')),[])

    def test_model_readiness_verifies_both_hashes(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(backends,'duet_model_dir',return_value=Path(folder)), patch.object(backends,'DUET_FILES',{'config.json':hashlib.sha256(b'config').hexdigest(),'model.safetensors':hashlib.sha256(b'weights').hexdigest()}):
            (Path(folder)/'config.json').write_bytes(b'config'); (Path(folder)/'model.safetensors').write_bytes(b'weights')
            self.assertTrue(backends.duet_model_ready())
            (Path(folder)/'model.safetensors').write_bytes(b'broken')
            self.assertFalse(backends.duet_model_ready())
