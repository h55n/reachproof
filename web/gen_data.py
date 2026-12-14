#!/usr/bin/env python3
"""Bake results/ + data/<app>/audit.json into web/data.js for the static site.

Reads only frozen artefacts: no network, no graph. The site is a reader over
what `make eval` produced.
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APPS = [
    ("flasky", "miguelgrinberg/flasky", "master"),
    ("httpie", "httpie/httpie", "0.9.9"),
    ("flask-jwt-auth", "realpython/flask-jwt-auth", "master"),
    ("discover-flask", "realpython/discover-flask", "master"),
]

def load(app, name):
    with open(os.path.join(ROOT, "data", app, name)) as f:
        return json.load(f)

def clean_reason(reason):
    """Split the dismissal reason into the claim and its caveat."""
    claim, _, caveat = reason.partition("; caveat: ")
    return claim.strip(), caveat.strip()

def naive_lines(verdict, dismissal, claim, pkg):
    if dismissal == "dismissed":
        scan = "not in the dependency tree: %s is neither imported by the app nor declared by anything the app imports" % pkg
    elif "vendored" in claim:
        scan = "not in the dependency tree: %s is bundled inside another package, so no lockfile names it" % pkg
    elif verdict == "NOT_IMPORTED":
        scan = "reports it: %s is in the tree, but nothing in the app imports it" % pkg
    else:
        scan = "reports it: %s is in the tree" % pkg

    if dismissal == "dismissed":
        grep = "no file in the app mentions %s, so a text search finds nothing" % pkg
    elif "vendored" in claim:
        grep = "no file in the app mentions %s: the copy lives inside another package's source" % pkg
    elif verdict == "NOT_IMPORTED":
        grep = "no file in the app mentions %s, so a text search finds nothing" % pkg
    elif verdict == "REACHABLE":
        grep = "finds an import of %s, not the call path to the vulnerable function" % pkg
    else:
        grep = "finds the import of %s; cannot say whether the vulnerable function is called" % pkg
    return scan, grep

def main():
    frozen = json.load(open(os.path.join(ROOT, "results", "frozen.json")))
    fz = {a["app"]: a for a in frozen["apps"]}
    out_apps = []
    total = 0
    for app, repo, ref in APPS:
        audit = load(app, "audit.json")
        dis = {r["advisory"] + "|" + r["package"]: r for r in load(app, "dismissal.json")["rows"]}
        rows = []
        for r in sorted(audit, key=lambda x: (x["verdict"] != "REACHABLE", x["package"], x["advisory"])):
            d = dis.get(r["advisory"] + "|" + r["package"], {})
            claim, caveat = clean_reason(d.get("reason", ""))
            scan, grep = naive_lines(r["verdict"], d.get("dismissal", ""), claim, r["package"])
            path = []
            for hop in r.get("path") or []:
                path.append({
                    "from": hop["from"]["name"],
                    "fromFile": re.sub(r"^(app-|site/)", "", hop["from"]["path"]),
                    "fromLine": hop["from"].get("line"),
                    "to": hop["to"]["name"],
                    "toFile": re.sub(r"^(app-|site/)", "", hop["to"]["path"]),
                    "toLine": hop["to"].get("line"),
                    "edge": hop.get("edge"),
                    "callLine": (hop.get("call_line") or [None])[0],
                    "code": (hop.get("code") or "").strip(),
                    "reason": hop.get("reason"),
                })
            rows.append({
                "pkg": r["package"],
                "ver": r["version"],
                "adv": r["advisory"],
                "sev": (r.get("severity") or "").title() or "Unknown",
                "sum": r.get("summary") or "",
                "sym": r.get("symbol") or "",
                "syms": r.get("symbols") or [],
                "symSrc": r.get("symbol_source") or "",
                "verdict": r["verdict"],
                "entries": r.get("entries") or 0,
                "entrySrc": r.get("entry_source") or "",
                "endpoint": r.get("endpoint"),
                "hops": r.get("hops") or 0,
                "fixed": r.get("fixed") or [],
                "url": r.get("url") or "",
                "dismissed": d.get("dismissal") == "dismissed",
                "claim": claim,
                "caveat": caveat,
                "scan": scan,
                "grep": grep,
                "path": path,
            })
        a = fz[app]
        out_apps.append({
            "name": app,
            "repo": repo,
            "ref": ref,
            "split": a["split"],
            "findings": a["findings"],
            "dismissed": a["dismissal"].get("dismissed", 0),
            "reachable": a["reachable"],
            "rows": rows,
        })
        total += len(rows)

    gold = json.load(open(os.path.join(ROOT, "results", "gold_scores.json")))
    data = {
        "generated": frozen["generated_at"],
        "selfgraph": frozen["selfgraph_commit"][:7],
        "store": frozen["store"],
        "apps": out_apps,
        "totals": {
            "findings": total,
            "dismissed": sum(a["dismissed"] for a in out_apps),
            "reachable": sum(a["reachable"] for a in out_apps),
            "retrievalPrecision": round(gold["retrieval"]["precision"], 3),
            "goldRows": len(json.load(open(os.path.join(ROOT, "results", "gold_sheet.json")))),
        },
    }
    dest = os.path.join(ROOT, "web", "data.js")
    with open(dest, "w") as f:
        f.write("window.RP=")
        json.dump(data, f, separators=(",", ":"))
        f.write(";\n")
    print("apps", len(out_apps), "rows", total, "bytes", os.path.getsize(dest))
    print("reachable rows", sum(len([r for r in a["rows"] if r["verdict"] == "REACHABLE"]) for a in out_apps))

main()
