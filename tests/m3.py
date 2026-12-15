"""Exercise public M3 commands, a real broken candidate and the wire contract."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile


def call(cmd, project, *args, error=None, offline=False):
    env = os.environ.copy()
    if offline:
        env['WEAVER_OFFLINE'] = '1'
    p = subprocess.run(['bin/weaver', cmd, project, *args, '--json'], env=env,
                       capture_output=True, text=True, timeout=90)
    assert p.returncode == int(bool(error)), p
    result = json.loads(p.stdout)
    assert result.get('error') == error, result
    return result


def wire_test(directory, build):
    exe = directory / 'cache' / build['key'] / 'worker'
    blob = bytes((19456 >> i) & 1 for i in range(25))
    job = dict(contract=1, budget=128, build=build['key'], dynamics=build['spec']['dynamics'],
               cases=1, target='scalar', recipe='direct', initial=0, steps=2, ticks=[0, 1, 2],
               width=5, height=5, input=hashlib.sha256(blob).hexdigest())
    with tempfile.TemporaryDirectory() as tmp:
        def check(status, data=blob, **changes):
            (Path(tmp) / 'input.bin').write_bytes(data)
            wire = json.dumps(job | changes, sort_keys=True, separators=(',', ':')).encode()
            proc = subprocess.run([exe], cwd=tmp, input=wire, capture_output=True, timeout=5)
            assert proc.returncode == status, proc

        check(0)
        check(0, ticks=[0, 2])
        for invalid in [dict(build='wrong'), dict(width=4), dict(ticks=[0, 1]), dict(ticks=[0, 1, 1, 2]), dict(extra=1),
                        dict(dynamics='old'), dict(recipe='tables'), dict(contract=2)]:
            check(2, **invalid)
        check(4, steps=129)
        check(2, blob[:-1])
        check(2, blob + b'0')
        check(2, bytes(25))
        bad = bytes([2]) + blob[1:]
        check(2, bad, input=hashlib.sha256(bad).hexdigest())


def break_candidate(project, build):
    # Deliberately pair a stale-buffer executable with a matching cache checksum.
    # Host must still detect the first wrong byte via independent evaluation.
    cache = project / 'cache' / build['key']
    text = (cache / 'worker.cpp').read_text()
    assert 'std::swap(old, next);' in text
    (cache / 'bad.cpp').write_text(text.replace('std::swap(old, next);', ''))
    subprocess.run(['c++', 'bad.cpp', '-o', 'bad', *build['spec']['flags']], cwd=cache, check=True)
    (cache / 'bad').replace(cache / 'worker')
    meta = json.loads((cache / 'build.json').read_text())
    meta['artifact'] = hashlib.sha256((cache / 'worker').read_bytes()).hexdigest()
    (cache / 'build.json').write_text(json.dumps(meta))
    refs = project / 'refs/main.json'
    before = refs.read_bytes()
    failure = call('run', project, '--target', 'scalar', '--revision', 'R0', '--name', 'broken',
                   '--request', 'examples/seam/request.json', error='FAILED_CHECK')
    assert 'tick 1' in failure['detail'] and refs.read_bytes() == before
    record = json.loads((project / 'evidence' / failure['detail'].split()[-1]).read_text())
    assert record['position'] == [0, 1] and record['expected'] != record['actual']
    (cache / 'worker').write_bytes(b'corrupt')
    assert call('build', project, '--revision', 'R0', '--target', 'scalar')['backend_builds'] == 1


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    p, bundle, copy = root / 'source project', root / 'portable', root / 'restored'
    for line in Path('tests/journey.sh').read_text().splitlines():
        _, cmd, _, *args = shlex.split(line)
        call(cmd, p, *args)
    build = call('build', p, '--target', 'scalar', '--revision', 'R0')
    same = call('build', p, '--target', 'scalar', '--revision', 'R1')
    assert build['backend_builds'] == 1 and same['backend_builds'] == 0 and build['key'] == same['key']
    wire_test(p, build)
    break_candidate(p, build)
    call('build', p, '--target', 'scalar', '--revision', 'R0', offline=True, error='UNAVAILABLE_TARGET')
    call('resume', p, '--run', 'run-01', '--tick', '3', '--steps', '1', '--target', 'scalar',
         '--name', 'missing', error='MISSING_FRAME')
    request = json.loads(Path('examples/seam/request.json').read_text())
    request.update(steps=40, retain_ticks=list(range(41)))
    path = root / 'request.json'
    path.write_text(json.dumps(request))
    expected = call('run', p, '--target', 'reference', '--revision', 'R0',
                    '--request', path, '--name', 'full')['manifest']
    request.update(steps=17, retain_ticks=[0, 17])
    path.write_text(json.dumps(request))
    prefix = call('run', p, '--target', 'scalar', '--revision', 'R1',
                  '--request', path, '--name', 'prefix')['manifest']
    assert prefix['reference_frames_checked'] == 18
    assert prefix['frames'] == [expected['frames'][i] for i in (0, 17)]
    exported = call('export', p, '--to', bundle, offline=True)
    assert not any((bundle / k).exists() for k in ['tmp', 'cache', 'writer.lock'])
    assert not any(f.is_file() and os.access(f, os.X_OK) for f in bundle.rglob('*'))
    manifest = bundle / 'manifest.json'
    saved = manifest.read_bytes()
    manifest.write_text(json.dumps(json.loads(saved) | {'worker': 2}))
    call('import', copy, '--from', bundle, error='INVALID_BUNDLE')
    assert not copy.exists()
    manifest.write_bytes(saved)
    blob = next((bundle / 'blobs').iterdir())
    original = blob.read_bytes()
    blob.write_bytes(bytes(len(original)))
    call('import', copy, '--from', bundle, error='CORRUPT_BLOB')
    assert not copy.exists()
    blob.write_bytes(original)
    assert call('import', copy, '--from', bundle, offline=True) == exported
    call('import', copy, '--from', bundle, error='NAME_EXISTS')
    assert call('compare', copy, 'original', 'revised', offline=True)['new_counts'] == [2, 1, 2]
    assert not (copy / 'cache').exists()
    for source, target in [('full', 'scalar'), ('prefix', 'reference')]:
        tail = call('resume', copy, '--run', source, '--tick', '17', '--steps', '23',
                    '--target', target, '--recipe', 'tables', '--name', target, '--revision', 'R0')
        assert tail['manifest']['frames'] == expected['frames'][17:]
        assert tail['manifest']['output'] == expected['output']
        assert tail['backend_builds'] == int(target == 'scalar')
    before = (copy / 'refs/main.json').read_bytes()
    result = call('verify', copy, '--suite', 'E02')
    assert result['backend_builds'] == 2 and (copy / 'refs/main.json').read_bytes() == before
    for recipe in result['recipes']:
        assert recipe['pins_verified'] == 2 and len(recipe['replays']) == 5
        assert len(recipe['continuations']) == 2
    print('PASS two cold E02 builds, five replays each, two pins, both 17+23 directions')
    corpus = call('verify', copy, '--suite', 'scalar-corpus')
    assert corpus['cases_per_recipe'] == 2048 and corpus['batches'] == 8
    print('PASS eight scalar batches, worker validation, broken candidate and corrupt bundle rejection')
