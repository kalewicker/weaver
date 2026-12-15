"""Check the fixed denominators and regenerate per-cell timing summaries."""
from collections import defaultdict
import csv
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from statistics import median

root = Path(__file__).resolve().parent
machine = json.loads((root/'machine.json').read_text())
assert 'failure' not in machine
assert machine['protocol'] == sha256((root/'protocol.md').read_bytes()).hexdigest()
sizes = [64, 256, 1024]
targets = [('scalar', 0), ('threaded', 1), ('threaded', 2), ('threaded', 4), ('threaded', 8), ('metal', 0)]
conditions = list(product(sizes, (26, 90, 166), ('full', 'sparse')))
rows = defaultdict(dict)
cold = {}
population = {}
order = defaultdict(list)
for line in (root/'samples.jsonl').read_text().splitlines():
    row = json.loads(line)
    condition = row['size'], row['threshold'], row['retention']
    target = row['target'], row['workers']
    r = row['round']
    assert row['population'] == population.setdefault(condition, row['population'])
    assert row['wall'] == sum(row[m] for m in ('setup', 'input', 'compute', 'snapshot', 'overhead'))
    assert row['total'] >= row['wall'] + row['verify'] + row['observe']
    if r == -1:
        assert condition[1:] == (26, 'full') and (condition[0], target) not in cold
        cold[condition[0], target] = row['wall']
    else:
        assert r not in rows[condition, target]
        rows[condition, target][r] = row
        order[condition, r].append(target)
assert set(cold) == set(product(sizes, [targets[0], targets[1], targets[-1]]))
assert set(rows) == set(product(conditions, targets))
for condition in conditions:
    n, density, retention = condition
    full = population[n, density, 'full']
    assert len(full) == 9 and population[n, density, 'sparse'] == [full[0], full[-1]]
    for r in range(9):
        sequence = targets[r%6:]+targets[:r%6]
        assert order[condition, r] == (sequence[::-1] if r % 2 else sequence)

summary = []
metrics = ('wall', 'compute', 'setup', 'input', 'snapshot', 'overhead', 'verify', 'observe', 'total', 'rss')
for (n, density, retention), (target, count) in product(conditions, targets):
    group = rows[(n, density, retention), (target, count)]
    assert set(group) == set(range(9))
    stats = dict(side=n, threshold=density, retention=retention, target=target, workers=count,
                 initial_live=group[0]['population'][0], measured=7)
    for metric in metrics:
        values = [group[r][metric] for r in range(2, 9)]
        for fn in (min, median, max):
            suffix = 'bytes' if metric == 'rss' else 'ns'
            stats[f'{metric}_{fn.__name__}_{suffix}'] = fn(values)
    summary.append(stats)
with (root/'summary.csv').open('w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=list(summary[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(summary)
for i, condition in enumerate(conditions):
    block = summary[6*i:6*(i+1)]
    print(*condition, '|', *(f"{s['wall_median_ns']/1e6:.2f}" for s in block),
          '|', *(f"{s['compute_median_ns']/1e6:.3f}" for s in block))
for b in machine['builds']:
    target = (b['target'], int(b['target'] == 'threaded'))
    print(b['size'], b['target'], round(b['build_ns']/1e6, 2), round(cold[b['size'],target]/1e6, 2))
