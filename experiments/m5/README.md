# M5 · Backends on one Apple M1 Pro

**Decision.** Keep target selection explicit. For short, large jobs on this machine, four CPU participants were a good starting point. Metal had the shortest compute interval on all six 1024² cases but the longest worker wall time in every measured case. A persistent Metal pipeline is worth testing before any kernel optimization. These observations do not establish a crossover for longer runs.

## Correctness

The [qualification record](qualification.json) contains E01 and E02 results. All assertions passed on macOS 15.8.3 with Apple Clang 17. The GPU checks ran with actual Metal access. A sandbox that hid the GPU first produced exit 3 during development. That invocation supplied no GPU evidence.

- E01 checked the same 2,048 one-step cases per recipe for scalar, threaded (1, 2, 4, 8) and Metal. Both the direct and axis-table recipes agreed with the frozen oracle. These are repeated conditions on common inputs. Each configuration also agreed byte for byte with SBCL through 17 steps on 7 × 5, 128 on 31 × 33, 41 on 127 × 65 and four on an initially empty 5 × 3 board with birth on zero. The small cases exercise extra workers and partial GPU threadgroups.
- E02 imported a cache-free copy of the seam project for each recipe and target (threaded with four participants). It rebuilt, replayed the saved run, resolved two report pins and checked each direction against the reference at a 17 + 23 split.
- In a separate test, a glider on 31 × 33 had 41 distinct reference frames. All four engines saved 17-step prefixes. After export and import, every one of the 12 ordered pairs matched the reference at all ticks 17 through 40. The routine regression test also deliberately drops the last row and checks rejection at the first differing byte.

## Timing

[Protocol](protocol.md) and qualification were committed at `1b9d996` before timing. All 108 cells completed with two warmups and seven measured rounds each. The [981 raw records](samples.jsonl) include 216 warmups and nine cold probes. All requested bytes matched the separate Python bitset oracle. The [per-cell CSV](summary.csv) reports medians and ranges for all phases. The [machine record](machine.json) includes compilation, device and power information. AC power was reported before and after, with no thermal warning recorded at either check. There is no continuous temperature trace.

### Eight steps on 1024², 35% nominal live density

Worker elapsed time in milliseconds, median [min–max] across seven runs. Full saves nine frames. Sparse saves the input and final frame. Compute includes synchronization. The sparse results apply to the standalone worker protocol. Normal CLI runs always check the entire trajectory.

| Target | Full worker | Sparse worker | Full compute median | Sparse compute median |
| --- | ---: | ---: | ---: | ---: |
| Scalar | 24.05 [23.77–24.59] | 19.57 [18.54–20.37] | 12.44 | 12.41 |
| Threaded 1 | 29.80 [29.51–31.10] | 24.71 [24.61–25.14] | 18.40 | 18.29 |
| Threaded 2 | 23.32 [22.31–24.65] | 17.59 [16.54–18.46] | 11.69 | 10.92 |
| Threaded 4 | 19.71 [19.26–22.13] | 13.17 [12.97–14.71] | 7.97 | 6.43 |
| Threaded 8 | 19.68 [19.50–21.98] | 13.97 [13.41–15.03] | 7.51 | 6.78 |
| Metal | 83.36 [70.53–89.38] | 80.02 [64.83–84.14] | 5.33 | 5.33 |

Metal setup took a median 63.82 ms in the full case. Each process creates its device, compiles or loads the shader, creates its pipeline and allocates shared buffers. These times include any system-level caching. The four- and eight-participant full-history ranges overlap substantially. At 64² full retention and this density, scalar took 3.73 ms and four participants took 4.45 ms. At 256² they took 5.01 and 4.99 ms. A single target ranking would obscure this size dependence.

### Cold probes

Each entry is build wall / first process wall in milliseconds, one probe per binary at the lowest density, full history. Build includes SBCL launch, emission and compilation. These are fresh project caches, with no attempt to clear OS caches.

| Side | Scalar | Threaded 1 | Metal |
| --- | ---: | ---: | ---: |
| 64 | 1177 / 290 | 1021 / 132 | 1257 / 250 |
| 256 | 845 / 152 | 943 / 118 | 1098 / 257 |
| 1024 | 830 / 180 | 906 / 157 | 1128 / 269 |

### Scope and reproduction

The primary wall interval spans spawn through child exit. It excludes host staging, verification, observation, SBCL reference evaluation and project publication. The CSV total adds staging, host verification and population observation. The residual overhead includes launch and teardown. RSS is the macOS wait4 process high-water mark, without separate GPU memory accounting. Each density used one deterministic input per size. Repetitions measure system variability. They are not independent worlds or hardware replicates.

Run from a fresh checkout with GPU access. Use a separate output directory for new evidence. The timing script refuses to overwrite its raw log. Regenerate the checked-in summary alone with `python3 experiments/m5/summarize.py`.

```sh
mkdir -p .cache/m5-study
cp experiments/m5/*.py experiments/m5/protocol.md .cache/m5-study/
python3 .cache/m5-study/qualify.py .cache/m5-study/qualification.json
python3 .cache/m5-study/benchmark.py
python3 .cache/m5-study/summarize.py
```
