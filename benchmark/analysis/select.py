"""Selector and effect indicator exactly as registered in protocol.md (paper 361328).

Usage:
  python3 -I select.py run01.json ... run10.json [--margin 0.05]
  python3 -I select.py --demo          # synthetic example for protocol.md (incl. the three-way load case)

Inputs: the same run files as stats.py, loaded through common.accepted_runs() so that BOTH tools keep the
identical accepted-run set (binding rejection, legacy detection, error-record exclusion).
Predicates from assertions, which must be IDENTICAL across accepted runs (a conflict is an error):
  r_m = min(V1, V2, V3, V3b, V3c); r_i = min(V4a, V4b, V5) (V4 accepted only if neither V4a nor V4b exists);
  c = min(array, promise, error) on the 0/1/2 identity scale; p = patchable; chaining; errorFields.
  A missing value counts as not satisfied.

Profiles: K_r {r_m=1}; K_ri {r_m=1, c>=1, chaining=1, errorFields=1}; K_rip {... , p=1}.

Selection per profile: candidates = registry["candidates"]. If any registered candidate has no valid
timing, every profile is NOT EVALUABLE. A(K) = admissible candidates. Anchor = minimum clean median (exact
ties by registered order). Tie set = anchor + admissible candidates whose ratio-of-medians CI against the
anchor lies within ±margin (bootstrap B, seed from the registry, per-run medians). Qualifiers = tie-set
members with >= min_load_observations load values whose load-ms CI lies ENTIRELY below the anchor's; if any,
the selection is the qualifier with the lowest load median (ties by registered order); otherwise the whole
tie set is the selection. Empty A(K) -> abstention.

Indicator per profile: cutoff = (1 + margin) x clean median of the slowest member of the selection;
numerator = candidates with median <= cutoff that fail a required check; denominator = all candidates with
median <= cutoff. Abstention -> "no selection; N candidates, M failing". Never summed over profiles.
In legacy mode (single pre-revision run) the selection is descriptive and predicates are absent.
"""
import json, sys, os, random, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import REG, accepted_runs, samples, load_ms, assertions, boot_ci, ratio_ci  # noqa: E402  (deterministic bootstrap)

PROFILES = {
    "K_r":   {"r_m": 1},
    "K_ri":  {"r_m": 1, "c": 1, "chaining": 1, "errorFields": 1},
    "K_rip": {"r_m": 1, "c": 1, "chaining": 1, "errorFields": 1, "p": 1},
}


def predicates(a):
    def mn(keys):
        vals = [a.get(k) for k in keys]
        return None if any(v is None for v in vals) else min(vals)
    r_i = mn(["V4a", "V4b", "V5"]) if ("V4a" in a or "V4b" in a) else mn(["V4", "V5"])
    return {"r_m": mn(["V1", "V2", "V3", "V3b", "V3c"]), "r_i": r_i, "c": mn(["array", "promise", "error"]),
            "p": a.get("patchable"), "chaining": a.get("chaining"), "errorFields": a.get("errorFields")}


def satisfies(pred, thr):
    return all(pred.get(k) is not None and pred[k] >= v for k, v in thr.items())


def load(paths):
    A = accepted_runs(paths)
    for p in A["problems"]:
        print("INVALID:", p)
    if not A["runs"]:
        print("NO DATA: every run was rejected"); sys.exit(1)
    if A["legacy"]:
        print("NOTE: legacy file — no assertions, no completions; selection is descriptive only.")
    print(f"runs accepted: {len(A['runs'])} of {A['total']} (rejected: {A['rejected'] or 'none'})")
    schemes = {}
    for name in REG["candidates"]:
        key = A["keymap"].get(name)
        meds, loads, asserts = [], [], set()
        for r in A["runs"]:
            e = r.get(key) if key else None
            s = samples(e)
            if s:
                meds.append(st.median(s))
            lm = load_ms(e)
            if lm is not None:
                loads.append(lm)
            a = assertions(e)
            if a is not None:
                asserts.add(json.dumps(a, sort_keys=True))
        if len(asserts) > 1:
            print(f"ERROR: {name}: assertion records differ across accepted runs — resolve before selecting"); sys.exit(2)
        schemes[name] = dict(medians=meds, loads=loads, pred=predicates(json.loads(next(iter(asserts))) if asserts else {}))
    return schemes


def select(schemes, margin, order):
    missing = [n for n, v in schemes.items() if not v["medians"]]
    if missing:
        return {p: dict(admissible=[], tie_set=[], selection=[], indicator=f"NOT EVALUABLE: registered candidates without timing: {missing}") for p in PROFILES}
    out = {}
    for name, thr in PROFILES.items():
        adm = [k for k in schemes if satisfies(schemes[k]["pred"], thr)]
        if not adm:
            failing = [k for k in schemes if not satisfies(schemes[k]["pred"], thr)]
            out[name] = dict(admissible=[], tie_set=[], selection=[], indicator=f"no selection; {len(schemes)} candidates, {len(failing)} failing")
            continue
        adm.sort(key=lambda k: (st.median(schemes[k]["medians"]), order.index(k)))
        anchor = adm[0]
        tie = [anchor]
        for k in adm[1:]:
            lo, hi = ratio_ci(schemes[k]["medians"], schemes[anchor]["medians"])
            if 1 - margin <= lo and hi <= 1 + margin:
                tie.append(k)
        selection = list(tie)
        a_loads = schemes[anchor]["loads"]
        if len(tie) > 1 and len(a_loads) >= REG["min_load_observations"]:
            a_lo, a_hi = boot_ci(a_loads)
            quals = []
            for k in tie[1:]:
                l = schemes[k]["loads"]
                if len(l) >= REG["min_load_observations"]:
                    k_lo, k_hi = boot_ci(l)
                    if k_hi < a_lo:
                        quals.append(k)
            if quals:
                quals.sort(key=lambda k: (st.median(schemes[k]["loads"]), order.index(k)))
                selection = [quals[0]]
        cutoff = (1 + margin) * max(st.median(schemes[k]["medians"]) for k in selection)
        within = [k for k in schemes if st.median(schemes[k]["medians"]) <= cutoff]
        failing = [k for k in within if not satisfies(schemes[k]["pred"], thr)]
        out[name] = dict(admissible=adm, tie_set=tie, selection=selection, cutoff=cutoff,
                         indicator=f"{len(failing)} of {len(within)} candidates with median ≤ {1 + margin:.2f} × the selection fail a required check: {failing or 'none'}")
    return out


def demo():
    rng = random.Random(REG["seed"])
    good = dict(r_m=1, r_i=0, c=2, p=1, chaining=1, errorFields=1)
    mk = lambda m, load, pred: dict(medians=[rng.gauss(m, 0.004) for _ in range(10)], loads=[rng.gauss(load, 0.01) for _ in range(10)], pred=pred)
    schemes = {
        "S-A": mk(1.00, 0.50, good),
        "S-B": mk(1.02, 0.20, good),                    # in the tie set, load CI below A's
        "S-C": mk(1.03, 0.10, good),                    # in the tie set, load CI below A's and B's -> lowest load wins
        "S-F": mk(1.01, 0.50, dict(good, r_m=0)),       # below the cutoff, not robust -> counted by the indicator
        "S-D": mk(1.40, 0.10, dict(good, p=0)),         # admissible for K_r/K_ri only
    }
    order = list(schemes)
    print("Synthetic example — medians A 1.00, B 1.02, C 1.03, F 1.01 (fails r_m), D 1.40 (fails p); loads A .50, B .20, C .10, F .50, D .10:")
    res = select(schemes, REG["margin"], order)
    for prof, r in res.items():
        print(f"  {prof:6s} admissible={r['admissible']} tie_set={r['tie_set']} selection={r['selection']} -> {r['indicator']}")
    r = res["K_rip"]
    print(f"Reading (K_rip): anchor S-A; tie set {r['tie_set']}; qualifiers (load CI entirely below the anchor's) = S-B and S-C; "
          f"lowest load median wins: {r['selection']}; cutoff = {1 + REG['margin']:.2f} × its median = {r['cutoff']:.3f}; every candidate with median ≤ cutoff "
          f"is in the denominator and S-F (fails r_m) in the numerator.")


def main():
    args = sys.argv[1:]
    if "--demo" in args:
        demo(); return
    margin = REG["margin"]
    if "--margin" in args:
        i = args.index("--margin"); margin = float(args[i + 1]); del args[i:i + 2]
    schemes = load(args)
    print("predicates (registered candidates):")
    for k, v in schemes.items():
        med = f"{st.median(v['medians']):.4f}  n={len(v['medians'])}" if v["medians"] else "NO TIMING"
        print(f"  {k:22s} {v['pred']}  {med}")
    for prof, r in select(schemes, margin, REG["order"]).items():
        print(f"\n{prof}: admissible={r['admissible']}\n  tie set={r['tie_set']}  selection={r['selection']}\n  indicator: {r['indicator']}")


if __name__ == "__main__":
    main()
