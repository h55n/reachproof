"""Turn the per-app runs into the numbers that go in the submission, with their provenance."""
from __future__ import annotations
import json, os, platform, subprocess, sys, time
from collections import Counter
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import split as splitmod

def selfgraph_version() -> str:
    try:
        import selfgraph
        return getattr(selfgraph, "__version__", "unknown")
    except Exception:
        return "unknown"

def collect(which: str) -> dict:
    apps = splitmod.apps(which)
    rows, totals = [], Counter()
    for app in apps:
        home = os.path.join(HERE, "data", app["name"])
        try:
            findings = json.load(open(os.path.join(home, "findings.json")))
            audit = json.load(open(os.path.join(home, "audit.json")))
            dismissal = json.load(open(os.path.join(home, "dismissal.json")))
        except OSError as exc:
            print(f"  ! {app['name']}: missing run artifacts ({exc})", file=sys.stderr)
            continue
        bench = {r["advisory"] + "|" + r["package"]: r for r in
                 json.load(open(os.path.join(HERE, "results", "dismissal_bench.json"))) if r["app"] == app["name"]} \
                if os.path.exists(os.path.join(HERE, "results", "dismissal_bench.json")) else {}
        verdicts = Counter(r["verdict"] for r in audit)
        d = Counter(r["dismissal"] for r in dismissal["rows"])
        rows.append({
            "app": app["name"], "repo": app["repo"], "ref": app["ref"], "split": app["split"],
            "findings": findings["advisories"], "pins": findings["pins"],
            "packages_flagged": len({f["package"] for f in findings["findings"]}),
            "symbol_advisories": sum(1 for f in findings["findings"] if f["symbols"]),
            "verdicts": dict(verdicts),
            "dismissal": dict(d),
            "reachable": verdicts.get("REACHABLE", 0),
            "paths": [{"advisory": r["advisory"], "package": r["package"], "symbol": r.get("symbol"),
                       "endpoint": r.get("endpoint"), "hops": r.get("hops"),
                       "path": [{k: step["from"].get(k) for k in ("path", "line", "name")} for step in r.get("path", [])]}
                      for r in audit if r["verdict"] == "REACHABLE"],
        })
        totals.update(d)
        totals["findings"] += findings["advisories"]
        totals["reachable"] += verdicts.get("REACHABLE", 0)
    out = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "seed": splitmod.load()["seed"],
        "split_rule": splitmod.load()["note"],
        "scope": which,
        "store": os.environ.get("REACH_STORE", "hydradb"),
        "selfgraph_version": selfgraph_version(),
        "selfgraph_commit": open(os.path.join(HERE, "SELFGRAPH_COMMIT")).read().strip()
        if os.path.exists(os.path.join(HERE, "SELFGRAPH_COMMIT")) else "unknown",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "apps": rows,
        "totals": dict(totals),
    }
    return out

def table(frozen: dict) -> str:
    lines = ["| app | split | findings | graph dismisses | retrieval dismisses | presence dismisses | provable paths |",
             "|-----|-------|----------|-----------------|----------------------|--------------------|----------------|"]
    for a in frozen["apps"]:
        lines.append(f"| {a['app']} | {a['split']} | {a['findings']} | {a['dismissal'].get('dismissed', 0)} | "
                     f"{a.get('retrieval_dismissed', 'n/a')} | 0 | {a['reachable']} |")
    t = frozen["totals"]
    lines.append(f"| **total** | | **{t.get('findings', 0)}** | **{t.get('dismissed', 0)}** | "
                 f"**{t.get('retrieval_dismissed', 'n/a')}** | **0** | **{t.get('reachable', 0)}** |")
    return "\n".join(lines)

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    frozen = collect(which)
    bench_path = os.path.join(HERE, "results", "dismissal_bench.json")
    if os.path.exists(bench_path):
        bench = json.load(open(bench_path))
        for a in frozen["apps"]:
            sub = [r for r in bench if r["app"] == a["app"]]
            a["retrieval_dismissed"] = sum(1 for r in sub if r["retrieval"] == "dismissed")
            a["vector_rag_dismissed"] = sum(1 for r in sub if r.get("vector_rag") == "dismissed")
        frozen["totals"]["retrieval_dismissed"] = sum(a.get("retrieval_dismissed", 0) for a in frozen["apps"])
        frozen["totals"]["vector_rag_dismissed"] = sum(a.get("vector_rag_dismissed", 0) for a in frozen["apps"])
    gold_path = os.path.join(HERE, "results", "gold_scores.json")
    if os.path.exists(gold_path):
        frozen["gold"] = json.load(open(gold_path))
        gold_rows = json.load(open(os.path.join(HERE, "results", "gold_labelled.json")))
        from collections import Counter as _C
        frozen["gold"]["sample"] = {"rows": len(gold_rows), "labels": dict(_C(r["label"] for r in gold_rows)),
                                    "by_bucket": dict(_C(r["bucket"] for r in gold_rows))}
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    json.dump(frozen, open(os.path.join(HERE, "results", "frozen.json"), "w"), indent=1)
    md = table(frozen)
    open(os.path.join(HERE, "results", "table.md"), "w").write(md + "\n")
    print(md)
