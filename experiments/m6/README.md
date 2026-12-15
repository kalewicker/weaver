# M6 · Intent pilot

**Decision.** Keep the bounded grammar and manual review as the default. The tested local classifier failed to identify the requested edit. A host that prevents every bad publication can still leave every clear request unresolved.

The [protocol](protocol.md) and [request panel](e05.json) were committed at `f1a1502`. These are development cases. The grammar was written with access to them. The classifier used Ollama 0.6.8 locally with Qwen2.5 0.5B Q4_K_M, model digest `a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67`, temperature 0.3 and seeds 11, 29, 47. Each generation selected one of 19 fixed catalog entries. This tests this exact prompt, constrained decoder and model together. The result cannot isolate model size, label ordering, prompt wording or decoder behavior.

## E03 and E04

[Thirty scripted actions](e03-e04.json) exercised five repetitions of a six-action sequence. Each applied an observer edit, rejected stale approval, rejected a label edit and a physical change, detected a missing tick and restored the old head. The original and five revised pins still resolved. This is a rejection and recovery test. It leaves successful label and physical-rule editing open. Repetitions reused the seam case and do not represent independent tasks.

The grid, selector, short text command, raw JSON patch, manual CLI patch and scripted replay all produced the same candidate digest. The [Chrome session](../../workbench/browser.mjs) also selected the survey interpretation from the three-way ambiguity, checked the same digest and required a separate publish action.

## E05

| Request group | Grammar control | Live adapter after host checks |
| --- | ---: | ---: |
| Clear survey edits | 12/12 | 0/36 |
| Consequential ambiguities | 12/12 | 36/36 |
| Contradictions | 6/6 | 18/18 |
| Unsupported requests | 6/6 | 18/18 |

**Raw proposals.** The model returned `world-x-wrap` 99 times and `world-x-open` nine times across 108 generations. All 36 ambiguous attempts received a single wrong scope before host checks. All were syntactically valid. No repair attempt was needed. No raw choice met its task's intended response. The control covers explicitly enumerated forms. It does not establish general language understanding.

**After host checks.** All 36 clear live attempts asked unnecessary questions. The grammar forced all three interpretations on ambiguous prompts, preserved the trajectory constraint on contradictions, and enforced the language boundary on unsupported requests. There were zero silent guesses reaching staging, zero draft creations and zero publications in either condition. The last three rows measure deterministic safeguards. Each live prompt has three draws, so the denominator remains 36 distinct prompts across the panel. The run recorded 50,034 input tokens, 1,296 output tokens and 20,244 ms of aggregate adapter latency.

## E06

Twelve two-edit tasks combined three board sizes and four ordered axis pairs. Each started with both survey axes open. The complete sequences were outside E05, but the first step used only two distinct request phrasings. The 36 paired trials shared the raw proposals across a source-constant editor (A proxy), typed boundary editor (B) and Weaver (D), with a common exact review check. Every first proposal requested world wrapping. All 36 trials per arm stopped at the first check. All second steps were unstarted. The 36 shared calls used 16,440 input tokens and 432 output tokens.

**No editing-cost comparison is possible.** No pair reached the editor. The scripts do not measure active human effort, interactive coding assistance or unseen-family transfer. Keep the original 20% effort criterion unevaluated. A useful next experiment would separate proposal accuracy from edit execution by providing validated proposals to each editor on a fresh panel.

## Audit and reproduce

[Raw E05 rows](e05-results.jsonl) · [Raw E06 pairs](e06-results.jsonl) · [Summary](summary.json). The row logs include generated text, model settings, input and output hashes, token counts and timing. The scripts use only public fixtures. Use fresh paths to preserve the original logs.

```sh
python3 experiments/m6/summarize.py
python3 experiments/m6/e03_e04.py
# Optional local generation with the configured model installed
python3 experiments/m6/e05.py .cache/new-e05.jsonl
python3 experiments/m6/e06.py .cache/new-e06.jsonl
```

The recorded mode can replay one E05 JSONL row saved as a single JSON document. The host checks its base and request, recomputes the context digest and checks supplied output hashes. A digest detects a mismatch and does not certify origin.
