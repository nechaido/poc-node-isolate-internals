# Errata to `protocol.md` (recorded after the campaign of 2026-12-14)

The protocol is kept as registered. The following descriptions in it are inexact.

1. Line 22 says that the prototype-based wrappers of `07-prototype` are "never imported".
   `07-prototype/internal.js` requires `boundary.js`, which constructs the wrappers during
   loading. The measured operation uses only the native internal bindings, so the wrappers
   are not evaluated; the load cost of `07-prototype` includes their construction.
2. `08-module-copy` differs from `08-module-c` in the form of the operation
   (`Array.from(array).reduce(...)` instead of `Array.prototype.reduce.call(array, ...)`):
   both the copy and the invocation form change. The contrast does not isolate the cost of copying.

`summary/original-rerun-84566e7.txt` and `summary/original-rerun-659a301.txt` are single runs
of the unmodified original `benchmark/benchmark.js` at those commits, outside the campaign.

## Provenance

The run files record the revision `37d26d5`, the commit at which the campaign was measured.
The work was published afterwards as one commit, so that identifier does not appear in the
public history. The protocol, the harness and the schemes in this commit are the files of
that revision, unchanged; the runs, the summaries, the analysis scripts and this file were
added after the measurement.
