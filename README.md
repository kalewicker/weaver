# Weaver

Weaver is an experimental Common Lisp environment for changing the meaning of a measurement while keeping the original simulation and its evidence available.

The first example is a Life oscillator straddling a wrapping board. A survey originally treats the left and right ends of each row as neighbors. Change the survey to stop crossing that seam and the very same three frames tell two different stories.

| Tick | Live cells | Original colonies | Revised colonies |
| --- | ---: | ---: | ---: |
| 0 | 3 | 1 | 2 |
| 1 | 3 | 1 | 1 |
| 2 | 3 | 1 | 2 |

At tick zero, the link between (0,2) and (4,2) disappears. A component search verifies there is no remaining path between them. Applying the change to the motion boundary would instead kill the oscillator on its first step.

## Try it

Run from this checkout with SBCL and its bundled ASDF and SB-POSIX. Tested on macOS with SBCL 2.6.10 and Python 3.12.13. The test harness needs Python 3.10 or newer. SHA-256 uses CommonCrypto on macOS. The Linux path uses libcrypto.so and is unverified. For the scalar target and full tests, put a C++20 compiler named `c++` on PATH. Linux also needs OpenSSL development headers and libcrypto. Reference runs and offline analysis need only SBCL on macOS.

```sh
bin/test
# Use a fresh demo directory. The script restores R0 after publishing R1.
sh -e tests/journey.sh
bin/weaver compare demo original revised --first-difference
bin/weaver explain demo revised --tick 0
```

[The journey](tests/journey.sh) lists all commands and arguments. Every invocation starts a new process and emits JSON. Errors return a nonzero status with an error code and detail. The workbench uses simulation for explicit runs and labeled hypothetical physical comparisons. Set WEAVER_OFFLINE=1 to disable those commands as well. The E00 suite runs its own fixtures independently of the selected project.

Use [the example world](examples/seam/world.json), [request](examples/seam/request.json) and [patch](examples/seam/open-survey-x.json) as templates. The [operator definitions](domains/grid/README.md) describe the grid semantics. Observations cover exactly the requested retained ticks. An absent referenced frame fails with MISSING_FRAME. There is no automatic replay. Inspect the reported tick labels when using sparse retention.

## M4 · Local workbench

With Python 3.10+ and SBCL, initialize a fresh project and open the local URL printed by the server.

```sh
bin/weaver init demo --world examples/seam/world.json --tag R0
bin/weaver serve demo
```

If you already ran the CLI journey, skip initialization. Choose **New run** if the project is empty. Pin the counts, click a live cell at the left or right seam, and inspect the synchronized grids before publishing. The [workbench guide](workbench/README.md) covers pinning, restore, the four edit paths, two-editor conflicts and query syntax.

![Synchronized seam preview with a highlighted split and aligned observation table](workbench/preview.png)

With R0 and R1 available, run the same bounded query in the browser or from the CLI. Substitute the saved run name if needed.

```sh
bin/weaver query demo --run run-01 --expression examples/seam/edge-sensitivity.json
```

The seam example yields the first disagreement at tick zero and absolute differences of `[1,0,1]`.

## M3 · Disposable scalar target

Starting with the demo above, use fresh names for each new run and fresh directories for each transfer.

```sh
bin/weaver build demo --revision R0 --target scalar --recipe direct
bin/weaver run demo --revision R0 --request examples/seam/request.json --target scalar --name compiled
bin/weaver export demo --to portable
bin/weaver import restored --from portable
bin/weaver compare restored original revised
bin/weaver resume restored --run compiled --tick 2 --steps 38 --target scalar --recipe tables --name continued
bin/weaver verify restored --suite E02
bin/weaver verify restored --suite scalar-corpus
```

- **Build and run.** The emitter specializes the synchronous step for one board, motion boundary and rule. The default `direct` recipe computes coordinates in the loop. The `tables` recipe emits precomputed axis lookups. Both use an 18-entry transition table and two buffers. The generated source, executable and build metadata are disposable files under `cache/<build-key>/`. A build alone makes no correctness claim.
- **Check.** Every ordinary scalar run checks every cell at every tick against an SBCL trace before publishing, including unretained ticks. This costs an additional reference run. The CLI's `transition_calls` counts SBCL transitions. Worker steps are recorded separately in the run manifest. Worker microseconds include frame writes and hashing. These runs do not establish a speedup.
- **Resume.** A retained tick is the input state. Resume defaults to the source revision. An optional `--revision` must match the source dynamics. A new run records the parent run ID, initial tick and absolute snapshot labels. Its embedded request uses relative offsets. All resumed frames are retained through the new endpoint, which must be at most tick 128.
- **Transfer.** Export traverses the current head, history, tags, runs, proposals, checks and pins. It excludes caches, workers, temporary files and unreferenced objects. Import verifies the file hashes, version locks and reachable records, stages a sibling directory, rechecks the copy and renames it into place. The destination must not exist. Use trusted projects and bundles. Hashes do not establish authorship.
- **E02.** With at least one saved run, Weaver exports and imports into a separate clean directory per recipe. It replays every saved request, compares all generated states to SBCL, checks retained bytes and final digests against history, and resolves existing pins. A separate 40-step test on the head world checks both reference-to-scalar and scalar-to-reference continuation at tick 17. The source project stays unchanged. The JSON result includes the bundle ID, build, source and artifact hashes, comparison scope and pin count.
- **Scalar corpus.** Eight batches cover all 512 inputs under four boundaries for each recipe. These are one-step transition checks. E00 continues to check observer composition. M5 extends these checks to threaded CPU and Metal.

See the [worker protocol](targets/cpp/README.md) and [M3 integration tests](tests/m3.py). M4 is the workbench and bounded observation expressions.

## M6 · Ask which meaning changes

With the original seam run at R0, try **Text** in the workbench and enter “Stop wrapping the left and right edges.” The command line uses the same comparison. Use a new name for each investigation and draft.

```sh
bin/weaver propose demo --run run-01 --tick 0 --name edges --text "Stop wrapping the left and right edges."
bin/weaver alternatives demo --name edges
bin/weaver alternatives demo --name edges --choose survey --draft count-only --reason "Keep all saved cells"
bin/weaver preview demo --draft count-only --run run-01 --no-replay --no-build
# Only after reviewing the candidate
bin/weaver commit demo --draft count-only --expect R0 --tag SurveyOnly
```

| Interpretation | Colonies at tick 0 | Live cells at tick 1 | Available action |
| --- | ---: | ---: | --- |
| Survey only | 2 | 3 | Stage for review |
| Motion only | 1 | 0 | Hypothetical |
| Both | 2 | 0 | Hypothetical |

The host computes two-step reference forecasts from the selected retained tick. It never replaces the trajectory. It compares the original and proposed worlds and reports first differing counts or frame hashes. When the selected frame leaves pairs tied, it searches 3 × 3 masks by population and then mask order. A synthetic distinction is scoped to that tiny board. A search that exhausts all 512 masks leaves the question open. Offline mode skips physical forecasts. Publication still requires a fresh survey-only preview and a base check. Use `--choose decline --reason "…"` to close an investigation without staging.

The default parser accepts a bounded vocabulary, including `open survey x`, `wrap survey y` and the [pilot phrases](experiments/m6/e05.json). Unknown requests ask for clarification. The manual `--patch` path remains available. A text investigation can use `--recorded FILE` with a saved decision or `--model qwen2.5:0.5b --seed 11` with that model already installed in a local Ollama service. The live adapter sends the request, base digest, seven nodes, policy and catalog to loopback only. It defaults to port 11434, configurable with `WEAVER_OLLAMA_PORT`. No service or weights are required for normal operation. The browser uses the grammar. Model output selects a catalog entry and cannot supply executable code, override the base, authorize a physical change or publish. One malformed reply can be repaired once. Decisions, attempts and rationales are retained in portable projects. Treat bundles as private when requests are sensitive.

The [M6 pilot](experiments/m6/README.md) found **zero correct clear edits in 36 live attempts**. The host prevented wrong-scope actions. The live adapter remains experimental.

The [M6b model comparison](experiments/m6b/README.md) raised clear hits from 0/36 to 18/36 with Qwen2.5 3B under the original prompt. It still proposed edits on 46/72 requests that required clarification or refusal. The default remains the bounded grammar.

## M5 · Threaded CPU and Metal

The [M5 study](experiments/m5/README.md) records the hardware checks, full and sparse worker costs, cold probes and limits. All 12 ordered snapshot transfers passed on the tested M1 Pro. Four CPU participants performed well on the largest short jobs. Metal setup dominated this eight-step workload. Weaver leaves the target choice explicit.

Use an initialized project with a retained run. The threaded target accepts 1–64 participants and defaults to four. Metal requires macOS, an Objective-C++ compiler, Apple frameworks and access to a Metal device. An unavailable device returns `UNAVAILABLE_TARGET`. Building the host alone does not qualify GPU execution.

```sh
bin/weaver run demo --target threaded --workers 4 --revision R0 --request examples/seam/request.json --name parallel
bin/weaver resume demo --run parallel --tick 2 --steps 38 --target metal --name gpu-tail
bin/weaver verify demo --suite E01 --target threaded --workers 8
bin/weaver verify demo --suite E02 --target metal
```

E01 runs the frozen corpus and complete reference traces for both recipes. E02 checks the requested compiled target and SBCL on a clean import. Both suites default to scalar. The separate [qualification harness](experiments/m5/qualify.py) also checks transfers between compiled targets. Each ordinary compiled run still pays for independent SBCL verification. The routine test suite reports an unavailable GPU separately.

## Revision and evidence model

- The initial profile fixes seven node IDs and typed roles. Motion and survey boundaries have distinct IDs. Only edge-axis set-field patches are supported, and policy rejects any change to dynamics or population even when the patch omits preservation clauses.
- A proposal resolves its base tag to a revision. Preview requires an actual count difference on the selected run. Commit checks the expected head, recomputes the candidate and verdict under the writer lock, and compares the evidence digest. Restore selects an existing revision. Tags, runs and report pins survive.
- A run stores one unsigned byte per cell in row-major order. The initial state is tick zero. A report records its data revision, interpretation revision, run, observer analysis key, frame references and values. Comparison requires aligned runs and queries. Explain compares a pin against the run's data revision.
- Projects are trusted local directories. A single locked writer stages and syncs immutable objects before publishing refs/main.json by rename. The index holds the head and all named references. Failed writes can leave unreachable objects or temporary files. Hashes check integrity against the index. They do not authenticate the index.

### Encoding vector

The hash input is decimal ASCII tag length, a colon, ASCII tag, decimal payload byte length, a colon, then the payload. Tags are the storage directory names for persisted objects. JSON uses compact UTF-8, sorted keys, minimal integers, lowercase four-digit Unicode escapes for controls, and backslash escapes for quotes and backslashes. Nodes sort by ID and live coordinates by row then column. Frame blobs use raw bytes.

```python
from hashlib import sha256
frame = bytes((19456 >> i) & 1 for i in range(25))
assert sha256(b'5:blobs25:' + frame).hexdigest() == '8ba7d368060dc8fc955fe517a5e34102ac616cff7e4a3d11fda86a4a262a83d2'
```

## M2 design review

The offline edit passed for the fixed grid profile. The separate role closures were sufficient to distinguish a survey edit from an intervention. M3 added disposable scalar C++20 targets, verified transfer and continuation.

| Check | Evidence and scope |
| --- | --- |
| E00 | [Frozen oracle](evaluator/grid-3x3.bin) and [independent generator](evaluator/reference.py). All 2,048 rows and 8,192 crossed motion/survey checks passed. The crossed checks reuse the same inputs. |
| Trajectories | [Six complete-state comparisons](tests/trajectories.py) include birth on zero and rectangles through 127 × 65. |
| Observer edits | [Thirty reversals](tests/unit.lisp) checked against fresh graphs and known counts. This covers the observer subset of E03. |
| Publication | [Process tests](tests/integration.py) cover stale bases, disguised dynamics edits, missing and damaged blobs, commit revalidation and four interruptions around object and head renames. Power-loss durability has not been tested. |
| Offline CLI | [Clean reader](tests/offline.py) omits the transition and run sources. Both pins resolve after undo with three frame references, two blobs, zero transition calls and zero backend builds. |

The offline reader has no build capability. Preview rechecks saved reports and population directly, so this demonstrates preservation, without establishing a performance advantage. The current CLI returns failed evaluations as diagnostics and retains drafts. It does not yet maintain a durable failure ledger or support migration, branch merging or garbage collection.
