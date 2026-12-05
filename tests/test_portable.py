import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ultimate import backends

class PortableTests(unittest.TestCase):
    def test_move_repairs_environment_without_clearing_packages(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            environment = root / '.runtimes' / 'engine'
            environment.mkdir(parents=True)
            old = root / 'old' / 'cpython-3.11-windows-x86_64-none'
            old.mkdir(parents=True)
            (old / 'python.exe').touch()
            (environment / 'pyvenv.cfg').write_text(f'home = {old}\n', encoding='utf-8')
            python = root / 'data' / 'python' / 'cpython-3.11.18-windows-x86_64-none'
            python.mkdir(parents=True)
            (python / 'python.exe').touch()
            with patch.object(backends, 'RUNTIMES', root / '.runtimes'), patch.object(backends.subprocess, 'run') as run:
                backends.repair_moved_environments(root / 'data' / 'python')
            command = run.call_args.args[0]
            self.assertIn('--allow-existing', command)
            self.assertNotIn('--clear', command)
            self.assertEqual(command[-1], str(environment))
            self.assertEqual(command[-2], str(python / 'python.exe'))

if __name__ == '__main__': unittest.main()
