"""Registered analysis for the PoC benchmark (paper 361328; protocol.md + registry.json; common.py policy).

Usage:
  python3 -I stats.py results.json [--margin 0.05]                 # legacy single run: DESCRIPTIVE only
  python3 -I stats.py run01.json ... run10.json [--margin 0.05]     # independent process runs: inference

Observation unit for inference = one process run (its median). A comparison is evaluated only if BOTH
arms have >= 2 accepted process runs; otherwise it is "NOT EVALUABLE" and keeps a p = 1 placeholder in the
11-member Holm family. With a single accepted run (or the legacy file) every pairwise row is printed as
descriptive (ratio of medians with a within-process CI) and no p-values or verdicts are produced.

Per registered scheme: median, 95 % bootstrap CI, IQR, p95, min, max, ns/op, drift (second-half / first-half
median within runs), load ms with CI (error records excluded), accepted-run count; slowdown vs R0 and vs R1
with CIs resampling both series. Validation and run rejection: see common.py (shared with select.py).
"""
import sys, os, math, statistics as st
from itertools import combinations
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import REG, accepted_runs, samples, load_ms, boot_ci, ratio_ci  # noqa: E402  (deterministic bootstrap)

EXACT_LIMIT = 200_000


def ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    r = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def u_stat(x, y):
    r = ranks(list(x) + list(y))
    n1 = len(x)
    return sum(r[:n1]) - n1 * (n1 + 1) / 2


def mann_whitney(x, y):
    n1, n2 = len(x), len(y)
    U1 = u_stat(x, y)
    mu = n1 * n2 / 2
    delta = 2 * U1 / (n1 * n2) - 1
    if math.comb(n1 + n2, n1) <= EXACT_LIMIT:
        allv = list(x) + list(y)
        dev = abs(U1 - mu)
        count = total = 0
        for idx in combinations(range(n1 + n2), n1):
            s = set(idx)
            if abs(u_stat([allv[i] for i in idx], [allv[i] for i in range(n1 + n2) if i not in s]) - mu) >= dev - 1e-12:
                count += 1
            total += 1
        return U1, count / total, delta, "exact permutation"
    allv = list(x) + list(y)
    counts = {}
    for v in allv:
        counts[v] = counts.get(v, 0) + 1
    n = n1 + n2
    tie = sum(c ** 3 - c for c in counts.values()) / (n * (n - 1)) if n > 1 else 0
    var = n1 * n2 / 12 * ((n + 1) - tie)
    z = (U1 - mu) / math.sqrt(var) if var > 0 else 0.0
    return U1, math.erfc(abs(z) / math.sqrt(2)), delta, "normal approx. (tie-corrected)"


def holm(p):
    order = sorted(range(len(p)), key=lambda i: p[i])
    adj, m, run = [0.0] * len(p), len(p), 0.0
    for rank, i in enumerate(order):
        run = max(run, (m - rank) * p[i])
        adj[i] = min(1.0, run)
    return adj


def main():
    args = sys.argv[1:]
    margin = REG["margin"]
    if "--margin" in args:
        i = args.index("--margin"); margin = float(args[i + 1]); del args[i:i + 2]
    A = accepted_runs(args)
    for p in A["problems"]:
        print("INVALID:", p)
    runs, keymap, legacy, iterations = A["runs"], A["keymap"], A["legacy"], A["iterations"]
    if not runs:
        print("NO DATA: every run was rejected"); sys.exit(1)
    inference = len(runs) > 1 and not legacy
    if legacy:
        print("NOTE: legacy key names (pre-revision results.json): completions absent; output is DESCRIPTIVE, no inference.")
    if A["unregistered"]:
        print("unregistered keys (reported separately, excluded from selection and comparisons):", A["unregistered"])
    registered = list(REG["references"].values()) + REG["order"]
    names = [n for n in registered if n in keymap]
    absent = [n for n in registered if n not in keymap]
    if absent:
        print("REGISTERED SCHEMES ABSENT FROM THE DATA:", absent)

    obs, p95s, mins, maxs, loads, drift, valid = {}, {}, {}, {}, {}, {}, {}
    for n in names:
        key = keymap[n]
        good = [s for s in (samples(r.get(key)) for r in runs) if s]
        valid[n] = len(good)
        if not good:
            continue
        obs[n] = [st.median(s) for s in good] if inference else list(good[0])
        p95s[n] = st.median(sorted(s)[int(0.95 * len(s))] for s in good)
        mins[n], maxs[n] = min(map(min, good)), max(map(max, good))
        drift[n] = st.median(st.median(s[len(s) // 2:]) / st.median(s[:len(s) // 2]) for s in good)
        loads[n] = [v for v in (load_ms(r.get(key)) for r in runs) if v is not None] or None
    if not obs:
        print("NO DATA: no registered scheme has a timing in the accepted runs"); sys.exit(1)

    r0, r1 = REG["references"]["R0"], REG["references"]["R1"]
    print(f"runs accepted: {len(runs)} of {A['total']} (rejected: {A['rejected'] or 'none'}) | iterations per sample: {iterations} | "
          f"observation unit: {'process-run medians (inference)' if inference else 'within-process samples of ONE run (descriptive only)'}")
    missing = {n: f"{valid.get(n, 0)}/{len(runs)}" for n in names if valid.get(n, 0) < len(runs)}
    if missing:
        print("MISSING DATA (timeouts/crashes, not imputed):", missing)

    print(f"\n{'scheme':20s} {'n':>3s} {'median':>8s} {'95% CI':>19s} {'IQR':>19s} {'p95':>7s} {'min':>7s} {'max':>7s} {'ns/op':>6s} {'drift':>6s} {'load ms [CI]':>21s} {'x R0 [CI]':>22s} {'x R1 [CI]':>22s}")
    for n in names:
        if n not in obs:
            print(f"{n:20s}   0  (no valid data)"); continue
        x = obs[n]
        q = st.quantiles(x, n=4) if len(x) >= 4 else [min(x), st.median(x), max(x)]
        lo, hi = boot_ci(x)
        if loads.get(n) and len(loads[n]) >= REG["min_load_observations"]:
            l = loads[n]; llo, lhi = boot_ci(l); load = f"{st.median(l):6.3f} [{llo:.3f},{lhi:.3f}]"
        else:
            load = "n/a"
        def slow(ref):
            if ref not in obs: return "n/a"
            if n == ref: return "1.000 (reference)"
            a, b = ratio_ci(x, obs[ref]); return f"{st.median(x)/st.median(obs[ref]):.3f} [{a:.3f},{b:.3f}]"
        print(f"{n:20s} {len(x):3d} {st.median(x):8.4f} [{lo:8.4f},{hi:8.4f}] [{q[0]:8.4f},{q[2]:8.4f}] {p95s[n]:7.4f} {mins[n]:7.3f} {maxs[n]:7.3f} {st.median(x)*1e6/iterations:6.1f} {drift[n]:6.3f} {load:>21s} {slow(r0):>22s} {slow(r1):>22s}")

    family = [(a, b, "band") for a, b in combinations(REG["band"], 2)] + [(s, REG["ctx"], "vs03") for s in REG["same_realm"]]
    rows = []
    for a, b, fam in family:
        evaluable = a in obs and b in obs and (not inference or (len(obs[a]) >= 2 and len(obs[b]) >= 2))
        if evaluable:
            lo, hi = ratio_ci(obs[a], obs[b])
            if inference:
                U1, p, d, method = mann_whitney(obs[a], obs[b])
            else:
                p, d, method = 1.0, float("nan"), "descriptive"
            rows.append((a, b, fam, p, d, lo, hi, method, True))
        else:
            rows.append((a, b, fam, 1.0, float("nan"), float("nan"), float("nan"), "n/a", False))
    adj = holm([r[3] for r in rows]) if inference else [None] * len(rows)
    method = next((r[7] for r in rows if r[8]), "n/a")
    print(f"\nRegistered comparison family: {len(rows)} rows (always 11); "
          + (f"Holm over all 11, missing ones keep p = 1; test: {method}" if inference else "DESCRIPTIVE ONLY (one process; no p-values, no verdicts)")
          + f"; margin ±{margin:.0%}")
    print(f"{'fam':5s} {'A':20s} {'B':20s} {'p raw':>9s} {'p Holm':>9s} {'delta':>7s} {'ratio CI A/B':>18s}  verdict")
    cheaper = []
    for (a, b, fam, p, d, lo, hi, _, evaluable), pa in zip(rows, adj):
        if not evaluable:
            print(f"{fam:5s} {a:20s} {b:20s} {'—':>9s} {'—':>9s} {'—':>7s} {'—':>18s}  NOT EVALUABLE (missing data or < 2 accepted runs in an arm)"); continue
        if not inference:
            print(f"{fam:5s} {a:20s} {b:20s} {'—':>9s} {'—':>9s} {'—':>7s} [{lo:7.3f},{hi:7.3f}]  descriptive: ratio of medians within one process"); continue
        if fam == "vs03":
            if pa < 0.05 and hi < 1: verdict = "A cheaper than 03 (Holm p<0.05, CI<1)"; cheaper.append(a)
            elif pa < 0.05 and lo > 1: verdict = "A dearer than 03 (Holm p<0.05, CI>1)"
            else: verdict = "not established"
        elif 1 - margin <= lo and hi <= 1 + margin:
            verdict = f"equivalent within ±{margin:.0%}" + (" (statistically distinguishable)" if pa < 0.05 else "")
        elif pa < 0.05:
            verdict = f"{'A slower' if d > 0 else 'A faster'} (significant)"
        else:
            verdict = "not shown different, not shown equivalent"
        print(f"{fam:5s} {a:20s} {b:20s} {p:9.3g} {pa:9.3g} {d:+7.3f} [{lo:7.3f},{hi:7.3f}]  {verdict}")
    if inference:
        print(f"\nSame-realm schemes cheaper than 03 under Holm and CI: {cheaper or 'none'} "
              "— H2 additionally requires both comparands to satisfy the same contract (select.py).")
        n_obs = min(len(v) for v in obs.values())
        if n_obs >= 2 and math.comb(2 * n_obs, n_obs) <= EXACT_LIMIT:
            mp = 2 / math.comb(2 * n_obs, n_obs)
            print(f"smallest attainable exact p at n={n_obs}: {mp:.3g}; after Holm over 11: {min(1.0, mp*11):.3g}")


if __name__ == "__main__":
    main()
