"""Step 4: the query. For each advisory, can an entrypoint reach the function it names?"""
from __future__ import annotations
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from selfgraph import SelfGraph
import reach, graphstore

from paths import data
HERE = os.path.dirname(os.path.abspath(__file__))

def import_names(eco: str, name: str) -> list[str]:
    base = name.lower()
    if eco == "npm":
        return [name, name.split("/")[-1]]
    return sorted({base, base.replace("-", "_")})

def audit(gr: reach.Graph, findings: dict, site: dict) -> list[dict]:
    entries = gr.entries()
    out = []
    for f in findings["findings"]:
        names = [n for n in import_names(f["ecosystem"], f["package"]) if n in site or True]
        vendored = bool(f.get("vendored_inside"))
        pkg_nodes = gr.package_nodes(names, vendored=vendored)
        rec = {k: f[k] for k in ("package", "version", "advisory", "summary", "severity", "symbols", "symbol_source", "url", "fixed")}
        rec["entries"] = len(entries)
        rec["entry_source"] = gr.entry_source
        if not pkg_nodes:
            # No vendored source: answer the package-level question from the app's own call sites.
            # No vendored source. Importing a package is a file-level fact; whether a call lands inside it
            # cannot be claimed without its declarations, so the verdict stops at the import.
            imported = bool(gr.module_imports(names))
            if not imported:
                rec["verdict"] = "NOT_IMPORTED"
            elif f["symbols"]:
                rec["verdict"] = "IMPORTED_SYMBOL_UNPROVEN"
            else:
                rec["verdict"] = "IMPORTED_NO_SYMBOL"
            out.append(rec); continue
        target_sets = []
        if f["symbols"]:
            for sym in f["symbols"]:
                nodes = gr.symbol_nodes(names, sym, vendored=bool(f.get("vendored_inside")))
                if nodes:
                    target_sets.append((sym, set(nodes)))
        if target_sets:
            best = None
            for sym, targets in target_sets:
                path = gr.bfs(entries, targets)
                if path is not None and (best is None or len(path) < len(best[1])):
                    best = (sym, path)
            if best is not None:
                sym, path = best
                rec["verdict"] = "REACHABLE"
                rec["symbol"] = sym
                rec["path"] = [{
                    "from": gr.describe(a), "to": gr.describe(b), "edge": e,
                    "call_line": (p or {}).get("lines"), "reason": (p or {}).get("reason"),
                    "code": gr.source_line((gr.nodes.get(a) or {}).get("path") or "", ((p or {}).get("lines") or [0])[0]),
                } for a, b, e, p in path]
                rec["hops"] = len(path)
                rec["endpoint"] = gr.endpoint_for(path[0][0])
                out.append(rec); continue
        pkg_path = gr.bfs(entries, set(pkg_nodes))
        if pkg_path is not None:
            rec["verdict"] = "PACKAGE_REACHED_SYMBOL_UNPROVEN" if f["symbols"] else "PACKAGE_REACHED_NO_SYMBOL"
            rec["hops"] = len(pkg_path)
            rec["entered_at"] = gr.describe(pkg_path[-1][1])
        else:
            rec["verdict"] = "NOT_REACHED"
        out.append(rec)
    return out

async def main(db: str):
    findings = json.load(open(data("findings.json")))
    site = json.load(open(data("site.json")))
    async with graphstore.open_graph(db) as g:
        gr = await reach.Graph.load(g)
        results = audit(gr, findings, site)
    json.dump(results, open(data("audit.json"), "w"), indent=1)
    from collections import Counter
    print(Counter(r["verdict"] for r in results))
    for r in results:
        if r["verdict"] == "REACHABLE":
            ep = r.get("endpoint") or "entrypoint"
            print(f"\n{r['advisory']}  {r['package']}=={r['version']}  severity={r['severity']}  -> {r['symbol']}  ({r['hops']} hops from {ep})")
            for step in r["path"]:
                print(f"  {step['from']['path']}:{step['from']['line']} {step['from']['name']}"
                      f" --{step['edge']}--> {step['to']['path']}:{step['to']['line']} {step['to']['name']}")
                if step["code"]:
                    print(f"      {step['code'].strip()[:120]}")
    print("\n-- package reached, symbol not proven --")
    for r in results:
        if r["verdict"].startswith("PACKAGE_REACHED"):
            print(f"  {r['advisory']} {r['package']}=={r['version']} sym={r['symbols']} at {r['entered_at']['path']}:{r['entered_at']['line']}")

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/graph.kuzu"))
