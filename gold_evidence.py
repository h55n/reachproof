"""Print, for each gold-sheet row, the decisive evidence a human reads to label it."""
from __future__ import annotations
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import split as splitmod, dismiss, manifest, vendored

def app_import_hits(app_root: str, pkg: str, names: list[str]) -> list[str]:
    pat = re.compile(r"^\s*(?:import|from)\s+(" + "|".join(re.escape(n) for n in names) + r")\b", re.M)
    hits = []
    for dp, dn, fns in os.walk(app_root):
        dn[:] = [d for d in dn if d not in {".git", "__pycache__", "node_modules"}]
        for f in fns:
            if not f.endswith(".py"):
                continue
            p = os.path.join(dp, f)
            for i, line in enumerate(open(p, encoding="utf-8", errors="replace"), 1):
                if pat.match(line):
                    hits.append(f"{os.path.relpath(p, app_root)}:{i}: {line.strip()[:80]}")
    return hits

_CACHE: dict = {}

def _env_for(app_root: str, site: str):
    key = (app_root, site)
    if key in _CACHE:
        return _CACHE[key]
    env = {}
    for eco, n, v in manifest.pins_for(app_root):
        env[n.lower()] = (n, v)
    dev = os.path.join(app_root, "requirements", "dev.txt")
    if os.path.exists(dev):
        for n, v in manifest.parse_requirements(dev).items():
            env[n.lower()] = (n, v)
    for v in vendored.find(site):
        env.setdefault(v["package"].lower(), (v["package"], v["version"]))
    imported = set()
    for dp, dn, fns in os.walk(app_root):
        dn[:] = [d for d in dn if d not in {".git", "__pycache__", "node_modules"}]
        for f in fns:
            if f.endswith(".py"):
                for line in open(os.path.join(dp, f), encoding="utf-8", errors="replace"):
                    m = re.match(r"\s*(?:import|from)\s+([A-Za-z_][\w]*)", line)
                    if m:
                        imported.add(m.group(1).lower())
    deps = {}
    for k, (name, ver) in env.items():
        if dismiss.import_names("PyPI", name) & imported:
            deps[k] = dismiss.deps_of(name, ver, site)
    _CACHE[key] = (env, imported, deps)
    return _CACHE[key]

def closure_parents(app_root: str, site: str, target: str) -> list[str]:
    """Which imported package pulls the target in, one level deep."""
    env, imported, deps_by_pkg = _env_for(app_root, site)
    out = []
    for k, (deps, how) in deps_by_pkg.items():
        if target in deps:
            name, ver = env[k]
            out.append(f"{name}=={ver} requires {target} ({how})")
    return out

def main():
    rows = json.load(open(os.path.join(HERE, "results", "gold_sheet.json")))
    apps = {a["name"]: a for a in splitmod.apps("all")}
    for r in rows:
        app = apps[r["app"]]
        site = os.path.join(HERE, "data", r["app"], "site")
        names = sorted(dismiss.import_names("PyPI", r["package"]))
        hits = app_import_hits(app["path"], r["package"], names)
        parents = closure_parents(app["path"], site, r["package"].lower()) if r["graph"] != "dismissed" else []
        print(f"\n### {r['app']} | {r['package']}=={r['version']} | {r['advisory']} | bucket={r['bucket']} | graph={r['graph']} verdict={r['graph_verdict']}")
        r["app_imports"] = hits
        r["closure_parents"] = parents
        print(f"  app imports: {hits[:3] if hits else 'none'}")
        if parents:
            print(f"  closure parent: {parents[:2]}")
        if r.get("path"):
            for step in r["path"]:
                print(f"  path: {step['from']['path']}:{step['from']['line']} {step['from']['name']} -> {step['to']['path']}:{step['to']['line']} {step['to']['name']}")

if __name__ == "__main__":
    main()
    rows = json.load(open(os.path.join(HERE, "results", "gold_sheet.json")))
    json.dump(rows, open(os.path.join(HERE, "results", "gold_sheet.json"), "w"), indent=1)
