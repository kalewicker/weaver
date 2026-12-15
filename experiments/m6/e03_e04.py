"""Scripted edit chain and equivalent projections. Run from checkout root."""
import json
from pathlib import Path
import subprocess
import tempfile

from e05 import cli, init


def expect(command, error, *args):
    proc = subprocess.run(['bin/weaver', command, project, *args], capture_output=True, text=True, timeout=10)
    assert proc.returncode == 1 and json.loads(proc.stdout)['error'] == error, proc
    return error


def view(method):
    message = dict(action='preview', method=method, patch=patch, axis='x', value='open', text='open survey x',
                   name=method, run='sample', base=base, id=method)
    return json.loads(subprocess.check_output(['bin/weaver', 'workbench', project],
                                             input=json.dumps(message).encode()))


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    project = root/'project'
    base = init(project)
    check = cli(project, 'check', '--revision', 'R0')
    original = cli(project, 'observe', '--run', 'sample', '--query', 'colonies', '--revision', 'R0',
                   '--pin', 'original')
    patch = json.loads(Path('examples/seam/open-survey-x.json').read_text())
    candidates = {method: view(method)['impact']['candidate'] for method in ('seam', 'field', 'text', 'patch')}
    candidates['manual'] = cli(project, 'propose', '--name', 'manual', '--patch',
                               'examples/seam/open-survey-x.json')['candidate']
    capture = root/'recording.json'
    capture.write_text(json.dumps(dict(base=base, request='Open survey x',
                                       attempts=[dict(raw='{"choice":"survey-x-open"}')])))
    decision = cli(project, 'propose', '--text', 'Open survey x', '--recorded', capture,
                   '--run', 'sample', '--name', 'recorded')
    candidates['scripted_recording'] = decision['response']['options'][0]['candidate']
    assert len(set(candidates.values())) == 1
    chain = []
    for i in range(5):
        tag = f'R{i+1}'
        name = 'edit'+str(i)
        cli(project, 'propose', '--name', name, '--patch', 'examples/seam/open-survey-x.json')
        cli(project, 'preview', '--draft', name, '--run', 'sample')
        changed = cli(project, 'commit', '--draft', name, '--expect', 'R0', '--tag', tag)['revision']
        events = ['observer']
        events.append(expect('commit', 'STALE_BASE', '--draft', 'field', '--expect', 'R0', '--tag', 'stale'))
        spec = root/'patch.json'
        for target, field, code in [('colonies', 'label', 'INVALID_SPEC'), ('motion-edge', 'x', 'PRESERVATION_FAILED')]:
            edit = json.loads(json.dumps(patch))
            edit['base'] = changed
            edit['ops'][0].update(id=target, field=field)
            spec.write_text(json.dumps(edit))
            events.append(expect('propose', code, '--name', 'negative', '--patch', spec))
        blob = project/'blobs'/original['frames'][1]['blob']
        blob.rename(root/'gap')
        try:
            events.append(expect('observe', 'MISSING_FRAME', '--run', 'sample', '--revision', 'HEAD',
                                 '--query', 'colonies', '--no-replay'))
            assert not blob.exists()
        finally:
            (root/'gap').rename(blob)
        new = cli(project, 'observe', '--run', 'sample', '--query', 'colonies', '--revision', 'HEAD',
                  '--pin', tag)
        assert new['frames'] == original['frames'] and new['values'] == [2, 1, 2]
        assert cli(project, 'check', '--revision', 'HEAD')['dynamics'] == check['dynamics']
        assert cli(project, 'restore', '--revision', 'R0', '--expect', tag)['revision'] == base
        assert cli(project, 'check', '--revision', 'HEAD') == check
        compared = cli(project, 'compare', 'original', tag)
        assert compared['prior_report_resolves'] and compared['new_counts'] == [2, 1, 2]
        events.append('restore')
        chain.append(events)
    print(json.dumps(dict(e03=chain, e04=candidates, pins=6), indent=2))
