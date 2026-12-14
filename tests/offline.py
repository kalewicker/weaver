"""Repeat the documented journey without shipping the simulator to the reader."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile

commands = [shlex.split(line) for line in Path('tests/journey.sh').read_text().splitlines()]


def snapshot(root):
    return {p.relative_to(root): (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes())
            for p in root.rglob('*') if p.is_file()}


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    env = dict(os.environ, HOME=tmp, XDG_CACHE_HOME=str(root / 'cache'))
    demo = root / 'demo'
    offline = root / 'reader'
    for folder in ['src', 'domains/grid', 'bin', 'examples/seam']:
        (offline / folder).mkdir(parents=True, exist_ok=True)
    for file in [*Path('src').glob('*.lisp'), Path('bin/weaver'),
                 Path('domains/grid/schema.lisp'), Path('domains/grid/observe.lisp'),
                 Path('examples/seam/open-survey-x.json')]:
        shutil.copy2(file, offline / file)

    def execute(command, full=False):
        args = command.copy()
        args[2] = str(demo)
        p = subprocess.run(args, cwd=None if full else offline, env=env,
                           capture_output=True, text=True, timeout=15)
        assert p.returncode == 0, p
        result = json.loads(p.stdout)
        if not full:
            assert result['transition_calls'] == result['backend_builds'] == 0
        return result

    for line in commands[:3]:
        run = execute(line, full=True)
    assert execute(next(c for c in commands if c[1] == 'verify'), full=True)['crossed'] == 8192
    frames = run['manifest']['frames']
    before = snapshot(demo / 'blobs')
    installed = snapshot(offline)
    for line in commands[3:]:
        if line[1] == 'verify':
            continue
        result = execute(line)
        if line[1] == 'compare':
            comparison = result
    assert execute(next(c for c in commands if c[1] == 'compare')) == comparison
    expected = dict(old_counts=[1, 1, 1], new_counts=[2, 1, 2], population=[3, 3, 3],
                    first_difference=dict(tick=0, old=1, new=2),
                    removed_connection=[[0, 2], [4, 2]], frame_references_reused=3,
                    transition_calls=0, backend_builds=0, dynamics_unchanged=True,
                    prior_report_resolves=True, frames=frames)
    assert all(comparison[k] == v for k, v in expected.items())
    assert snapshot(demo / 'blobs') == before and snapshot(offline) == installed
    assert not any(p.is_file() and (os.access(p, os.X_OK) or p.suffix == '.fasl')
                   for p in root.rglob('*') if p != offline / 'bin/weaver')
    print('PASS simulator absent, unchanged blobs and installation, reports resolve after undo')
