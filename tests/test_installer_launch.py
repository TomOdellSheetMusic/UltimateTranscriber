import unittest
from pathlib import Path


class InstallerLaunchTests(unittest.TestCase):
    def test_post_install_launch_is_checked_and_uses_shell_helper(self):
        root = Path(__file__).resolve().parent.parent
        script = (root / 'installer' / 'UltimateTranscriber.iss').read_text(encoding='utf-8')
        run_section = script.split('[Run]', 1)[1].split('[Code]', 1)[0]
        self.assertIn('launch-from-shell.ps1', run_section)
        self.assertIn('postinstall', run_section)
        self.assertIn('skipifsilent', run_section)
        self.assertNotIn('unchecked', run_section)
        helper = (root / 'installer' / 'launch-from-shell.ps1').read_text(encoding='utf-8')
        self.assertIn('FindWindowSW', helper)
        self.assertIn('desktop.Document.Application.ShellExecute', helper)


if __name__ == '__main__': unittest.main()
