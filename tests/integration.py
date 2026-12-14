"""Process boundaries are intentional. Each invocation starts with cold Lisp state."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

with tempfile.TemporaryDirectory() as tmp:
    project = Path(tmp) / 'project'

    def call(cmd, *args, error=None, fault=None):
        env = os.environ.copy()
        if fault:
            env['WEAVER_FAULT'] = fault
        p = subprocess.run(['bin/weaver', cmd, project, *args, '--json'],
                           capture_output=True, text=True, env=env, timeout=15)
        if fault:
            assert p.returncode == 77, p
            return
        assert p.returncode == int(bool(error)), p
        r = json.loads(p.stdout)
        assert r.get('error') == error, r
        if not error and cmd not in ('run', 'verify'):
            assert r['transition_calls'] == r['backend_builds'] == 0
        return r

    r0 = call('init', '--world', 'examples/seam/world.json', '--tag', 'R0')['revision']
    base = call('check', '--revision', 'HEAD')
    run = call('run', '--revision', 'R0', '--request', 'examples/seam/request.json',
               '--target', 'reference', '--name', 'run-01')
    assert run['transition_calls'] == 2
    refs = run['manifest']['frames']
    blobs = project / 'blobs'
    assert len(list(blobs.iterdir())) == 2
    for ref, mask in zip(refs, [19456, 33824, 19456], strict=True):
        data = (blobs / ref['blob']).read_bytes()
        assert hashlib.sha256(b'5:blobs25:' + data).hexdigest() == ref['blob']
        assert data == bytes((mask >> i) & 1 for i in range(25))

    def pin(rev, name):
        return call('observe', '--run', 'run-01', '--revision', rev,
                    '--query', 'colonies', '--pin', name, '--no-replay')

    assert pin('R0', 'original')['values'] == [1, 1, 1]
    patch = Path('examples/seam/open-survey-x.json')
    wrong = json.loads(patch.read_text())
    wrong['ops'][0]['id'] = 'motion-edge'
    wrong['preserve'] = []
    bad = Path(tmp) / 'bad.json'
    bad.write_text(json.dumps(wrong))
    call('propose', '--patch', bad, '--name', 'bad', error='PRESERVATION_FAILED')
    impact = call('propose', '--patch', patch, '--name', 'survey')
    assert impact['affected'] == ['colonies', 'survey-edge']
    preview = ('preview', '--draft', 'survey', '--run', 'run-01', '--no-replay', '--no-build')
    blob = blobs / refs[1]['blob']
    data = blob.read_bytes()
    blob.unlink()
    assert 'tick 1' in call(*preview, error='MISSING_FRAME')['detail']
    assert not blob.exists()
    blob.write_bytes(bytes(len(data)))
    call(*preview, error='CORRUPT_BLOB')
    blob.write_bytes(data)
    commit = ('commit', '--draft', 'survey', '--expect', 'R0', '--tag', 'R1')
    call(*commit, error='MISSING_EVIDENCE')
    result = call(*preview)['comparison']
    assert result['removed_connection'] == [[0, 2], [4, 2]]
    blob.write_bytes(bytes(len(data)))
    call(*commit, error='CORRUPT_BLOB')
    blob.write_bytes(data)
    for stage in ['before-object', 'after-object', 'before-head', 'after-head']:
        call(*commit, fault=stage)
        current = call('check', '--revision', 'HEAD')
        assert (current == base) == (stage != 'after-head')
    assert current == call('check', '--revision', 'R1')
    assert base['dynamics'] == current['dynamics'] and base['colonies'] != current['colonies']
    call(*commit, error='STALE_BASE')
    assert pin('R1', 'revised')['values'] == [2, 1, 2]
    assert call('explain', 'revised', '--tick', '0')['removed_connection'] == [[0, 2], [4, 2]]
    assert 'removed_connection' not in call('explain', 'revised', '--tick', '1')
    assert call('restore', '--revision', 'R0', '--expect', 'R1')['revision'] == r0
    assert call('check', '--revision', 'HEAD') == base
    diff = call('compare', 'original', 'revised', '--first-difference')
    assert diff['frames'] == refs and diff['prior_report_resolves']
    assert diff['first_difference'] == dict(tick=0, old=1, new=2)
    print('PASS fault recovery, stale base, evidence integrity, witness and restore')
