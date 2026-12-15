"""Three scripted editing paths. No claim of human effort or coding-assistant performance."""
from dataclasses import dataclass, replace
import ast
import json
from pathlib import Path
import sys
import tempfile
from time import monotonic

from e05 import cli, MODEL, SEEDS


@dataclass(frozen=True)
class Boundary:
    x: str
    y: str

    def edit(self, axis, value):
        assert axis in ('x', 'y') and value in ('open', 'wrap')
        return replace(self, **{axis: value})


def components(cells, side, edge):
    left = set(map(tuple, cells))
    count = 0
    while left:
        todo = [left.pop()]
        count += 1
        while todo:
            x, y = todo.pop()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                a, b = x+dx, y+dy
                pos = (a % side if edge.x == 'wrap' else a, b % side if edge.y == 'wrap' else b)
                if pos in left:
                    todo.append(pos)
                    left.remove(pos)
    return count


def trial(root, side, axes, seed):
    # Two disjoint live pairs, each crossing just one seam. All die by tick one.
    cells = [[0, 3], [side-1, 3], [3, 0], [3, side-1]]
    world = json.loads(Path('examples/seam/world.json').read_text())
    nodes = {n['id']: n for n in world['nodes']}
    nodes['board'].update(width=side, height=side)
    nodes['survey-edge'].update(x='open', y='open')
    request = json.loads(Path('examples/seam/request.json').read_text())
    request['input']['cells'] = cells
    spec = root/'world.json'
    spec.write_text(json.dumps(world))
    data = root/'input.json'
    data.write_text(json.dumps(request))
    project = root/'project'
    cli(project, 'init', '--world', spec, '--tag', 'R0')
    run = cli(project, 'run', '--name', 'r', '--request', data, '--revision', 'R0', '--target', 'reference')
    check = cli(project, 'check', '--revision', 'R0')
    source = root/'settings.py'
    source.write_text("X = 'open'\nY = 'open'\n")
    config = Boundary('open', 'open')
    row = dict(side=side, axes=axes, seed=seed, steps=[], arms={k:dict(ms=0, done=0) for k in 'ABD'})
    expected = dict(x='open', y='open')
    for i, axis in enumerate(axes):
        value = 'wrap' if expected[axis] == 'open' else 'open'
        expected[axis] = value
        correct = [4-list(expected.values()).count('wrap'), 0, 0]
        text = f'{value} survey {axis}'
        start = monotonic()
        decision = cli(project, 'propose', '--run', 'r', '--text', text, '--name', f'i{i}',
                       '--model', MODEL, '--seed', str(seed))
        elapsed = int((monotonic()-start)*1000)
        calls = decision['attempts']
        model_ms = sum(a.get('latency_ms', 0) for a in calls)
        row['steps'].append(dict(text=text, expected=correct, attempts=calls, selected=decision['selected']))
        # All arms see the same raw output and use the same explicit review gate.
        raw = decision['classifier']
        for arm, stats in row['arms'].items():
            if stats['done'] != i:
                continue
            stats['ms'] += elapsed if arm == 'D' else model_ms
            if stats['ms'] >= 90000:
                stats['failure'] = 'timeout'
                continue
            if raw != f'survey-{axis}-{value}':
                stats['failure'] = 'proposal rejected'
                continue
            start = monotonic()
            try:
                if arm == 'A':
                    lines = source.read_text().splitlines()
                    lines['xy'.index(axis)] = f'{axis.upper()} = {value!r}'
                    source.write_text('\n'.join(lines)+'\n')
                    edge = Boundary(*(ast.literal_eval(s.split(' = ')[1]) for s in source.read_text().splitlines()))
                elif arm == 'B':
                    config = config.edit(axis, value)
                    edge = config
                else:
                    draft, tag = f'd{i}', f'R{i+1}'
                    cli(project, 'alternatives', '--name', f'i{i}', '--choose', 'survey', '--draft', draft,
                        '--reason', 'scripted review')
                    cli(project, 'preview', '--draft', draft, '--run', 'r')
                    cli(project, 'commit', '--draft', draft, '--expect', f'R{i}', '--tag', tag)
                    report = cli(project, 'observe', '--run', 'r', '--revision', tag, '--query', 'colonies')
                    assert report['frames'] == run['manifest']['frames']
                    assert cli(project, 'check', '--revision', tag)['dynamics'] == check['dynamics']
                    assert report['values'] == correct
                if arm != 'D':
                    assert edge == Boundary(**expected)
                    assert [components(cells, side, edge), 0, 0] == correct
                    assert json.loads(data.read_text()) == request and json.loads(spec.read_text()) == world
                stats['done'] += 1
            except Exception as exc:
                stats['failure'] = type(exc).__name__
            stats['ms'] += int((monotonic()-start)*1000)
            if stats['ms'] >= 90000:
                stats['failure'] = 'timeout'
        if not any(s['done'] == i+1 and 'failure' not in s for s in row['arms'].values()):
            break
    return row


if __name__ == '__main__':
    with Path(sys.argv[1]).open('x') as log:
        for side in (7, 9, 11):
            for axes in ('xx', 'xy', 'yx', 'yy'):
                for seed in SEEDS:
                    with tempfile.TemporaryDirectory() as folder:
                        try:
                            row = trial(Path(folder), side, axes, seed)
                        except Exception as e:
                            row = dict(side=side, axes=axes, seed=seed, failure=type(e).__name__)
                        print(json.dumps(row, separators=(',', ':')), file=log, flush=True)
