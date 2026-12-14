"""Descriptive report of a campaign (paper 361328): manifest, assertion table of the nine registered schemes,
timing-only variants (historical originals, 08 attribution, await-path attribution). Inference and selection
stay in stats.py and select.py; this file adds what they do not print (protocol.md, amendment 6).

Usage: python3 -I report.py run01.json ... run10.json
"""
import json, sys, os, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import REG, VECTORS, accepted_runs, samples, load_ms, assertions, boot_ci, ratio_ci  # noqa: E402

PUBLIC = ["array", "promise", "error", "chaining", "errorFields", "patchable", "patchableLiteral",
          "directArray", "directPromise", "directError", "resolveIdentity"]
# (variant, comparator) pairs reported as ratios
CONTRASTS = [
    ("03-context-fixed-c", "03-context-fixed"), ("04-primordials-c", "04-primordials"), ("09-proto-c", "09-proto"),
    ("08-module-copy", "08-module-c"), ("08-module-c-ng", "08-module-c"), ("08-module-copy-ng", "08-module-copy"),
    ("08-module-copy-ng", "08-module-c-ng"), ("08-module-c", "07-prototype"), ("08-module-c-ng", "07-prototype"),
    ("05-extends-np", "05-extends"), ("05-extends-np", "07-prototype"), ("02-context-up", "02-context"),
    ("02-context-up", "03-context-fixed-c"), ("07-prototype", "01-baseline"),
]


def main():
    paths = sys.argv[1:]
    A = accepted_runs(paths)
    for p in A["problems"]:
        print("INVALID:", p)
    runs = A["runs"]
    print(f"runs accepted: {len(runs)} of {A['total']}")
    cfgs = [json.load(open(p))["config"] for p in paths]
    for key in ["node", "v8", "os", "cpu", "cores", "power", "revision", "iterations", "samples", "warmup"]:
        vals = sorted({json.dumps(c.get(key)) for c in cfgs})
        print(f"  {key}: {', '.join(vals)}")
    print(f"  timestamps: {cfgs[0]['timestamp']} .. {cfgs[-1]['timestamp']}")
    print(f"  load average (1 min) per run: {[round(c['loadavg'][0], 1) for c in cfgs if c.get('loadavg')]}")

    registered = list(REG["references"].values()) + REG["order"]
    print("\nAssertions (identical in all accepted runs):")
    print(f"{'scheme':20s} " + " ".join(f"{v:>3s}" for v in VECTORS) + "  r_m r_i | arr pro err  c chain errF  p pLit | dirA dirP dirE resId")
    for n in registered:
        recs = {json.dumps(a, sort_keys=True) for r in runs for a in [assertions(r.get(n))] if a is not None}
        if len(recs) != 1:
            print(f"{n:20s} {'MISSING' if not recs else 'CONFLICT'}"); continue
        a = json.loads(recs.pop())
        g = lambda k: a.get(k, "-")
        rm = min(a.get(v, 0) for v in ["V1", "V2", "V3", "V3b", "V3c"])
        ri = min(a.get(v, 0) for v in ["V4a", "V4b", "V5"])
        c = min(a.get(k, 0) for k in ["array", "promise", "error"])
        print(f"{n:20s} " + " ".join(f"{g(v):>3}" for v in VECTORS) + f"  {rm:>3} {ri:>3} | {g('array'):>3} {g('promise'):>3} {g('error'):>3} {c:>2} "
              f"{g('chaining'):>5} {g('errorFields'):>4} {g('patchable'):>2} {g('patchableLiteral'):>4} | {g('directArray'):>4} {g('directPromise'):>4} "
              f"{g('directError'):>4} {g('resolveIdentity'):>5}")
    print("\nInternal-phase / userland-phase hit counts per vector:")
    for n in registered:
        a = next((assertions(r.get(n)) for r in runs if assertions(r.get(n))), None)
        if a:
            print(f"{n:20s} " + " ".join(f"{v}={a['hits'][v]['internal']}/{a['hits'][v]['userland']}" for v in VECTORS if v in a.get("hits", {})))

    med, loads = {}, {}
    for n in sorted({k for r in runs for k in r}):
        ms = [st.median(s) for s in (samples(r.get(n)) for r in runs) if s]
        if ms:
            med[n] = ms
            loads[n] = [v for v in (load_ms(r.get(n)) for r in runs) if v is not None]
    print("\nAll timed keys (median of run medians, ms per 1000 calls = µs per call; 95 % bootstrap CI; load ms):")
    for n, ms in med.items():
        lo, hi = boot_ci(ms)
        l = loads[n]; llo, lhi = boot_ci(l)
        tag = "registered" if n in registered else "timing-only"
        print(f"  {n:20s} n={len(ms):2d} {st.median(ms):8.4f} [{lo:.4f}, {hi:.4f}]  min-run {min(ms):.4f} max-run {max(ms):.4f}  load {st.median(l):7.3f} [{llo:.3f}, {lhi:.3f}]  {tag}")
    print("\nContrasts (ratio of medians A/B, 95 % bootstrap CI resampling both series; descriptive):")
    for a, b in CONTRASTS:
        if a in med and b in med:
            lo, hi = ratio_ci(med[a], med[b])
            print(f"  {a:20s} / {b:20s} {st.median(med[a]) / st.median(med[b]):6.3f} [{lo:.3f}, {hi:.3f}]")
    b8 = [n for n in med if n.startswith("08-module")]
    if b8:
        print("\n08 binding sets:", {n: sorted({json.dumps(r[n].get("bindingSet")) for r in runs if n in r}) for n in b8})


if __name__ == "__main__":
    main()
