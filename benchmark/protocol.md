# Measurement protocol of the revision (registered 2026-12-14)

This file is committed before any scheme is measured with the new harness.
It fixes what is run, what counts as a pass, how a scheme is selected and
which comparisons are reported. Amendments are allowed, with a dated reason
at the end of this file, until the first full assertion run starts. After
that run the scheme code is frozen: a later fix is a new named variant
(`…-c2`) reported beside the frozen one, never a replacement.

Baseline of the comparison: commit `84566e7` (the code the submitted paper
measured). Its `benchmark.js`, `results.json` and `summary.md` are kept
unchanged as historical data. The new harness is `benchmark/run.js`, the
userland-side probes are `benchmark/probes.js`.

## 1. Registered set

Keys are exact directory names.

| Role | Key | Note |
|---|---|---|
| Reference R0 (control) | `01-baseline` | unprotected; must fail every vector |
| Reference R1 | `07-prototype` | as run: native bindings on the internal side in `.call` form; its prototype-based wrappers are never imported and are **not evaluated** |
| Candidate | `02-context` | as designed |
| Candidate | `03-context-fixed-c` | completed, section 2 |
| Candidate | `04-primordials-c` | completed, section 2 |
| Candidate | `05-extends` | as designed |
| Candidate | `06-forward` | as designed |
| Candidate | `08-module-c` | completed, section 2 |
| Candidate | `09-proto-c` | completed, section 2 |

Candidate order for exact ties: as listed. References are never candidates.

Timing only, outside selection and outside the comparison family:

- historical originals `03-context-fixed`, `04-primordials`, `09-proto`
  (old-versus-completed medians);
- 08 attribution: `08-module-copy` (file-name classification, original
  `Array.from(array).reduce` workload), `08-module-c-ng` and
  `08-module-copy-ng` (the same two workloads without replacing the global
  constructors) — a two-factor table copy × globals;
- await-path attribution: `05-extends-np` (05 returning a native promise),
  `02-context-up` (02 returning a promise of the userland realm).

The original `08-module` is not re-run: it classifies modules by the
substring `internal` in the full path, so its binding sets depend on the
checkout directory.

## 2. Completions (made before the pilot, from source review)

Each candidate is tested as the mechanism the paper describes. Where the
submitted code captured less than the description, the scheme was completed
first. The timed operation `sumNumbers` keeps its form in every scheme.

- **`03-context-fixed-c`.** The context exposes `Error` in addition to
  `Promise`, `Array`, `Object`. `Promise.resolve`, `Array.from` (both bound to
  their userland constructors) and `Error` are captured at context creation,
  before userland code runs; `internal.js` holds them in constants instead of
  reading `userland.Promise.resolve` on each call. Internal chains run on
  main-realm promises; only the last link is adapted to a userland-realm
  promise. Arrays leave through the captured `Array.from`; errors are
  re-created through the captured `Error` with message, cause, own
  enumerable properties (`code`), name and stack.
- **`04-primordials-c`.** Adds captured `Promise.prototype.then` and
  `Promise.reject`; `Promise`, `Object`, `Error` are captured in constants and
  used as receivers; `chain()` uses the captured `then`.
- **`09-proto-c`** (variant B). `boundary.js` is unchanged. Internal chains
  apply the copied `then` of the private prototype with `.call` to native
  promises; the public boundary returns native promises.
- **`08-module-c`.** Module classification is
  `path.basename(filename) === 'internal.js'`; the hook records which binding
  set each module received and the harness stores it as `bindingSet`. The
  workload is `Array.prototype.reduce.call(array, …)` through the injected
  binding, as in the other schemes (the original copied the input with
  `Array.from` on every call). No methods are captured: the mechanism is
  binding injection only.
- `02-context`, `05-extends`, `06-forward` are **not** completed; their
  behaviour under the vectors is a property of the design. `02` completed
  with boundary adaptation would be `03`.

Scenario functions are added to every `internal.js`, written with the same
bindings and call forms as that scheme's `sumNumbers`: `getNumbers()` (a
promise of an array literal), `chain(x)` (two consecutive `then` steps,
result `(x + 1) * 2`), `fail()` (rejection with an `Error` carrying
`message`, `code`, `cause`), `readTimeout(options)` (`options.timeout`, default
1000 when `undefined`), `readDefaultTimeout()` (the same on an object
allocated inside internals), `inspect()` (`'custom5' in` an internal array
literal and an internal promise). `readTimeout` is identical in all schemes:
own-property discipline is not part of any scheme under test.

## 3. Vectors

One disposable process per (scheme, vector). The probes are evaluated as a
userland module of the scheme (the vm context for 02/03, the injected
userland bindings for 08, the main realm otherwise). A flag marks the
synchronous part of every internal call; replacements count their calls per
phase. A vector passes (1) only if the observed result is correct **and** the
internal-phase count is 0. An exception counts as a failure.

| Vector | Pollution applied in userland | Observed | Expected |
|---|---|---|---|
| V1 | `Array.prototype.reduce` replaced through the userland `Array` binding (returns −1) | `sumNumbers([1, 2, 3])`, array literal in userland | `total === 6` |
| V2 | the same through `Object.getPrototypeOf([])` | as V1 | as V1 |
| V3 | `Promise.prototype.then` replaced through the userland `Promise` binding; calls made in the internal phase get a 20 ms delayed continuation | `chain(1)`, with a `setTimeout(0)` marker queued after the call | value 4, settled before the marker |
| V3b | the same through `Object.getPrototypeOf((async () => {})())` | as V3 | as V3 |
| V3c | static `Promise.resolve` replaced through the binding (resolves with `{ total: -1 }`) | `sumNumbers([1, 2, 3])` | `total === 6` |
| V4a | counting getter `timeout` on `Object.getPrototypeOf({})` | `readTimeout({})`, object allocated in userland | 1000 |
| V4b | as V4a | `readDefaultTimeout()`, object allocated in internals | 1000 |
| V5 | data property `custom5` on `Object.getPrototypeOf([])` and on the prototype of an async-function promise | `inspect()` | both `false` |

For 04–07 and 09 the userland binding is the native global, so V1 ≡ V2 and
V3 ≡ V3b by construction. The control `01-baseline` must fail all eight;
otherwise the run is invalid. Probes are never adjusted to make a scheme
pass.

Scope: the vectors model accidental mutation by ordinary userland code.
Replacement of `Function.prototype.call`/`bind`, of `Symbol.iterator`
protocols, and deliberate realm escape through leaked function objects are
not registered vectors.

## 4. Public checks (clean userland, own process)

- **Identity** per value type (array from `getNumbers()`, the promise
  returned by `getNumbers()`, the error from `fail()`), `X` being the
  userland binding: 2 = `X.prototype.isPrototypeOf(value)`; 1 = `value
  instanceof X` otherwise; 0 = neither. `c` = minimum over the three.
  Recorded separately: direct prototype equality, `Promise.resolve(p) === p`.
- **chaining** = 1 iff `then`, `catch`, `finally` and `await` on returned
  promises give the right values, the derived promises are `instanceof` the
  userland `Promise`, and everything settles before a `setTimeout(0)` marker.
- **errorFields** = 1 iff the error has `name === 'Error'`, the message, a
  stack string containing the message, `code` and a `cause` with its message.
- **patchable** `p` (own process): `Array.prototype.custom` set through the
  userland binding is visible on the array returned by `getNumbers()`;
  visibility on a userland literal is recorded as `patchableLiteral`.

## 5. Predicates, profiles, selection

`r_m = min(V1, V2, V3, V3b, V3c)`; `r_i = min(V4a, V4b, V5)`. A missing value
counts as not satisfied.

| Profile | Required | Rows of the selection matrix |
|---|---|---|
| K_r | r_m = 1 | Bootstrap, Loader, Streams |
| K_ri | r_m = 1, c ≥ 1, chaining = 1, errorFields = 1 | Timers, Errors |
| K_rip | K_ri and p = 1 | Public asynchronous API |

`r_i` is reported for every scheme and required by no profile. Hostile-code
isolation is outside the selection.

Selection for a profile K: A(K) = candidates satisfying K. Anchor = the
member of A(K) with the lowest clean median (exact ties by registered order).
Tie set = the anchor plus every member whose ratio-of-medians 95 % bootstrap
CI against the anchor lies within ±5 % (B = 2000, seed 1, on per-run
medians). Qualifiers = tie-set members with ≥ 2 load observations whose
load-ms CI lies entirely below the anchor's; if any exist the selection is
the qualifier with the lowest load median, otherwise the whole tie set.
Empty A(K) → abstention. A registered candidate without valid timing →
every profile NOT EVALUABLE.

Indicator per profile: cutoff = 1.05 × the clean median of the slowest
selected scheme; denominator = candidates with median ≤ cutoff; numerator =
those of them failing a required check of the profile. Reported per profile,
never summed. Abstention → "no selection; N candidates, M failing".

Executable form: `tools/select.py`, keys in `tools/registry.json` (revision
workspace). Synthetic example (`select.py --demo`):

```
medians A 1.00, B 1.02, C 1.03, F 1.01 (fails r_m), D 1.40 (fails p); loads A .50, B .20, C .10, F .50, D .10
  K_r    admissible=[A, B, C, D] tie_set=[A, B, C] selection=[C] -> 1 of 4 candidates with median ≤ 1.05 × the selection fail a required check: [F]
  K_ri   admissible=[A, B, C, D] tie_set=[A, B, C] selection=[C] -> 1 of 4 ... [F]
  K_rip  admissible=[A, B, C]    tie_set=[A, B, C] selection=[C] -> 1 of 4 ... [F]
```

## 6. Timing and statistics

Clean condition only; no timing under pollution. One sample = 1000 calls of
`await internal.sumNumbers(numbers)` on a ten-element array; 100 warm-up
samples, then 1000 recorded samples; a fresh process per scheme.
`loadMs` = duration of `require(<scheme>)` in that process. **N = 10**
independent runs, scheme order shuffled per run, 10 s pause between runs.
The harness compares checksums across schemes and stores an environment
manifest (Node, V8, OS, CPU, power source, command, timestamp, git revision,
order) in each run file.

Observation unit = the median of one process run. Reported per scheme:
median of run medians, 95 % bootstrap CI, IQR, p95, min, max, ns per call,
drift (second-half / first-half median), load ms with CI, ratios to both
references with CIs resampling both series.

Registered family of 11 comparisons: the 6 pairs within {04-c, 06, 09-c,
07-ref} and the 5 same-realm candidates {04-c, 05, 06, 08-c, 09-c} against
03-c. Exact permutation Mann–Whitney, Holm over all 11, Cliff's δ,
equivalence margin ±5 % fixed here. No equivalence is claimed from
non-significance alone.

Hypothesis tests. H1 is supported if, for some profile, a candidate that is
not slower than the selection (within the cutoff) fails a required check.
H2 is supported if a same-realm candidate satisfying K_rip is cheaper than
`03-context-fixed-c` with Holm p < 0.05 and ratio CI < 1, both satisfying
K_rip; if either does not satisfy K_rip, H2 is not evaluable.

Executable form: `tools/stats.py`.

## 7. Results schema

One file per run, `runs/runNN.json`:
`{ config: { run, iterations, samples, warmup, node, v8, os, cpu, cores,
power, command, timestamp, revision, order }, benchmarks: { <key>: { clean:
{ sampleTimesMs }, loadMs, checksum, bindingSet?, assertions?, error? } } }`.
`assertions` (registered schemes only): `V1 … V5`, `array`, `promise`,
`error`, `directArray`, `directPromise`, `directError`, `resolveIdentity`,
`chaining`, `errorFields`, `patchable`, `patchableLiteral`, `hits` per vector
and phase, `crashed?`. Assertions must be identical across runs; a conflict
is investigated, never resolved by picking one. A timeout or crash writes
`error` and counts as missing.

## 8. Pilot

`node benchmark/run.js pilot`: assertions for `01-baseline` and
`04-primordials-c`. Pass criterion: the control fails every vector. Whether
04-c passes is a result.

## Amendments

**2026-12-14, before the first full run** (after the pilot and an independent
review of this protocol and the harness; no scheme other than the pilot pair
had been measured; scheme code unchanged).

1. Sections 3 and 7 distinguished: an exception thrown by the operation
   under test is caught by the probe and is an observed failure (0); a check
   whose process crashes or times out is recorded in `crashed`, its value
   stays missing (= not satisfied), and the run is invalid. The control must
   complete all eight vectors and fail each.
2. A run is invalid if any timing failed, any sample's checksum differs from
   55 × iterations, checksums differ across schemes, a registered check did
   not complete, the control passed a vector, the assertion record of a
   registered scheme differs from run 1, or tracked files differ from the
   recorded revision. An invalid run is written as `runNN.invalid.json` with
   its `problems` and ends the campaign; the campaign is then repeated in a
   new directory. The analysis uses only campaigns of 10 valid runs. The
   analysis tools reject, independently, a run with a passing control or
   with checksum or assertion disagreement.
3. V4a and V4b also require the internal-phase count of the getter to be 0
   (section 3 already said so; the probe now enforces it).
4. A worker result is accepted only after the worker exits with code 0.
5. Descriptive statistics p95, min and max are within-process quantities:
   p95 is the median over runs of the per-run 95th percentile; min and max
   are taken over all recorded samples of the scheme.
6. Timing-only variants (historical originals, 08 attribution, await-path
   attribution) are reported descriptively: median of run medians with a
   bootstrap CI and ratios with CIs; they enter no test and no selection.
7. The manifest also stores the system load average at the start of each
   run: the runs are made on a workstation in ordinary use, not on an idle
   machine.
