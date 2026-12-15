# Workbench

The browser is a view of a single trusted local project. Python serves the checked-in assets and invokes SBCL with a fixed project path and one JSON message on standard input. A request never supplies a shell command or source path. The server binds to 127.0.0.1, checks Host and Origin for writes and accepts compact JSON up to 1 MiB. Do not expose it on a network or use it on a shared, untrusted machine.

## Inspect the seam

1. Initialize the example and start the service using the commands in the [main README](../README.md). The default port is 8765. Pass `--port 0` to choose an available port.
2. Choose **New run** and save the prefilled oscillator. A new run on a selected frame starts a separate history at tick zero. Edit its coordinates and retention in the request if needed.
3. Pin the original counts. Click either highlighted end of the horizontal seam on the grid. The alternate survey groups the same cells into two colonies. Use the slider, chart or table to select retained ticks. The first differing tick highlights the disconnected endpoints. Expand a definition to inspect its roles and consumers.
4. The field selector, the exact text command `open survey x` and the equivalent JSON patch resolve to the same candidate digest. Other direct survey commands include `wrap survey x`, `open survey y` and `wrap survey y`. Preview requires a count difference. Publishing reruns validation against the checked candidate under the project lock.
5. Publish R1, pin the revised counts, then restore R0. Compare both pins. Evaluate the prefilled **Query lab** expression. R1 remains available after restore.
6. Open a second editor to test conflicts. Revision events trigger a refresh. Field and text previews are checked against the new head. No-op changes are invalidated. Raw patches with stale bases require resubmission. No revision is automatically published.

For ambiguous text, try “Stop wrapping the left and right edges.” Inspect the survey, world and combined interpretations. Forecast offsets start at the selected retained tick. Only a survey edit with a measured count difference can advance to preview. Choose it with a rationale or decline. A stale choice requires a new investigation. The [intent guide](../README.md#m6--ask-which-meaning-changes) also covers recorded and local-model CLI use.

The browser saves the selected run, frame, panel, tab, component-color preference and notebook in local storage per origin and project ID. Reports and revisions stay in the project. Drafts remain in project history when dismissed. Notebook text stays outside the evidence archive.

## Query expressions

Use `bin/weaver query PROJECT --run NAME --expression FILE` or the Query lab. The [edge sensitivity example](../examples/seam/edge-sensitivity.json) uses two immutable observation closures over one selected run. Every series has the same retained ticks. Results carry the run ID, tick labels, resolved revision IDs, observer keys, dependencies, effect and evaluation step count.

A schema 1 query declares an exact `reads` list of `REVISION/OBSERVER` strings and a tagged `body`. All operator arguments are named JSON fields. No code is read as Lisp. The checker traverses both conditional branches before evaluating the chosen branch.

| Tag in op | Fields | Result |
| --- | --- | --- |
| const | value | Boolean or natural through 1,000,000 |
| ref | id | Lexically bound value |
| let | id, value, body | Body with one nonrecursive binding |
| observe-series/1 | revision, query | Retained counts for colonies or population |
| pair/1 | left, right | Two non-pair results |
| first-difference/1 | left, right | First unequal tick and counts, otherwise null |
| map-aligned/1 | left, right, a, b, body | Series of natural results, binding a and b to aligned counts |
| absolute-difference/1 | left, right | Natural |
| greater/1 | left, right | Boolean |
| if/1 | test, then, else | One of two identically typed branches |
| sum/1 | series | Natural |

The evaluator bounds syntax to 128 terms and depth 16, distinct observation reads to eight, series to 129 ticks, execution to 20,000 expression visits and wall time to five seconds. Fixed grid limits also apply. This is a small read-only evaluator. It has no general recursion, automatic meaning inference, intervention painter or inverse search.

## Development

The app runs from checked-in JavaScript. To change the TypeScript or run the additional browser test, use Node 22, npm and an installed Google Chrome.

```sh
cd workbench
npm ci
npm run build
npm test
```

The [browser session](browser.mjs) uses a disposable project and temporary Chrome profile. The repository's `bin/test` separately covers the HTTP protocol, concurrent duplicate submissions, stale commits and expression validation without needing Node or Chrome.
