"""Fail-closed check: a graph is usable only if the index and the advisory layer both landed.

A timed-out build leaves a half-built Kuzu database that still answers queries with plausible but wrong
verdicts, so every run ends here and the pipeline stops if any check fails.
"""
from __future__ import annotations
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from selfgraph import SelfGraph
import graphstore
from paths import data as data_path

EXPECT = {"CALLS": 1, "DEPENDS_ON": 1, "AFFECTS": 1}

async def check(db: str, app_root: str, findings_path: str, min_files: int = 1) -> dict:
    findings = json.load(open(findings_path))
    async with graphstore.open_graph(db) as g:
        counts, edges = await build_stats(g)
        if graphstore.kind() == "hydradb":
            sources = [r["sid"] for r in (await g.run_cypher("MATCH (n:File) RETURN n.sid AS sid")).rows]
            advisories = {r["sid"] for r in (await g.run_cypher("MATCH (n:Advisory) RETURN n.sid AS sid")).rows}
        else:
            sources = [r["id"] for r in (await g.run_cypher(
                "MATCH (a:N) WHERE a.label='Source' RETURN a.id AS id")).rows]
            advisories = {r["id"] for r in (await g.run_cypher(
                "MATCH (a:N) WHERE a.label='Entity' AND a.id STARTS WITH 'advisory:' RETURN a.id AS id")).rows}
    app_prefix = os.path.basename(app_root) + "/"
    app_sources = [s for s in sources if s.startswith(("source:" + app_prefix, "file:" + app_prefix))]
    problems = []
    has_routes = any("route(" in open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
                     for dp, _dn, fn in os.walk(app_root) for f in fn if f.endswith(".py"))
    expect = dict(EXPECT)
    if has_routes:
        expect["EXPOSES"] = 1
    for name, floor in expect.items():
        if edges.get(name, 0) < floor:
            problems.append(f"edge {name} missing (found {edges.get(name, 0)})")
    if len(app_sources) < min_files:
        problems.append(f"app sources {len(app_sources)} < {min_files}: index incomplete")
    if len(advisories) < len({f["advisory"].lower() for f in findings["findings"]}):
        problems.append(f"advisories {len(advisories)} < findings {len({f['advisory'].lower() for f in findings['findings']})}")
    return {"ok": not problems, "problems": problems, "nodes": counts, "edges": edges,
            "app_sources": len(app_sources), "advisories": len(advisories)}

async def build_stats(g):
    import build
    return await build.stats(g)

if __name__ == "__main__":
    db, app_root = sys.argv[1], sys.argv[2]
    fp = sys.argv[3] if len(sys.argv) > 3 else data_path("findings.json")
    res = asyncio.run(check(db, app_root, fp))
    print(json.dumps(res, indent=1))
    if not res["ok"]:
        print("FAIL-CLOSED: graph not usable, stopping", file=sys.stderr)
        sys.exit(2)
