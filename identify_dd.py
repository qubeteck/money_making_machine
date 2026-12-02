"""Identify which git commit the dd/ snapshot matches."""
import subprocess
import hashlib

ROOT = r'D:\Development\money_making_machine'

def git_show(commit, path):
    out = subprocess.run(
        ['git', 'show', f'{commit}:{path}'],
        capture_output=True, cwd=ROOT,
    )
    return out.stdout if out.returncode == 0 else None

def local(path):
    with open(f'{ROOT}\\{path}', 'rb') as fh:
        return fh.read()

files = [
    'app/strategy/confluence.py',
    'app/strategy/backtest.py',
    'app/services/engine.py',
    'app/services/risk.py',
]

commits = ['cdec0fa', '2af5f58', 'fa17211', 'fc4f6a8', 'f9b1c5f', 'ae68e09', 'fd913db', '4e62c3d']

for f in files:
    dd = local(f'dd\\{f}' if f.startswith('app') else f)
    dd_hash = hashlib.sha1(dd).hexdigest()[:10]
    matches = []
    for c in commits:
        blob = git_show(c, f)
        if blob is None:
            continue
        if hashlib.sha1(blob).hexdigest()[:10] == dd_hash:
            matches.append(c)
    print(f'{f:<35} dd_hash={dd_hash} matches={matches or "NO EXACT COMMIT"}')
