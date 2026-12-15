"""Local and recorded intent tests. No model, server or network required."""
import json
from pathlib import Path
import subprocess
import tempfile

TEXT = 'Stop wrapping the left and right edges.'


def call(command, *args, error=None):
    proc = subprocess.run(['bin/weaver', command, project, *args], text=True, capture_output=True, timeout=15)
    data = json.loads(proc.stdout)
    assert data.get('error') == error and proc.returncode == int(bool(error)), data
    return data


def ask(name, text=TEXT, *args, **kwargs):
    return call('propose', '--text', text, '--run', 'sample', '--name', name, *args, **kwargs)


def choose(name, option, draft, **kwargs):
    return call('alternatives', '--name', name, '--choose', option, '--draft', draft,
                '--reason', 'test scope', **kwargs)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    project = root/'project'
    base = call('init', '--world', 'examples/seam/world.json', '--tag', 'R0')['revision']
    call('run', '--name', 'sample', '--request', 'examples/seam/request.json',
         '--target', 'reference', '--revision', 'R0')
    first = ask('seam')
    assert first['response']['kind'] == 'alternatives' and first['status'] == 'pending'
    options = first['response']['options']
    assert [(o['forecast']['colonies'][0], o['forecast']['population'][1]) for o in options] == [
        (2, 3), (1, 0), (2, 0)]
    assert [o['status'] for o in options] == ['reviewable', 'hypothetical', 'hypothetical']
    assert len(first['response']['evidence']['differences']) == 6
    assert first['transition_calls'] == 8 and first['backend_builds'] == 0
    assert call('check', '--revision', 'HEAD')['revision'] == base
    for option in ['world', 'both']:
        choose('seam', option, 'blocked', error='PRESERVATION_FAILED')
    call('preview', '--draft', 'seam', '--run', 'sample', error='MISSING_EVIDENCE')
    synthetic = ask('vertical', 'Open the vertical seam.')['response']['evidence']['search']
    assert synthetic['mask'] == 67 and synthetic['tested'] == 67 and len(synthetic['differences']) == 6
    assert ask('unknown', 'Wrap something')['response']['kind'] == 'question'
    assert choose('unknown', 'decline', 'unused')['status'] == 'declined'
    assert ask('contradiction', 'Keep all three frames and change the tick one population to zero.')[
        'response']['conflict']['population'] == 3
    assert ask('unsupported', 'Reverse time for this run.')['response']['kind'] == 'unsupported'
    path = root/'capture.json'
    clear = 'Open survey x'

    def replay(name, answers, revision=base, **kwargs):
        path.write_text(json.dumps(dict(request=clear, base=revision, attempts=[dict(raw=s) for s in answers])))
        return ask(name, clear, '--recorded', path, **kwargs)

    good = '{"choice":"survey-x-open"}'
    replay('old', [good], 'R0', error='INVALID_RECORDING')
    malformed = replay('invalid', ['not JSON', '{"choice":"survey-x-open","commit":true}'])
    assert malformed['response']['kind'] == 'error'
    wrong = replay('wrong', ['{"choice":"world-x-open"}'])
    assert wrong['response']['kind'] == 'question' and wrong['classifier'] != wrong['selected']
    fixed = replay('fixed', ['{"choice":"a","choice":"b"}', good])
    assert len(fixed['attempts']) == 2 and fixed['transition_calls'] == 0
    chosen = choose('seam', 'survey', 'approved')
    assert chosen['status'] == 'staged'
    choose('seam', 'survey', 'again', error='ALREADY_DECIDED')
    preview = call('preview', '--draft', 'approved', '--run', 'sample')
    assert preview['impact']['candidate'] == fixed['response']['options'][0]['candidate']
    assert preview['transition_calls'] == 0
    call('commit', '--draft', 'approved', '--expect', 'R0', '--tag', 'R1')
    choose('fixed', 'survey', 'again', error='STALE_BASE')
    call('export', '--to', root/'bundle')
    project = root/'imported'
    call('import', '--from', root/'bundle')
    record = call('alternatives', '--name', 'seam')
    assert record['status'] == 'published' and record['revision'] == call('check', '--revision', 'R1')['revision']
    assert record['disposition']['reason'] == 'test scope' and record['response'] == first['response']
    assert call('alternatives', '--name', 'invalid')['attempts'] == malformed['attempts']
    print('PASS three futures, tiny search, preservation, schema repair, stale base, imported decisions')
