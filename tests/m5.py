"""Routine M5 regression checks. The full hardware study is separate."""
import json
from pathlib import Path
import subprocess
import tempfile


def call(cmd, *args, errors=()):
    p = subprocess.run(['bin/weaver', cmd, project, *args], capture_output=True, text=True, timeout=60)
    result = json.loads(p.stdout)
    if p.returncode:
        assert result['error'] in errors, result
    else:
        assert not errors or errors == ('UNAVAILABLE_TARGET',), result
    return result


with tempfile.TemporaryDirectory() as tmp:
    project = Path(tmp) / 'test'
    call('init', '--world', 'examples/seam/world.json', '--tag', 'R0')
    # Horizontal blinker one row above the bottom places a live cell in the last row.
    doc = json.loads(Path('examples/seam/request.json').read_text())
    doc['input']['cells'] = [[1, 3], [2, 3], [3, 3]]
    doc.update(steps=5, retain_ticks=[0, 1, 4, 5])
    req = Path(tmp) / 'input.json'
    req.write_text(json.dumps(doc))

    def run(name, target, *options, errors=()):
        return call('run', '--revision', 'R0', '--target', target, '--request', req, '--name', name,
                    *options, errors=errors)

    baseline = run('baseline', 'reference')['manifest']
    for n in [0, 65]:
        run('invalid', 'threaded', '--workers', str(n), errors=('INVALID_JOB',))
    run('invalid', 'scalar', '--workers', '2', errors=('INVALID_JOB',))
    for n in [1, 2, 4, 8]:
        result = run('t'+str(n), 'threaded', '--workers', str(n))
        record = result['manifest']
        assert result['backend_builds'] == int(n == 1)
        assert record['workers'] == n and record['target'] == 'threaded/1'
        assert record['reference_frames_checked'] == 6
        assert record['worker_ns']['compute'] > 0
        assert record['frames'] == baseline['frames']
        assert record['observations'] == baseline['observations']

    out = call('resume', '--run', 't8', '--tick', '1', '--steps', '4', '--target', 'threaded',
               '--workers', '2', '--name', 'tail')['manifest']
    assert out['output'] == baseline['output'] and out['initial_tick'] == 1
    metal = run('gpu', 'metal', errors=('UNAVAILABLE_TARGET',))
    if 'error' in metal:
        assert 'gpu' not in json.loads((project/'refs/main.json').read_text())['runs']
        print('Metal unavailable in this process, no GPU pass claimed')
    else:
        assert metal['manifest']['frames'] == baseline['frames']
        assert metal['manifest']['target'] == 'metal/1'
        print('PASS Metal dispatch padding and odd final tick')

    # Simulate a defect under an otherwise self-consistent local cache.
    from hashlib import sha256
    cache = project / 'cache' / record['build']['key']
    text = (cache / 'worker.cpp').read_text()
    fragment = 'height*(rank+1)/count'
    assert text.count(fragment) == 1
    (cache / 'mutant.cpp').write_text(text.replace(fragment, '(height-1)*(rank+1)/count'))
    meta = json.loads((cache/'build.json').read_text())
    subprocess.run(['c++', 'mutant.cpp', '-o', 'mutant', *meta['spec']['flags']], cwd=cache, check=True)
    (cache/'mutant').replace(cache/'worker')
    meta['artifact'] = sha256((cache/'worker').read_bytes()).hexdigest()
    (cache/'build.json').write_text(json.dumps(meta))
    failure = run('dropped', 'threaded', '--workers', '1', errors=('FAILED_CHECK',))
    evidence = json.loads((project/'evidence'/failure['detail'].split()[-1]).read_text())
    assert evidence['tick'] == 1 and evidence['position'] == [2, 4]
    assert 'dropped' not in json.loads((project/'refs/main.json').read_text())['runs']
    print('PASS threaded row splits, sparse retention, resume and dropped last row rejection')
