"""Step 1: manifest -> OSV -> findings.json (one row per advisory that hits a pinned version)."""
from __future__ import annotations
import json, os, sys
import manifest, osv
from paths import data as data_path

def scan(root: str, include_dev: bool = True, pins: list[tuple[str, str, str]] | None = None) -> dict:
    pins = pins or manifest.pins_for(root)
    if not pins:
        # No exact pins: resolve the app's ranges to the versions current at its commit (see resolve.py).
        import resolve
        pins = [(eco, name, ver) for eco, name, ver, _prov in resolve.closure(root)]
    if include_dev:
        dev = os.path.join(root, "requirements", "dev.txt")
        if os.path.exists(dev):
            for name, ver in manifest.parse_requirements(dev).items():
                if not any(p[0] == "PyPI" and p[1] == name for p in pins):
                    pins.append(("PyPI", name, ver))
    import vendored
    from paths import SITE
    for v in vendored.find(SITE):
        pins.append(("PyPI", v["package"], v["version"]))
        print(f"  vendored copy: {v['package']} {v['version']} inside {v['inside']} ({v['path']})")
    pins = sorted(set(pins))
    hits = osv.query_batch(pins)
    ids = sorted({i for v in hits.values() for i in v})
    vulns = osv.fetch_many(ids)
    findings = []
    vend = {v["package"].lower(): v for v in vendored.find(SITE)}
    for (eco, name), vids in sorted(hits.items()):
        version = dict(((e, n), v) for e, n, v in pins)[(eco, name)]
        for vid in vids:
            v = vulns[vid]
            syms, prov = osv.symbols(v, eco, name)
            findings.append({
                "ecosystem": eco, "package": name, "version": version, "advisory": vid,
                "aliases": v.get("aliases") or [], "summary": v.get("summary") or "",
                "severity": osv.severity(v), "fixed": osv.fixed_versions(v, eco, name),
                "symbols": syms, "symbol_source": prov,
                "vendored_inside": (vend.get(name.lower()) or {}).get("inside", ""),
                "url": f"https://osv.dev/vulnerability/{vid}",
            })
    return {"root": root, "pins": len(pins), "packages_flagged": len(hits) and sum(1 for v in hits.values() if v),
            "advisories": len(findings), "findings": findings}

if __name__ == "__main__":
    root = sys.argv[1]
    data = scan(root)
    out = sys.argv[2] if len(sys.argv) > 2 else data_path("findings.json")
    json.dump(data, open(out, "w"), indent=1)
    print(f"pins={data['pins']} advisories={data['advisories']}")
    for f in data["findings"]:
        if f["symbols"]:
            print(f"{f['package']}=={f['version']} {f['advisory']} {f['symbols']} [{f['symbol_source']}]")
