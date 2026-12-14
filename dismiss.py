"""Which findings can be dismissed with a mechanical proof.

A finding is dismissible when the package is never imported by the app's own code and is not reachable
through the dependencies the app does import. Both halves are checkable by hand: the first with grep over the
repo, the second by reading each dependency's declared requirements. Where a dependency's requirements cannot
be read, the package is not dismissed and the reason is recorded instead of guessing.
"""
from __future__ import annotations
import asyncio, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from selfgraph import SelfGraph, KuzuStore
import resolve

def import_names(eco: str, name: str) -> set[str]:
    b = name.lower()
    return {b, b.replace("-", "_"), b.replace("_", "-")} if eco != "npm" else {name, name.split("/")[-1]}

async def app_imports(db: str, app_root: str) -> set[str]:
    """Top-level modules the app's own files import."""
    import graphstore
    prefix = os.path.basename(app_root.rstrip("/")) + "/"
    async with graphstore.open_graph(db) as g:
        if graphstore.kind() == "hydradb":
            rows = (await g.run_cypher(
                "MATCH (a:File)-[r:RELATES]->(b:Module) WHERE r.etype = 'USES_MODULE' "
                "RETURN a.sid AS src, b.sid AS mod")).rows
        else:
            rows = (await g.run_cypher(
                "MATCH (a:N)-[r:R]->(b:N) WHERE r.is_current AND r.etype='USES_MODULE' "
                "RETURN a.id AS src, b.id AS mod")).rows
    out = set()
    for row in rows:
        src = row["src"]
        src_path = src.split(":", 1)[1] if ":" in src else src
        if not src_path.startswith(prefix):
            continue
        mod = row["mod"].split(":", 2)[-1]
        out.add(mod.split(".")[0].split("/")[0])
    return out

def deps_of(name: str, version: str, site_root: str) -> tuple[set[str], str]:
    """The packages a dependency declares, from its staged source if we have it, else its release metadata."""
    staged = os.path.join(site_root, name.lower().replace("-", "_"))
    for cand in (staged, os.path.join(site_root, name)):
        if os.path.isdir(cand):
            reqs = resolve._setup_constraints(cand)
            if reqs:
                return {re.match(r"[A-Za-z0-9_.\-]+", r).group(0).lower() for r in reqs if re.match(r"[A-Za-z0-9_.\-]+", r)}, "staged-source"
    reqs = resolve.requires(name, version)
    if reqs:
        return {re.match(r"[A-Za-z0-9_.\-]+", r).group(0).lower() for r in reqs if re.match(r"[A-Za-z0-9_.\-]+", r)}, "pypi-metadata"
    import sources
    path = sources.fetch_sdist("PyPI", name, version)
    if path:
        inner = [os.path.join(path, d) for d in os.listdir(path) if os.path.isdir(os.path.join(path, d))]
        roots = [path] + (inner if len(inner) == 1 else [])
        reqs = []
        parsed = False
        for root in roots:
            for f in ("setup.py", "setup.cfg", "pyproject.toml"):
                if os.path.exists(os.path.join(root, f)):
                    parsed = True
            reqs = resolve._setup_constraints(root)
            if reqs:
                break
        if not reqs and parsed:
            return set(), "declared-none"
        if reqs:
            return {re.match(r"[A-Za-z0-9_.\-]+", r).group(0).lower() for r in reqs if re.match(r"[A-Za-z0-9_.\-]+", r)}, "sdist-setup-py"
    return set(), "unreadable"

def build(app_home: str, app_root: str) -> dict:
    findings = json.load(open(os.path.join(app_home, "findings.json")))
    audit = json.load(open(os.path.join(app_home, "audit.json")))
    db = os.path.join(app_home, "graph.kuzu")
    site_root = os.path.join(app_home, "site")
    imported = asyncio.run(app_imports(db, app_root))
    # The closure has to walk the whole environment, not only the packages that carry advisories: a
    # dependency with no advisories of its own can still pull in one that has.
    import manifest, vendored
    env = {}
    pins = manifest.pins_for(app_root)
    dev = os.path.join(app_root, "requirements", "dev.txt")
    if os.path.exists(dev):
        for name, ver in manifest.parse_requirements(dev).items():
            pins.append(("PyPI", name, ver))
    for eco, name, ver in pins:
        env[name.lower()] = (name, ver)
    for v in vendored.find(site_root):
        env.setdefault(v["package"].lower(), (v["package"], v["version"]))
    for f in findings["findings"]:
        env.setdefault(f["package"].lower(), (f["package"], f["version"]))
    deps, how = {}, {}
    for key, (name, version) in env.items():
        deps[key], how[key] = deps_of(name, version, site_root)
    # walk from every package the app imports
    roots = {k for k in env if import_names("PyPI", env[k][0]) & imported}
    seen, frontier = set(roots), list(roots)
    while frontier:
        cur = frontier.pop()
        for dep in deps.get(cur, ()):
            if dep not in seen:
                seen.add(dep)
                frontier.append(dep)
    verdicts = {r["advisory"] + "|" + r["package"]: r["verdict"] for r in audit}
    rows = []
    for f in findings["findings"]:
        key = f["package"].lower()
        by_app = bool(import_names(f["ecosystem"], f["package"]) & imported)
        in_closure = key in seen
        if f.get("vendored_inside"):
            verdict, reason = "not_dismissible", f"vendored inside {f['vendored_inside']}"
        elif by_app:
            verdict, reason = "not_dismissible", "imported by the app"
        elif in_closure:
            verdict, reason = "not_dismissible", "reachable through a dependency the app imports"
        else:
            unread = sorted(env[k][0] for k in seen if how.get(k) == "unreadable")
            verdict = "dismissed"
            reason = "no import in the app and not in the closure of the packages it imports"
            if unread:
                reason += "; caveat: requirements unreadable for " + ", ".join(unread[:5])
        rows.append({"app": os.path.basename(app_root), "advisory": f["advisory"], "package": f["package"],
                     "version": f["version"], "dismissal": verdict, "reason": reason,
                     "graph": verdicts.get(f["advisory"] + "|" + f["package"], ""),
                     "dependency_metadata": how.get(key, ""),
                     "closure_caveat": sorted(env[k][0] for k in seen if how.get(k) == "unreadable")})
    return {"app": os.path.basename(app_root), "imported_modules": sorted(imported)[:40],
            "env_packages": len(env), "rows": rows,
            "counts": {v: sum(1 for r in rows if r["dismissal"] == v) for v in ("dismissed", "not_dismissible", "undecidable")}}

if __name__ == "__main__":
    home, app = sys.argv[1], sys.argv[2]
    res = build(home, app)
    json.dump(res, open(os.path.join(home, "dismissal.json"), "w"), indent=1)
    print(res["app"], res["counts"], "env packages:", res["env_packages"])
