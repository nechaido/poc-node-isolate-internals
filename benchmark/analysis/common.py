"""Shared loading, key resolution and run validation for stats.py and select.py (one policy, one place).

Policy (protocol.md):
  * scheme keys are matched EXACTLY against registry.json; legacy aliases only when a file contains none
    of the primary keys (the pre-revision results.json) -> legacy mode, descriptive only;
  * a run is REJECTED when any key starting with a binding-validated prefix (08-module*) reports a userland
    binding other than "userland", or (outside legacy mode) carries no bindingSet at all on a successful entry;
  * entries with "error" (timeout/crash) contribute nothing: no samples, no loadMs, no assertions;
  * a run with checksum disagreement across registered schemes, or whose control (R0) passes a vector, is
    REJECTED; if the assertion record of a registered scheme differs across runs, every run is rejected
    (protocol.md, amendment 2 of 2026-12-14). In legacy mode checksum disagreement is only flagged.
Both tools call accepted_runs() and therefore keep identical run sets.
"""
import json, os, random, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
VECTORS = ["V1", "V2", "V3", "V3b", "V3c", "V4a", "V4b", "V5"]
REG = json.load(open(os.path.join(HERE, "registry.json")))


# --- deterministic bootstrap: every calculation sorts its inputs and uses a fresh RNG seeded from the
#     registry, so results do not depend on input order, call order, profile order or the calling tool.
def boot_ci(values, n=None):
    rng = random.Random(REG["seed"])
    n = n or REG["boot"]
    x = sorted(values)
    v = sorted(st.median(rng.choices(x, k=len(x))) for _ in range(n))
    return v[int(0.025 * n)], v[int(0.975 * n)]


def ratio_ci(x, y, n=None):
    """CI of median(x)/median(y); one RNG for both arms, inputs sorted."""
    rng = random.Random(REG["seed"])
    n = n or REG["boot"]
    xs, ys = sorted(x), sorted(y)
    bx = [st.median(rng.choices(xs, k=len(xs))) for _ in range(n)]
    by = [st.median(rng.choices(ys, k=len(ys))) for _ in range(n)]
    v = sorted(a / b for a, b in zip(bx, by))
    return v[int(0.025 * n)], v[int(0.975 * n)]


def load_runs(paths):
    runs, iterations = [], None
    for p in paths:
        d = json.load(open(p))
        for item in (d["runs"] if "runs" in d else [d]):
            runs.append(item["benchmarks"])
            iterations = iterations or (item.get("config") or {}).get("iterations")
    return runs, iterations or 1000


def resolve_keys(runs):
    """registered name -> stored key; unregistered keys; legacy flag."""
    present = set(k for r in runs for k in r)
    registered = REG["candidates"] + list(REG["references"].values())
    legacy = not (present & set(REG["legacy_aliases"].keys()))
    keymap = {}
    for name in registered:
        if name in present:
            keymap[name] = name
        elif legacy and REG["legacy_aliases"].get(name) in present:
            keymap[name] = REG["legacy_aliases"][name]
    unregistered = sorted(present - set(keymap.values()))
    return keymap, unregistered, legacy


def ok(entry):
    """A usable (non-error) entry."""
    return isinstance(entry, dict) and not entry.get("error")


def samples(entry):
    if not ok(entry):
        return None
    if isinstance(entry.get("clean"), dict):
        return entry["clean"].get("sampleTimesMs")
    return entry.get("sampleTimesMs")


def load_ms(entry):
    return entry.get("loadMs") if ok(entry) and "loadMs" in entry else None


def assertions(entry):
    return entry.get("assertions") if ok(entry) and "assertions" in entry else None


def validate(runs, keymap, legacy):
    """(problems, rejected run indices)."""
    problems, rejected = [], set()
    for i, r in enumerate(runs):
        for k, e in r.items():
            if not any(k.startswith(p) for p in REG["binding_validated_prefixes"]):
                continue
            if not ok(e):
                continue
            bs = e.get("bindingSet")
            if not bs and not legacy:
                problems.append(f"run {i+1}: {k} carries no bindingSet metadata — run rejected (binding not verifiable)")
                rejected.add(i)
            elif bs and bs.get("userland") != "userland":
                problems.append(f"run {i+1}: {k} userland module compiled with binding set '{bs.get('userland')}' — run rejected (K6)")
                rejected.add(i)
        sums = {n: r[k].get("checksum") for n, k in keymap.items() if ok(r.get(k)) and "checksum" in r[k]}
        if len(set(sums.values())) > 1:
            problems.append(f"run {i+1}: checksum disagreement across schemes {sums} — workload not equivalent"
                            + ("" if legacy else " — run rejected"))
            if not legacy:
                rejected.add(i)
        # the control must fail every vector it reports (protocol.md, amendment 2)
        ctl = assertions(r.get(keymap.get(REG["references"]["R0"], "")))
        if ctl and any(ctl.get(v) == 1 for v in VECTORS):
            problems.append(f"run {i+1}: the control passed a vector — run rejected")
            rejected.add(i)
    # assertion records of every registered scheme must be identical across the accepted runs
    for n, k in keymap.items():
        seen = {json.dumps(a, sort_keys=True) for j, r in enumerate(runs) if j not in rejected
                for a in [assertions(r.get(k))] if a is not None}
        if len(seen) > 1:
            problems.append(f"{n}: assertion records differ across runs — all runs rejected until resolved")
            rejected.update(range(len(runs)))
    return problems, rejected


def accepted_runs(paths):
    """Single entry point used by both tools: identical loading, keys and rejection mask."""
    runs, iterations = load_runs(paths)
    keymap, unregistered, legacy = resolve_keys(runs)
    if legacy and len(runs) > 1:
        # legacy mode exists only for the single pre-revision results.json; several legacy runs have no
        # registered meaning and would make descriptive output depend on file order
        print("ERROR: legacy (pre-revision) key names with more than one run — legacy mode accepts exactly one run; "
              "use registry keys for revised multi-run data")
        raise SystemExit(3)
    problems, rejected = validate(runs, keymap, legacy)
    kept = [r for i, r in enumerate(runs) if i not in rejected]
    return dict(runs=kept, rejected=sorted(i + 1 for i in rejected), problems=problems, keymap=keymap,
                unregistered=unregistered, legacy=legacy, iterations=iterations, total=len(runs))
