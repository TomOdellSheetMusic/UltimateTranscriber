import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import publish_nightly


class NightlyReleaseTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        for name in publish_nightly.ASSETS:
            (Path(self.folder.name) / name).touch()

    def test_existing_release_is_updated_without_another_release(self):
        def fake_gh(*args, **kwargs):
            if '--jq' in args: return 'abc'
            return '{}'
        with patch.object(publish_nightly, 'gh', side_effect=fake_gh) as gh:
            publish_nightly.publish(self.folder.name, 'owner/repo', 'main', 'abc', '42')
        calls = [call.args for call in gh.call_args_list]
        self.assertTrue(any(args[:3] == ('api', '--method', 'PATCH') for args in calls))
        self.assertTrue(any(args[:3] == ('release', 'upload', 'nightly') and '--clobber' in args for args in calls))
        self.assertFalse(any(args[:2] == ('release', 'create') for args in calls))

    def test_first_build_creates_tag_and_single_release(self):
        def fake_gh(*args, **kwargs):
            if '--jq' in args: return 'abc'
            if kwargs.get('missing_ok'): return None
            return '{}'
        with patch.object(publish_nightly, 'gh', side_effect=fake_gh) as gh:
            publish_nightly.publish(self.folder.name, 'owner/repo', 'main', 'abc', '42')
        calls = [call.args for call in gh.call_args_list]
        self.assertTrue(any(args[:3] == ('api', '--method', 'POST') for args in calls))
        self.assertEqual(sum(args[:2] == ('release', 'create') for args in calls), 1)
        self.assertTrue(any(args[:3] == ('release', 'edit', 'nightly') and '--draft=false' in args for args in calls))

    def test_old_build_does_not_replace_newer_nightly(self):
        with patch.object(publish_nightly, 'gh', return_value='newer') as gh:
            publish_nightly.publish(self.folder.name, 'owner/repo', 'main', 'older', '42')
        self.assertEqual(gh.call_count, 1)

    def test_api_errors_are_not_treated_as_missing(self):
        with patch.object(publish_nightly.subprocess, 'run') as run:
            run.return_value.returncode = 1; run.return_value.stderr = 'Forbidden (HTTP 403)'
            with self.assertRaisesRegex(RuntimeError, '403'):
                publish_nightly.gh('api', 'anything', missing_ok=True)


if __name__ == '__main__': unittest.main()
