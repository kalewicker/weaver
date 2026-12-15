"""Protocol, CLI and evaluator checks without browser or npm dependencies."""
import concurrent.futures
import json
from pathlib import Path
import subprocess
import tempfile
import urllib.request
import urllib.error


def cli(command, *args):
    return json.loads(subprocess.check_output(['bin/weaver', command, project, *args]))


def api(action, error=None, **args):
    body = json.dumps(dict(action=action, **args)).encode()
    req = urllib.request.Request(url+'/api', body, {'Origin': url, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            data = json.load(response)
    except urllib.error.HTTPError as failure:
        assert failure.code == 409, failure
        data = json.load(failure)
    assert data.get('error') == error, data
    return data


def expression(body, reads=None, error=None):
    doc = dict(schema=1, reads=reads or [], body=body)
    return api('query', error=error, expression=doc, run='sample')


def const(value):
    return dict(op='const', value=value)


with tempfile.TemporaryDirectory() as tmp:
    project = Path(tmp) / 'project'
    base = cli('init', '--world', 'examples/seam/world.json', '--tag', 'R0')['revision']
    server = subprocess.Popen(['bin/weaver', 'serve', project, '--port', '0'], stdout=subprocess.PIPE)
    try:
        url = json.loads(server.stdout.readline())['url']
        assert api('state')['head'] == base
        run = dict(name='sample', id='run-request', base=base,
                   request=json.loads(Path('examples/seam/request.json').read_text()))
        with concurrent.futures.ThreadPoolExecutor(2) as workers:
            first, second = workers.map(lambda _: api('run', **run), range(2))
        assert first['run'] == second['run'] and first['id'] == second['id']
        api('run', error='REQUEST_CONFLICT', **(run | dict(name='another')))
        state = api('state', run='sample')
        assert state['colonies'] == [1, 1, 1] and len(state['cells']) == 3
        candidates = set()
        patch = json.loads(Path('examples/seam/open-survey-x.json').read_text())
        for method in ('text', 'field', 'seam', 'patch'):
            check = api('preview', method=method, patch=patch, axis='x', value='open',
                        text='open survey x', base=base, name=method, id=method, run='sample')
            assert check['transition_calls'] == check['backend_builds'] == 0
            candidates.add(check['impact']['candidate'])
        assert len(candidates) == 1
        assert api('state', run='sample', draft='field')['candidate'][0][14] == 2
        commit = dict(id='publish', base=base, draft='field', name='R1', run='sample',
                      candidate=candidates.pop())
        new = api('commit', **commit)
        assert api('commit', **commit)['revision'] == new['revision']
        api('commit', error='STALE_BASE', **(commit | dict(id='stale', draft='text')))
        result = cli('query', '--run', 'sample', '--expression', 'examples/seam/edge-sensitivity.json')
        assert result['value'] == [dict(tick=0, old=1, new=2), [1, 0, 1]]
        assert result['reads']['R1/colonies']['revision'] == new['revision']
        assert result['transition_calls'] == 0
        conditional = {'op': 'if/1', 'test': dict(op='greater/1', left=const(2), right=const(1)),
                       'then': const(4), 'else': dict(op='sum/1', series={'op': 'observe-series/1',
                                                                         'revision': 'R1', 'query': 'colonies'})}
        expression(conditional, error='UNDECLARED_READ')
        assert expression(conditional, ['R1/colonies'])['value'] == 4
        conditional['test'] = const(False)
        assert expression(conditional, ['R1/colonies'])['value'] == 5
        conditional['test'] = const(1)
        expression(conditional, ['R1/colonies'], 'TYPE_ERROR')
        expression(dict(op='let', id='x', value=dict(op='ref', id='x'), body=const(1)), error='INVALID_BINDING')
        expression(dict(op='eval'), error='UNSUPPORTED_OPERATOR')
        tree = const(1)
        for i in range(17):
            tree = dict(op='let', id='v'+str(i), value=const(i), body=tree)
        expression(tree, error='BUDGET_EXCEEDED')
        print('PASS workbench protocol, duplicate requests, stale editor, edit equivalence and bounded queries')
    finally:
        server.terminate()
        server.wait(timeout=5)
