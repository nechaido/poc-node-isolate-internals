# Analysis of the campaign

Python 3.9+, standard library only. From the repository root:

```bash
node benchmark/run.js run 10 runs-new                # a new campaign (the directory must be empty)
python3 -I benchmark/analysis/stats.py  benchmark/runs/run*.json   # costs, intervals, registered comparisons
python3 -I benchmark/analysis/select.py benchmark/runs/run*.json   # admissible sets, selection, indicator
python3 -I benchmark/analysis/report.py benchmark/runs/run*.json   # manifest, assertion table, timing-only variants
```

The outputs for the campaign of 2026-12-14 are stored in `benchmark/summary/`. The protocol is `benchmark/protocol.md`.
