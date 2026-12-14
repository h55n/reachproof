# Benchmark harness

This is the reproduction folder. It runs the whole benchmark: four real public applications, their
real pinned dependencies, every OSV advisory that matches, the graph build, the reachability
query, the dismissal pass, and the scoring against the hand-checked gold sample.

```
./benchmark/run.sh            # all four apps, train + test (about three minutes)
./benchmark/run.sh test       # held-out apps only
./benchmark/run.sh train      # training apps only
./benchmark/run.sh all flasky # one app
```

`run.sh` is a thin wrapper over the repo's `eval.sh`, which the pipeline modules at the repo root
need to sit next to. Everything it prints lands in `results/`:

| file | what it holds |
|---|---|
| `results/table.md` | the table in the README, regenerated |
| `results/frozen.json` | every per-app count, verdict, and reachable path, with the exact SelfGraph commit, Python and store versions |
| `results/dismissal_bench.json` | graph vs retrieval vs presence dismissal comparison |
| `results/gold_sheet.json`, `gold_labelled.json`, `gold_scores.json` | the 61-row hand-checked sample and its scores |

## What it needs

- Python 3.10+ and the packages in `requirements.txt`.
- A local HydraDB `graph-node`. `scripts/fetch-image.sh` pulls the binary out of the published
  container image (HydraDB ships no release binaries); `scripts/run-node.sh` starts it on a fresh
  store. `make node` does both.
- SelfGraph at the pinned commit: `make setup` clones `hydra-db/selfgraph` at `267d0caf` and
  installs it. The pin is not cosmetic; the README explains the two resolver cycles it fixes.
- Network access to OSV and PyPI. No account, no API key, no paid service.

## Determinism

Each app gets a fresh graph, and the pipeline is fail-closed: a timed-out index aborts the app
instead of leaving a half-built graph that answers plausibly and wrongly. Verdicts are a function
of the pinned app commits, the pinned dependency versions, and the OSV snapshot at run time, so a
new advisory published since `results/frozen.json` was written will add findings. Compare counts
with that in mind, and prefer `results/frozen.json` for the exact run being judged.
