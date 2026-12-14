"""Independent, complete-state checks on rectangular grids and nonstandard rules."""
import json
from pathlib import Path
import subprocess
import tempfile


def advance(live, width, height, mode, born, survive):
    counts = {}
    for x, y in live:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx or dy:
                    a, b = x + dx, y + dy
                    dest = (a % width if mode & 1 else a, b % height if mode & 2 else b)
                    counts[dest] = counts.get(dest, 0) + 1
    return {(x, y) for x in range(width) for y in range(height)
            if counts.get((x, y), 0) in (survive if (x, y) in live else born)}


def exercise(directory, width, height, mode, steps, live, born):
    project = directory / 'project'
    doc = json.loads(Path('examples/seam/world.json').read_text())
    nodes = {node['id']: node for node in doc['nodes']}
    nodes['board'].update(width=width, height=height)
    nodes['motion-edge'].update(x='wrap' if mode & 1 else 'open', y='wrap' if mode & 2 else 'open')
    nodes['life']['born'] = born
    req = json.loads(Path('examples/seam/request.json').read_text())
    req['input']['cells'] = sorted(live)
    req.update(steps=steps, retain_ticks=list(range(steps + 1)))
    world, request = directory / 'w.json', directory / 'r.json'
    world.write_text(json.dumps(doc))
    request.write_text(json.dumps(req))
    subprocess.check_output(['bin/weaver', 'init', project, '--world', world, '--tag', 'R0'])
    run = json.loads(subprocess.check_output(['bin/weaver', 'run', project, '--revision', 'R0',
                                              '--target', 'reference', '--request', request, '--name', 'r']))
    assert run['transition_calls'] == steps
    for recipe in ('direct', 'tables'):
        scalar = json.loads(subprocess.check_output([
            'bin/weaver', 'run', project, '--revision', 'R0', '--target', 'scalar',
            '--recipe', recipe, '--request', request, '--name', recipe]))['manifest']
        for key in ('frames', 'output', 'observations', 'trajectory'):
            assert scalar[key] == run['manifest'][key], (recipe, key)
        assert scalar['reference_frames_checked'] == steps + 1
    for t, ref in zip(range(steps + 1), run['manifest']['frames'], strict=True):
        expected = bytes((i % width, i // width) in live for i in range(width * height))
        assert ref['tick'] == t and (project / 'blobs' / ref['blob']).read_bytes() == expected
        live = advance(live, width, height, mode, born, [2, 3])


cases = [(7, 5, 0, 0, set(), [3]), (7, 5, 1, 3, set(), [0, 3]),
         (7, 5, 2, 4, {(0, 0), (0, 1), (1, 0), (1, 1)}, [3])]
for w, h, m, n in [(7, 5, 1, 5), (31, 33, 2, 4), (127, 65, 3, 3)]:
    cells = {(i % w, i // w) for i in range(w * h) if (i * i + 17 * i + 3) % 101 < 31}
    cases.append((w, h, m, n, cells, [3]))
for case in cases:
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp), *case)
print('PASS six complete trajectories on SBCL and both scalar recipes including rectangular grids and birth on zero')
