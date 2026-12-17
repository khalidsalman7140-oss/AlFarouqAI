"""Owner-run PyPI publisher. DRY RUN by default; nothing is uploaded unless you pass --upload AND --owner-approved.

  python scripts/publish_pypi.py                                   # build + twine check + checks, no upload
  python scripts/publish_pypi.py --repository testpypi --upload --owner-approved   # rehearsal on TestPyPI
  python scripts/publish_pypi.py --repository pypi --upload --owner-approved       # real release

Credentials: set TWINE_USERNAME=__token__ and TWINE_PASSWORD=<API token> in YOUR shell. The token is never read from or written to
a file by this script. PyPI releases are permanent: a version can be yanked but never re-uploaded, so rehearse on TestPyPI first.
"""
import argparse, json, os, re, shutil, subprocess, sys, tarfile, urllib.error, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(cmd, **kw):
    print('+', ' '.join(map(str, cmd)))
    return subprocess.run(cmd, cwd=ROOT, check=True, **kw)


def project_version():
    text = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
    name = re.search(r'^name\s*=\s*"([^"]+)"', text, re.M).group(1)
    version = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M).group(1)
    code = re.search(r"__version__\s*=\s*'([^']+)'", (ROOT / 'src/alfarouqai/core.py').read_text(encoding='utf-8')).group(1)
    return name, version, code


def already_published(name, version, repository):
    host = 'https://pypi.org' if repository == 'pypi' else 'https://test.pypi.org'
    try:
        with urllib.request.urlopen(f'{host}/pypi/{name}/{version}/json', timeout=20) as r:
            return r.status == 200
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False
        raise
    except OSError:
        return None  # offline: cannot tell


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--repository', choices=['testpypi', 'pypi'], default='testpypi')
    ap.add_argument('--upload', action='store_true')
    ap.add_argument('--owner-approved', action='store_true', help='You (the owner) explicitly approve publishing this version')
    a = ap.parse_args()
    name, version, code = project_version()
    if version != code:
        sys.exit(f'Version mismatch: pyproject {version} != core.__version__ {code}')
    print(f'Package {name} {version}')
    if a.upload and not a.owner_approved:
        sys.exit('Refusing to upload without --owner-approved')
    for d in ('dist', 'build'):
        shutil.rmtree(ROOT / d, ignore_errors=True)
    run([sys.executable, '-m', 'build'])
    shutil.rmtree(ROOT / 'build', ignore_errors=True)
    for egg in (ROOT / 'src').glob('*.egg-info'):
        shutil.rmtree(egg, ignore_errors=True)
    files = sorted((ROOT / 'dist').iterdir())
    run([sys.executable, '-m', 'twine', 'check', *map(str, files)])
    wheel = next(f for f in files if f.suffix == '.whl')
    sdist = next(f for f in files if f.name.endswith('.tar.gz'))
    with zipfile.ZipFile(wheel) as z:
        meta = next(n for n in z.namelist() if n.endswith('METADATA'))
        text = z.read(meta).decode()
        assert f'Version: {version}' in text and 'Provides-Extra: all' in text, 'wheel metadata lacks version or the all extra'
        assert not any('OWNER_MASTER_GUIDE' in n for n in z.namelist()), 'private owner guide inside wheel'
    with tarfile.open(sdist) as t:
        assert not any('OWNER_MASTER_GUIDE' in n for n in t.getnames()), 'private owner guide inside sdist'
    print('Built and checked:', *[f.name for f in files])
    published = already_published(name, version, a.repository)
    if published:
        sys.exit(f'{name} {version} already exists on {a.repository}; bump the version (uploads are permanent)')
    if published is None:
        print('WARNING: could not reach the index to check whether this version already exists')
    if not a.upload:
        print('DRY RUN complete. Nothing was uploaded. Re-run with --upload --owner-approved to publish.')
        return
    if not os.environ.get('TWINE_PASSWORD'):
        sys.exit('Set TWINE_USERNAME=__token__ and TWINE_PASSWORD=<token> in your environment first')
    cmd = [sys.executable, '-m', 'twine', 'upload', '--non-interactive']
    if a.repository == 'testpypi':
        cmd += ['--repository-url', 'https://test.pypi.org/legacy/']
    run(cmd + list(map(str, files)))
    print(f'Uploaded. Verify: python -m pip install --no-cache-dir "{name}[all]=={version}" (clean venv)')


if __name__ == '__main__':
    main()
