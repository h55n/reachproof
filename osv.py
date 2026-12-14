"""OSV: which advisories hit a pinned version, and what function each one names."""
from __future__ import annotations
import json, os, re, urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "https://api.osv.dev/v1"
from paths import CACHE
os.makedirs(CACHE, exist_ok=True)

# a callable named in advisory prose, e.g. "bleach.clean(" or "urllib3.PoolManager("
CALL = re.compile(r'\b([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*){1,3})\s*\(')
FUNC = re.compile(r'(?:function|method)\s+`?([A-Za-z_][A-Za-z0-9_.]*[A-Za-z0-9_])`?', re.I)

def _post(url: str, payload: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))

def query_batch(pins: list[tuple[str, str, str]]) -> dict[tuple[str, str], list[str]]:
    """pins -> {(ecosystem, name): [advisory id]}"""
    out: dict[tuple[str, str], list[str]] = {}
    for i in range(0, len(pins), 500):
        chunk = pins[i:i + 500]
        payload = {"queries": [{"package": {"name": n, "ecosystem": e}, "version": v} for e, n, v in chunk]}
        res = _post(f"{API}/querybatch", payload)
        for (eco, name, _v), r in zip(chunk, res.get("results", [])):
            out[(eco, name)] = [x["id"] for x in r.get("vulns", [])]
    return out

def fetch(vuln_id: str) -> dict:
    path = os.path.join(CACHE, f"{vuln_id}.json")
    if os.path.exists(path):
        return json.load(open(path))
    data = json.load(urllib.request.urlopen(f"{API}/vulns/{vuln_id}", timeout=60))
    json.dump(data, open(path, "w"))
    return data

def fetch_many(ids: list[str]) -> dict[str, dict]:
    with ThreadPoolExecutor(8) as ex:
        return dict(zip(ids, ex.map(fetch, ids)))

def fixed_versions(vuln: dict, eco: str, name: str) -> list[str]:
    fixed: list[str] = []
    for a in vuln.get("affected", []):
        pkg = a.get("package", {})
        if pkg.get("ecosystem") != eco or (pkg.get("name") or "").lower() != name.lower():
            continue
        for r in a.get("ranges", []):
            for ev in r.get("events", []):
                if "fixed" in ev:
                    fixed.append(ev["fixed"])
    return sorted(set(fixed))

def import_names(eco: str, name: str) -> set[str]:
    """The names an app would import or require for this package."""
    base = name.lower()
    names = {base, base.replace("-", "_"), base.replace("_", "-")}
    if eco == "npm":
        names = {name, name.split("/")[-1]}
    return names

def symbols(vuln: dict, eco: str, name: str) -> tuple[list[str], str]:
    """Function-level symbols the advisory names, filtered to the vulnerable package.

    Returns (symbols, provenance) where provenance is "osv-structured", "advisory-text", or "".
    """
    names = import_names(eco, name)
    found: list[str] = []
    for a in vuln.get("affected", []):
        pkg = a.get("package", {})
        if pkg.get("ecosystem") != eco or (pkg.get("name") or "").lower() != name.lower():
            continue
        for imp in ((a.get("ecosystem_specific") or {}).get("imports") or []):
            for s in imp.get("symbols") or []:
                found.append(s)
        for key in ("affected_functions", "functions", "symbols"):
            for s in ((a.get("database_specific") or {}).get(key) or []):
                found.append(s)
    if found:
        return sorted(set(found)), "osv-structured"
    prose = (vuln.get("summary") or "") + " " + (vuln.get("details") or "")
    cand = {m.group(1) for m in CALL.finditer(prose)} | {m.group(1) for m in FUNC.finditer(prose)}
    keep = set()
    for c in cand:
        head = c.split(".")[0].lower()
        if head in names:
            keep.add(c)
    return sorted(keep), ("advisory-text" if keep else "")

def severity(vuln: dict) -> str:
    ds = vuln.get("database_specific") or {}
    if ds.get("severity"):
        return str(ds["severity"]).upper()
    sev = vuln.get("severity") or []
    for s in sev:
        if s.get("score"):
            return s["score"]
    return ""
