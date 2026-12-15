"""M5 target checks and all ordered cross-engine snapshot pairs. Run from repo root."""
from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def cli(cmd, *args):
    p = subprocess.run(['bin/weaver', cmd, project, *args], capture_output=True, text=True, timeout=240)
    if p.returncode:
        raise RuntimeError(p.stdout or p.stderr)
    return json.loads(p.stdout)


out = Path(sys.argv[1])
records = {}
with tempfile.TemporaryDirectory() as tmp:
    project = Path(tmp) / 'seam'
    try:
        for line in Path('tests/journey.sh').read_text().splitlines():
            _, command, _, *args = line.split()
            cli(command, *args)
        targets = ['reference', 'scalar', 'threaded', 'metal']
        for target in targets[1:]:
            for suite in ['E01', 'E02']:
                counts = [1, 2, 4, 8] if target == 'threaded' and suite == 'E01' else [4]
                for count in counts:
                    key = f'{target}-{suite}' + (f'-{count}' if target == 'threaded' else '')
                    print(key, flush=True)
                    options = ['--workers', str(count)] if target == 'threaded' else []
                    result = cli('verify', '--suite', suite, '--target', target, *options)
                    assert result['target'] == target
                    if suite == 'E02':
                        for recipe in result['recipes']:
                            assert recipe['pins_verified'] == 2 and recipe['cold_builds'] == 1
                    records[key] = result
                    out.write_text(json.dumps(records, indent=2) + '\n')
        # A non-square, fully wrapped board with a glider still moving at the split.
        project = Path(tmp) / 'glider'
        world = json.loads(Path('examples/seam/world.json').read_text())
        world['nodes'][0].update(width=31, height=33)
        spec = Path(tmp) / 'world.json'
        spec.write_text(json.dumps(world))
        cli('init', '--world', spec, '--tag', 'R0')
        request = json.loads(Path('examples/seam/request.json').read_text())
        request['input']['cells'] = [[1,0],[2,1],[0,2],[1,2],[2,2]]
        for target in ['baseline', *targets]:
            n = 40 if target == 'baseline' else 17
            request.update(steps=n, retain_ticks=list(range(n+1)))
            spec.write_text(json.dumps(request))
            run = cli('run', '--target', 'reference' if n == 40 else target, '--name', target,
                      '--request', spec, '--revision', 'R0')['manifest']
            if n == 40:
                expected = run['frames']
                assert len(set(f['blob'] for f in expected)) == 41
            else:
                assert run['frames'] == expected[:18]
        bundle = Path(tmp) / 'bundle'
        cli('export', '--to', bundle)
        project = Path(tmp) / 'fresh'
        cli('import', '--from', bundle)
        records['pairs'] = {}
        for source, dest in permutations(targets, 2):
            name = source+'-to-'+dest
            tail = cli('resume', '--target', dest, '--run', source, '--tick', '17', '--steps', '23',
                       '--name', name)['manifest']
            assert tail['target'] == dest+'/1' and tail['frames'] == expected[17:]
            records['pairs'][name] = tail['output']
        print('PASS 12 ordered pairs after export/import', flush=True)
    except Exception as exc:
        records['failure'] = str(exc).replace(tmp, '<temporary>')
        raise
    finally:
        out.write_text(json.dumps(records, indent=2) + '\n')
