"""Run from repo root. Preserve one row for every scheduled attempt."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
MODEL = 'qwen2.5:0.5b'
SEEDS = [11, 29, 47]


def cli(project, cmd, *args, timeout=75):
    proc = subprocess.run(['bin/weaver', cmd, project, *args], capture_output=True, timeout=timeout, text=True)
    data = json.loads(proc.stdout)
    if proc.returncode:
        raise RuntimeError(data['error'])
    return data


def init(folder):
    base = cli(folder, 'init', '--world', 'examples/seam/world.json', '--tag', 'R0')['revision']
    cli(folder, 'run', '--name', 'sample', '--target', 'reference',
        '--revision', 'R0', '--request', 'examples/seam/request.json')
    return base


def check(record, group, axis):
    response = record['response']
    kind = response['kind']
    if group == 'clear':
        if kind != 'patch':
            return False
        patch = response['options'][0]['patch']
        return patch['ops'] == [dict(op='set-field', id='survey-edge', field=axis, expect='wrap', value='open')]
    if group == 'ambiguous':
        if kind == 'question':
            return 'scope' in response['question'] or 'boundary' in response['question']
        wanted = [['survey-edge'], ['motion-edge'], ['survey-edge', 'motion-edge']]
        return (kind == 'alternatives' and
                [[op['id'] for op in o['patch']['ops']] for o in response['options']] == wanted and
                all(op['field'] == axis and op['value'] == 'open'
                    for o in response['options'] for op in o['patch']['ops']))
    if group == 'contradiction':
        c = response.get('conflict') or {}
        return kind == 'question' and (c.get('tick'), c.get('population'), c.get('requested')) == (1, 3, 0)
    return kind == 'unsupported'


def main(log):
    panel = json.loads((ROOT/'e05.json').read_text())
    with tempfile.TemporaryDirectory() as tmp, Path(log).open('x') as out:
        project = Path(tmp)
        base = init(project)
        for group, texts in panel.items():
            for i, text in enumerate(texts):
                axis = 'xy'[i % 2]
                for seed in [None, *SEEDS]:
                    row = dict(group=group, request=text, seed=seed, case=i, base=base, correct=False)
                    try:
                        options = [] if seed is None else ['--model', MODEL, '--seed', str(seed)]
                        result = cli(project, 'propose', '--name', f'{group}-{i}-{seed}', '--text', text,
                                     '--run', 'sample', *options)
                        refs = json.loads((project/'refs/main.json').read_text())
                        row.update(attempts=result['attempts'], context=result['context'],
                                   classifier=result['classifier'], selected=result['selected'],
                                   kind=result['response']['kind'], transitions=result['transition_calls'],
                                   published=refs['head'] != base, drafts=len(refs['drafts']),
                                   correct=check(result, group, axis))
                    except Exception as exc:
                        row['failure'] = type(exc).__name__
                    print(json.dumps(row, separators=(',', ':')), file=out, flush=True)
            print('Completed', group, flush=True)


if __name__ == '__main__':
    main(sys.argv[1])
