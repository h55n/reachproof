"""Command line: read the frozen audit for an app and print the answer a person can check."""
from __future__ import annotations
import argparse, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import split as splitmod

def _app(name: str) -> dict:
    for a in splitmod.apps("all"):
        if a["name"] == name:
            return a
    raise SystemExit(f"unknown app {name!r}; known: {', '.join(a['name'] for a in splitmod.apps('all'))}")

def _audit(app: dict) -> list[dict]:
    path = os.path.join(HERE, "data", app["name"], "audit.json")
    if not os.path.exists(path):
        raise SystemExit(f"no audit for {app['name']}; run `make eval`")
    return json.load(open(path))

def _line(path: str, line: int) -> str:
    for root in (app_path := "",):
        pass
    return ""

def _source(app: dict, rel: str, line: int) -> str:
    roots = [app["path"], os.path.join(HERE, "data", app["name"], "site")]
    for root in roots:
        rel2 = rel.split("/", 1)[1] if "/" in rel else rel
        for cand in (os.path.join(root, rel2), os.path.join(root, rel)):
            if os.path.exists(cand):
                try:
                    with open(cand, encoding="utf-8", errors="replace") as fh:
                        for i, text in enumerate(fh, 1):
                            if i == line:
                                return text.rstrip()
                except OSError:
                    pass
    return ""

def cmd_audit(args) -> int:
    app = _app(args.app)
    rows = _audit(app)
    if args.advisory:
        rows = [r for r in rows if r["advisory"].lower() == args.advisory.lower()]
        if not rows:
            raise SystemExit(f"{args.advisory} is not in {app['name']}'s audit")
    reachable = [r for r in rows if r["verdict"] == "REACHABLE"]
    if not reachable:
        print(f"{app['name']}: no provable path for {len(rows)} finding(s)")
        return 0
    for r in reachable:
        print(f"\n{r['advisory']}  {r['package']}=={r['version']}  severity={r['severity']}")
        print(f"  -> {r['symbol']}   reachable from {r.get('endpoint') or 'an app entrypoint'} in {r['hops']} hop(s)")
        for step in r["path"]:
            f, t = step["from"], step["to"]
            print(f"    {f['path']}:{f['line']}  {f['name']}")
            if step.get("code"):
                print(f"        {step['code'].strip()[:110]}")
            print(f"      --{step['edge']}-->  {t['path']}:{t['line']}  {t['name']}")
    return 0

def cmd_dismissals(args) -> int:
    app = _app(args.app)
    path = os.path.join(HERE, "data", app["name"], "dismissal.json")
    if not os.path.exists(path):
        raise SystemExit(f"no dismissal run for {app['name']}; run `make eval`")
    data = json.load(open(path))
    rows = data["rows"]
    from collections import Counter
    c = Counter(r["dismissal"] for r in rows)
    print(f"{app['name']}: {len(rows)} findings  {dict(c)}")
    if args.list:
        for r in rows:
            if r["dismissal"] == "dismissed":
                print(f"  dismissed  {r['package']}=={r['version']}  {r['advisory']}  ({r['reason'][:90]})")
    return 0

def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="reachproof")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("audit", help="print the reachable findings for an app")
    a.add_argument("--app", required=True)
    a.add_argument("--advisory")
    a.set_defaults(func=cmd_audit)
    d = sub.add_parser("dismissals", help="print the dismissal counts for an app")
    d.add_argument("--app", required=True)
    d.add_argument("--list", action="store_true")
    d.set_defaults(func=cmd_dismissals)
    args = p.parse_args(argv)
    return args.func(args)

if __name__ == "__main__":
    raise SystemExit(main())
