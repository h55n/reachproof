"""Aggregate the per-app audits into one table."""
from __future__ import annotations
import json, os, sys
from collections import Counter
from paths import data

APPS = [("flasky", "/downloads/app-flasky", "/downloads/bench/flasky"),
        ("flask-jwt-auth", "/downloads/app-flask-jwt-auth", "/downloads/bench/jwt"),
        ("discover-flask", "/downloads/app-discover-flask", "/downloads/bench/discover"),
        ("httpie-0.9.9", "/downloads/app-httpie", "/downloads/bench/httpie")]

def one(name, app, home):
    f = json.load(open(os.path.join(home, "findings.json")))
    a = json.load(open(os.path.join(home, "audit.json")))
    lines = sum(len(open(os.path.join(dp, fn), encoding="utf-8", errors="replace").readlines())
                for dp, dn, fns in os.walk(app) for fn in fns if fn.endswith(".py"))
    c = Counter(r["verdict"] for r in a)
    return {"app": name, "py_lines": lines, "pins": f["pins"], "packages_flagged": len({x["package"] for x in f["findings"]}),
            "advisories": f["advisories"], "symbol_advisories": sum(1 for x in f["findings"] if x["symbols"]),
            "verdicts": dict(c), "entries": a[0]["entries"] if a else 0,
            "entry_source": a[0]["entry_source"] if a else ""}

if __name__ == "__main__":
    rows = [one(n, app, home) for n, app, home in APPS]
    tot = Counter()
    for r in rows:
        for k, v in r["verdicts"].items():
            tot[k] += v
    json.dump({"apps": rows, "totals": dict(tot)}, open("/downloads/bench/summary.json", "w"), indent=1)
    print(f"{'app':18s} {'lines':>6s} {'pins':>5s} {'adv':>5s} {'symadv':>6s} {'entries':>7s}  verdicts")
    for r in rows:
        print(f"{r['app']:18s} {r['py_lines']:6d} {r['pins']:5d} {r['advisories']:5d} {r['symbol_advisories']:6d} {r['entries']:7d}  {r['verdicts']}")
    print("TOTAL verdicts:", dict(tot), "advisories:", sum(r["advisories"] for r in rows))
