"""Compare how each method dismisses the same findings."""
from __future__ import annotations
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baseline, vector_rag

HERE = os.path.dirname(os.path.abspath(__file__))
APPS = [(a["name"], a["path"], os.path.join(HERE, "data", a["name"])) for a in __import__("split").apps("all")]

def run():
    rows = []
    for name, root, home in APPS:
        site = os.path.join(home, "site")
        extra = [site] if os.path.isdir(site) else []
        docs = baseline.corpus(root, extra)
        bm = baseline.BM25(docs)
        vec = vector_rag.TfidfIndex(docs)
        text_all = "\n".join(t for _p, t in docs)
        dpath = os.path.join(home, "dismissal.json")
        if not os.path.exists(dpath):
            print(f"  ! {name}: no dismissal.json, skipped", file=sys.stderr)
            continue
        dis = json.load(open(dpath))
        audit = {r["advisory"] + "|" + r["package"]: r for r in json.load(open(os.path.join(home, "audit.json")))}
        for r in dis["rows"]:
            pkg = r["package"]
            names = sorted({pkg.lower(), pkg.lower().replace("-", "_"), pkg.lower().replace("_", "-")})
            query = f"{pkg} vulnerability"
            hits = bm.search(query, k=5)
            vhits = vec.search(query, k=5)
            pat = re.compile(r"\b" + "|".join(re.escape(n) for n in names) + r"\b")
            retrieval_dismiss = not any(pat.search(t) for _p, t, _s in hits)
            vector_dismiss = not any(pat.search(t) for _p, t, _s in vhits)
            a = audit.get(r["advisory"] + "|" + pkg, {})
            rows.append({"app": name, "advisory": r["advisory"], "package": pkg,
                         "graph": r["dismissal"], "graph_verdict": a.get("verdict", ""),
                         "presence": "not_dismissed",
                         "retrieval": "dismissed" if retrieval_dismiss else "not_dismissed",
                         "vector_rag": "dismissed" if vector_dismiss else "not_dismissed",
                         "in_app_text": bool(re.search(r"\b" + "|".join(re.escape(n) for n in names) + r"\b", text_all))})
    results = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
    os.makedirs(results, exist_ok=True)
    json.dump(rows, open(os.path.join(results, "dismissal_bench.json"), "w"), indent=1)
    from collections import Counter
    for app in [a[0] for a in APPS]:
        sub = [r for r in rows if r["app"] == app]
        g = sum(1 for r in sub if r["graph"] == "dismissed")
        b1 = sum(1 for r in sub if r["retrieval"] == "dismissed")
        v = sum(1 for r in sub if r["vector_rag"] == "dismissed")
        print(f"{app:16s} findings={len(sub):4d} graph={g:3d} bm25={b1:3d} vector_rag={v:3d} presence=0")
    print("total", len(rows), dict(Counter(r["graph"] for r in rows)), dict(Counter(r["retrieval"] for r in rows)))
    over = [r for r in rows if r["retrieval"] == "dismissed" and r["graph"] != "dismissed"]
    under = [r for r in rows if r["graph"] == "dismissed" and r["retrieval"] != "dismissed"]
    print(f"retrieval dismisses what the graph keeps: {len(over)}   graph dismisses what retrieval keeps: {len(under)}")
    from collections import Counter as _C
    print("  by package:", _C(r["package"] for r in over).most_common(5))

if __name__ == "__main__":
    run()
