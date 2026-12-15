"""Bounded M5 timing run. Execute from the checkout root on macOS."""
from hashlib import sha256, shake_256
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent
TARGETS = [('scalar', 0), ('threaded', 1), ('threaded', 2), ('threaded', 4), ('threaded', 8), ('metal', 0)]
clock = time.perf_counter_ns


def digest(data):
    return sha256(data).hexdigest()


def oracle(board, n):
    # Pack each row in a Python integer. Add the eight neighbor bitsets
    # with ripple carries, then select counts 3 and 2 at every bit in parallel.
    mask = (1 << n) - 1
    rows = [int(''.join(map(str, board[i:i+n])), 2) for i in range(0, len(board), n)]
    result = [board]
    for _ in range(8):
        west = [(r << 1 & mask) | (r >> (n-1)) for r in rows]
        east = [(r >> 1) | ((r & 1) << (n-1)) for r in rows]
        out = []
        for y, center in enumerate(rows):
            z = (y+1) % n
            a = b = c = d = 0
            for v in (west[y-1], rows[y-1], east[y-1], west[y], east[y], west[z], rows[z], east[z]):
                a, carry = a ^ v, a & v
                b, carry = b ^ carry, b & carry
                c, carry = c ^ carry, c & carry
                d |= carry
            out.append((a | center) & b & ~(c | d))
        rows = out
        result.append(bytes(int(v) for r in rows for v in format(r, f'0{n}b')))
    return result


def command(*args):
    p = subprocess.run(args, capture_output=True, text=True, timeout=10)
    return p.stdout.strip() if p.returncode == 0 else 'unavailable'


def conditions():
    return dict(power=command('pmset', '-g', 'batt'), thermal=command('pmset', '-g', 'therm'))


def timeout(*_):
    raise TimeoutError('Worker or experiment exceeded time budget')


def remaining(limit):
    left = deadline - time.monotonic()
    if left <= 0:
        timeout()
    return min(left, limit)


def sample(folder, build, target, count, frames, ticks):
    n = build['spec']['stages'][0]['shape'][0]
    job = dict(budget=128, build=build['key'], cases=1, contract=1, dynamics=build['spec']['dynamics'],
               height=n, initial=0, input=digest(frames[0]), recipe='direct', steps=8, target=target,
               ticks=ticks, width=n)
    if count:
        job['workers'] = count
    exe = folder / 'cache' / build['key'] / 'worker'
    assert digest(exe.read_bytes()) == build['artifact']
    for path in folder.glob('*.bin'):
        path.unlink()
    start = clock()
    (folder / 'input.bin').write_bytes(frames[0])
    (folder / 'job').write_text(json.dumps(job, sort_keys=True, separators=(',', ':')))
    with (folder / 'job').open('rb') as inp, (folder / 'result').open('wb') as output:
        wall = clock()
        p = subprocess.Popen([exe], cwd=folder, stdin=inp, stdout=output)
        try:
            signal.setitimer(signal.ITIMER_REAL, remaining(15))
            _, status, usage = os.wait4(p.pid, 0)
            p.returncode = os.waitstatus_to_exitcode(status)
        except BaseException:
            p.kill()
            p.wait()
            raise
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        done = clock()
    assert p.returncode == 0, (target, p.returncode)
    result = json.loads((folder / 'result').read_bytes())
    assert result['status'] == 'complete' and result['workers'] == count
    assert all(job[k] == result[k] for k in ('target', 'build', 'dynamics'))
    assert {path.name for path in folder.glob('*.bin')} == {'input.bin', *(f'{t}.bin' for t in ticks)}
    data = []
    for t, record in zip(ticks, result['frames'], strict=True):
        b = (folder / f'{t}.bin').read_bytes()
        assert record == dict(bytes=len(b), sha256=digest(b), tick=t)
        assert b == frames[t], (target, count, n, t)
        data.append(b)
    verified = clock()
    population = [b.count(1) for b in data]
    end = clock()
    ns = result['ns']
    return dict(**ns, wall=done-wall, overhead=done-wall-sum(ns.values()), verify=verified-done,
                observe=end-verified, total=end-start, rss=usage.ru_maxrss, population=population)


def bench(folder, log):
    meta = dict(machine=command('sysctl', '-n', 'hw.model', 'hw.ncpu', 'machdep.cpu.brand_string'),
                compiler=command('c++', '--version').splitlines()[0], os=command('sw_vers', '-productVersion'),
                protocol=digest((ROOT/'protocol.md').read_bytes()), before=conditions(), builds=[])
    attempt = {}
    try:
        for n in (64, 256, 1024):
            builds = {}
            for target in ('scalar', 'threaded', 'metal'):
                attempt = dict(size=n, target=target, phase='build')
                start = clock()
                raw = subprocess.check_output(['sbcl', '--script', 'experiments/m5/build.lisp', folder,
                                               str(n), target], timeout=remaining(90))
                record = builds[target] = json.loads(raw)
                meta['builds'].append(dict(**attempt, build_ns=clock()-start, key=record['key'],
                                           artifact=record['artifact'], source=record['source']))
            source = shake_256(f'weaver-m5-{n}'.encode()).digest(n*n)
            for threshold in (26, 90, 166):
                frames = oracle(bytes(x < threshold for x in source), n)
                for retention, ticks in [('full', list(range(9))), ('sparse', [0, 8])]:
                    print(n, threshold, retention, n*n*len(ticks), 'frame bytes per job', flush=True)
                    for r in range(-1 if threshold == 26 and retention == 'full' else 0, 9):
                        order = TARGETS[r%6:]+TARGETS[:r%6]
                        if r % 2:
                            order.reverse()
                        if r == -1:
                            order = [TARGETS[0], TARGETS[1], TARGETS[-1]]
                        for target, count in order:
                            attempt = dict(size=n, threshold=threshold, retention=retention, target=target,
                                           workers=count, round=r)
                            row = sample(folder, builds[target], target, count, frames, ticks)
                            print(json.dumps(attempt | row, separators=(',', ':')), file=log, flush=True)
    except BaseException as exc:
        meta.update(failure=repr(exc), attempt=attempt)
        raise
    finally:
        meta['after'] = conditions()
        (ROOT/'machine.json').write_text(json.dumps(meta, indent=2)+'\n')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    checks = json.loads((ROOT/'qualification.json').read_text())
    assert 'failure' not in checks and len(checks['pairs']) == 12
    assert all(t+'-E02'+('-4' if t=='threaded' else '') in checks for t in ('scalar','threaded','metal'))
    deadline = time.monotonic()+900
    signal.signal(signal.SIGALRM, timeout)
    with tempfile.TemporaryDirectory() as tmp, (ROOT/'samples.jsonl').open('x') as log:
        bench(Path(tmp), log)
