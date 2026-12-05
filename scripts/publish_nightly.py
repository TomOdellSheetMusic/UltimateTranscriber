"""Update the one rolling nightly release after a successful Windows build."""
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote

TAG = 'nightly'
ASSETS = ('UltimateTranscriber-Setup-nightly.exe',
          'UltimateTranscriber-Portable-nightly.zip', 'SHA256SUMS.txt')


def gh(*arguments, missing_ok=False):
    result = subprocess.run(['gh', *arguments], capture_output=True, text=True)
    if result.returncode:
        error = result.stderr.strip()
        if missing_ok and ('HTTP 404' in error or 'release not found' in error.lower()):
            return None
        raise RuntimeError(error or f'gh {arguments[0]} failed with exit code {result.returncode}')
    return result.stdout.strip()


def publish(directory, repo, branch, sha, run_number):
    assets = [Path(directory) / name for name in ASSETS]
    missing = [str(path) for path in assets if not path.is_file()]
    if missing: raise RuntimeError('Missing release assets: ' + ', '.join(missing))
    base = f'repos/{repo}'
    latest = gh('api', f'{base}/commits/{quote(branch, safe="")}', '--jq', '.sha')
    if latest != sha:
        print('Skipping an older build; the default branch has advanced.')
        return
    ref = f'{base}/git/ref/tags/{TAG}'
    if gh('api', ref, missing_ok=True) is None:
        gh('api', '--method', 'POST', f'{base}/git/refs', '-f', f'ref=refs/tags/{TAG}', '-f', f'sha={sha}')
    else:
        gh('api', '--method', 'PATCH', f'{base}/git/refs/tags/{TAG}', '-f', f'sha={sha}', '-F', 'force=true')
    if gh('release', 'view', TAG, '--json', 'tagName', missing_ok=True) is None:
        gh('release', 'create', TAG, '--verify-tag', '--prerelease', '--title', 'Nightly build', '--notes', 'Preparing the first nightly build.')
    gh('release', 'upload', TAG, *(str(path) for path in assets), '--clobber')
    notes = (f'Rolling nightly build of `{branch}` at commit `{sha}` (workflow run {run_number}).\n\n'
             'The installer and portable ZIP are unsigned. Models and dependencies download on first use.\n')
    gh('release', 'edit', TAG, '--draft=false', '--prerelease', '--latest=false',
       '--title', 'Nightly build', '--notes', notes)
    print('Updated the nightly prerelease at ' + sha)


if __name__ == '__main__':
    try:
        publish(sys.argv[1], os.environ['GH_REPO'], os.environ['DEFAULT_BRANCH'],
                os.environ['GITHUB_SHA'], os.environ['GITHUB_RUN_NUMBER'])
    except (OSError, RuntimeError, KeyError, IndexError) as exc:
        print('Nightly release failed: ' + str(exc), file=sys.stderr)
        sys.exit(1)
