# Binary grid v1

Every operator needs a short written definition, a type signature, a read set, an effect class, a version and independently reviewable tests.

| Operation | Signature | Definition |
|---|---|---|
| `bs-step/1` | Grid × Edge × Rule → Grid | For each location, count the eight surrounding live cells in the old grid. Use `born` for a dead center and `survive` for a live center. Write a fresh grid. |
| `components4/1` | Grid × Edge → Natural | Count connected components of live cells using the four orthogonal moves. The empty grid has zero components. |
| `live-count/1` | Grid → Natural | Sum all bytes in a validated binary frame. |
| `observe-series/1` | Run × Observer × Ticks → Series | Apply one pinned observer independently to each requested frame. Return ordered tick and value pairs. |
| `first-difference/1` | Series × Series → Optional Witness | Align by run, tick and output type. Return the earliest unequal pair or an explicit equal result for the tested scope. Reject unaligned series. |

In v1 accept widths and heights from 3 through a configured resource bound. This removes ambiguity about repeated neighbors in a wrapped 1 × 1 or 2 × 2 world. `wrap` applies mathematical modulo to that coordinate. `open` discards a neighbor outside that axis, equivalent to a dead exterior for the birth and survival rule. Test each axis separately. There is no randomness, implicit wall clock, mutation of a previous frame or observer feedback into a transition.

A colony is a connected component **within a frame**. It has no identity through time until someone defines a correspondence rule for splits, merges and motion. If asked "which colony survived?", Weaver must report the missing definition. Inventing one silently would pollute the research.

All operators are pure and read only their listed arguments. The CLI limits each axis to 256 and the horizon to 128.
