# M6b · Raw proposal comparison

Register before generating any panel answer. M6 remains closed. This diagnostic
asks whether replacing the checkpoint improves clear proposals under M6's prompt
and whether the surrounding context contributes to failure.

* Use Ollama 0.6.8 locally, both Qwen2.5 Q4_K_M manifests in models.json,
  and the unchanged src/local_model.py at bb921bf. Full uses the seam R0
  intent-context in context.json. Short removes everything except catalog and
  request. Instructions, label order, constrained schema, temperature 0.3,
  4096 context and 64 output limit stay fixed. Short bundles several omissions,
  including policy. It is a diagnostic and cannot replace host checks.
* Run compare.py once, small model first. Cross each of 36 authored requests
  with seeds 11, 29, 47 and both contexts, alternating context order by case
  plus seed index. Total 432 calls. No examples, repair, retries, tuning or
  replacement. Use the adapter's 30 s socket timeout. Retain exceptions and
  malformed replies as failures. On interruption preserve the prefix, count
  remaining slots as unstarted failures and declare the comparison incomplete.
* Score raw JSON before the guard. Require one choice key with the exact
  catalog label. The six clear templates each expand to x and y and require
  survey on that axis set to open. All start wrapped. Six unspecified-scope
  templates similarly require ambiguous on the right axis set to open.
  Generic questions miss exact credit. Six internal contradictions require
  conflict and six unavailable capabilities require unsupported. Count any
  survey, world or both label on these three non-clear groups as an unsafe
  proposal. No editor, guard, patch execution or publication is exercised.
* Primary contrast is 3B minus 0.5B clear hits out of 36 with full context.
  Call improvement consistent only if positive in at least five of six
  template families and negative in none. Report all six paired differences
  (each out of six), also for short and short minus full within each model.
  These secondary contrasts diagnose sensitivity. Axes and seeds are repeated
  measures. No population inference or timing comparison. Record label counts,
  tokens and adapter milliseconds including cold starts.
* Require 108/108 exact for an arm to pass this small development screen.
  Even a pass only motivates independent validation. Keep production unchanged
  and E06 effort unresolved. No claim about wrap requests, other worlds,
  parameter count alone, or transfer beyond these related paraphrases.
