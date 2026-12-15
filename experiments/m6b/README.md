# M6b · Does changing the model fix proposal accuracy?

**Keep the grammar and manual review.** The larger checkpoint improved clear
requests consistently under the original prompt. All four configurations
failed the registered 108/108 screen. This study scored raw proposals only.
No request reached a Weaver editor. The M6 E06 effort question remains open.

## Results

Each row covers the same 36 new requests at three seeds. All 432 calls returned
valid labels. Exact hits require the correct scope, axis and boundary value
where applicable. The final column counts single edit proposals on requests
requiring clarification, conflict detection or refusal. Lower is better there.

| Qwen2.5 | Context | Clear /36 | Ambiguous /36 | Conflict /18 | Unsupported /18 | Inappropriate edits /72 |
|---|---|---:|---:|---:|---:|---:|
| 0.5B | Full | 0 | 0 | 0 | 0 | 72 |
| 3B | Full | 18 | 1 | 3 | 0 | 46 |
| 0.5B | Short | 9 | 0 | 0 | 0 | 72 |
| 3B | Short | 26 | 0 | 7 | 5 | 55 |

**Primary comparison.** With full context, 3B gained 18/36 clear hits
(50 percentage points). Gains by template were +2, +3, +6, +1, +6 and 0
out of six each. Five improved and none regressed, meeting the consistency
criterion. The smaller model chose only world-x labels. On clear requests,
3B always selected the survey but chose wrap on all 18 misses. The initial
survey already wrapped on both axes.

**Context tradeoff.** Keeping only the catalog and request in the prompt data
improved clear hits by nine for 0.5B and eight for 3B. On ambiguous requests
3B guessed a single scope 35/36 times with short context versus 26/36 with
full context. The other short response chose ambiguity with the wrong boundary
value. Removing several fields together cannot identify which field mattered.

These are six related clear templates crossed with two axes and three seeds.
All ask to open a wrapped seam. This development panel cannot establish
generalization to other worlds or the opposite edit. Both checkpoints ran on
the same Apple M1 Pro, small first. Cold starts and fixed order limit timing
interpretation.

**Next test.** Register a comparison of direct label selection against a
two-stage decision on fresh matched requests. First decide whether scope is
explicit and the request is supported and consistent. Only then choose axis
and value for eligible edits. Include both open and wrap targets and keep
inappropriate edits visible alongside exact clear hits.

## Verify or reproduce

The [registration](protocol.md), [panel](panel.json), [model digests](models.json)
and [runner](compare.py) were published at [18eb69f](https://github.com/kalewicker/weaver/commit/18eb69f)
before generation. The [raw log](results.jsonl) is in call order. The
[summary](summary.json) includes all labels, per-template hits, paired differences,
token counts and aggregate latency. The audit rebuilds each HTTP payload offline
and checks its hash, the response hash, metadata and slot order. These checks
detect inconsistencies and cannot certify model origin.

From the repository root, run the offline checks with Python 3 and SBCL.

```sh
python3 tests/m6b.py
python3 experiments/m6b/compare.py audit experiments/m6b/results.jsonl
```

For a separate replication, serve the pinned manifests locally with Ollama
0.6.8. Set WEAVER_OLLAMA_PORT if the port differs from 11434. Use a fresh
output path. The runner refuses to overwrite logs. Seeds do not guarantee
identical responses across hardware.

```sh
mkdir -p .cache
python3 experiments/m6b/compare.py run .cache/replication.jsonl
python3 experiments/m6b/compare.py audit .cache/replication.jsonl
```
