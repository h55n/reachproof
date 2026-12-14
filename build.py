"""Step 2: build the graph - the app's code, the resolved dependency sources, and the advisory layer."""
from __future__ import annotations
import asyncio, json, os, sys
sys.setrecursionlimit(3000)
from selfgraph import SelfGraph
import graphstore

from paths import SITE, data
HERE = os.path.dirname(os.path.abspath(__file__))
DB = data("graph.kuzu")

def supply_chain_facts(repo: str, findings: dict, site: dict) -> dict:
    entities: list[dict] = [{"id": "project:" + os.path.basename(repo), "type": "Project",
                             "name": os.path.basename(repo), "properties": {"root": repo}}]
    relations: list[dict] = []
    seen_pkgs, seen_vers, seen_adv = set(), set(), set()
    for f in findings["findings"]:
        eco, name, ver, adv = f["ecosystem"], f["package"], f["version"], f["advisory"]
        pid = f"package:{eco.lower()}:{name.lower()}"
        vid = f"packageversion:{eco.lower()}:{name.lower()}@{ver}"
        aid = f"advisory:{adv.lower()}"
        if pid not in seen_pkgs:
            seen_pkgs.add(pid)
            entities.append({"id": pid, "type": "Package", "name": name,
                             "properties": {"ecosystem": eco, "imports": site.get(name, {}).get("imports", [])}})
        if vid not in seen_vers:
            seen_vers.add(vid)
            entities.append({"id": vid, "type": "PackageVersion", "name": f"{name}=={ver}",
                             "properties": {"version": ver, "vendored": name in site}})
            relations.append({"from_entity": vid, "type": "INSTANCE_OF", "to_entity": pid})
            relations.append({"from_entity": "project:" + os.path.basename(repo), "type": "DEPENDS_ON", "to_entity": vid})
        if aid not in seen_adv:
            seen_adv.add(aid)
            entities.append({"id": aid, "type": "Advisory", "name": adv,
                             "properties": {"summary": f["summary"], "severity": f["severity"],
                                            "aliases": f["aliases"], "url": f["url"],
                                            "fixed": f["fixed"], "symbols": f["symbols"],
                                            "symbol_source": f["symbol_source"]}})
            relations.append({"from_entity": aid, "type": "AFFECTS", "to_entity": vid})
    return {"entities": entities, "relations": relations}

async def build(repo: str, findings_path: str = data("findings.json"), db: str = DB) -> dict:
    findings = json.load(open(findings_path))
    site = json.load(open(data("site.json")))
    if graphstore.kind() == "kuzu" and os.path.exists(db):
        import shutil; shutil.rmtree(db, ignore_errors=True)
    async with graphstore.open_graph(db) as g:
        r = await g.code.index([repo, SITE], languages=["python"],
                               ignore=["*.pyc", "__pycache__", "setup.py"])
        await g.insert.facts(supply_chain_facts(repo, findings, site))
        counts, edges = await stats(g)
    return {"db": db, "ok": True, "files": r.totals.files, "entities": r.totals.entities,
            "relations": r.totals.relations, "skipped": len(r.skipped), "nodes": counts, "edges": edges}

async def stats(g) -> tuple[dict, dict]:
    """Node counts per label and edge counts per relationship type, in a dialect both stores accept."""
    counts, edges = {}, {}
    if graphstore.kind() == "hydradb":
        for label in ("Function", "Method", "Class", "File", "Endpoint", "CallSite", "Module",
                      "Package", "PackageVersion", "Advisory", "Project"):
            try:
                counts[label] = (await g.run_cypher(f"MATCH (n:{label}) RETURN count(*) AS c")).rows[0]["c"]
            except Exception:
                pass
        for etype in ("CALLS", "CONSTRUCTS", "MODELLED_CALL", "EXPOSES", "CALL_SITE", "JS_IMPORT_CALL",
                      "CONTAINS", "IMPORTS", "USES_MODULE", "DEPENDS_ON", "AFFECTS", "INSTANCE_OF"):
            try:
                edges[etype] = (await g.run_cypher(
                    f"MATCH (a)-[r:RELATES]->(b) WHERE r.etype = '{etype}' RETURN count(*) AS c")).rows[0]["c"]
            except Exception:
                pass
        return counts, edges
    for row in (await g.run_cypher("MATCH (a:N) RETURN a.label AS l, count(*) AS c")).rows:
        counts[row["l"]] = row["c"]
    for row in (await g.run_cypher("MATCH (a:N)-[r:R]->(b:N) WHERE r.is_current RETURN r.etype AS t, count(*) AS c")).rows:
        edges[row["t"]] = row["c"]
    return counts, edges

def run_with_stack(fn, *a, **kw):
    """The resolver recurses on self-referential bindings in real packages; give it a deep stack."""
    import threading
    out: dict = {}
    def target():
        try:
            out["value"] = asyncio.run(fn(*a, **kw))
        except BaseException as exc:  # surfaced to the caller below
            out["error"] = exc
    threading.stack_size(256 * 1024 * 1024)
    t = threading.Thread(target=target)
    t.start(); t.join()
    if "error" in out:
        raise out["error"]
    return out["value"]

if __name__ == "__main__":
    repo = sys.argv[1] if len(sys.argv) > 1 else "/downloads/app-flasky"
    db = sys.argv[2] if len(sys.argv) > 2 else DB
    print(json.dumps(run_with_stack(build, repo, data("findings.json"), db), indent=1))
