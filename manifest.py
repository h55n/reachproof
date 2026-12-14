"""Parse dependency manifests into (ecosystem, name, version) pins."""
from __future__ import annotations
import json, os, re, sys

REQ = re.compile(r'^([A-Za-z0-9_.\-]+)\s*==\s*([^\s;#]+)')

def _read_requirements(path: str, seen: set[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    path = os.path.abspath(path)
    if path in seen or not os.path.exists(path):
        return out
    seen.add(path)
    for raw in open(path, encoding="utf-8", errors="replace"):
        line = raw.split("#")[0].strip()
        if not line:
            continue
        if line.startswith("-r") or line.startswith("--requirement"):
            target = line.split(None, 1)[1] if " " in line else line[2:]
            out.update(_read_requirements(os.path.join(os.path.dirname(path), target.strip()), seen))
            continue
        m = REQ.match(line)
        if m:
            out[m.group(1).lower()] = m.group(2)
    return out

def parse_requirements(path: str) -> dict[str, str]:
    return _read_requirements(path, set())

def parse_package_json(path: str) -> dict[str, str]:
    """Exact pins only: package-lock v2/v3 packages, else dependency ranges that are exact."""
    d = os.path.dirname(os.path.abspath(path)) if os.path.isfile(path) else path
    out: dict[str, str] = {}
    lock = os.path.join(d, "package-lock.json")
    if os.path.exists(lock):
        data = json.load(open(lock))
        for key, meta in (data.get("packages") or {}).items():
            if not key.startswith("node_modules/"):
                continue
            name = key.split("node_modules/")[-1]
            if meta.get("version"):
                out[name] = meta["version"]
        if out:
            return out
    pj = os.path.join(d, "package.json")
    if os.path.exists(pj):
        data = json.load(open(pj))
        for field in ("dependencies", "devDependencies"):
            for name, rng in (data.get(field) or {}).items():
                m = re.fullmatch(r'=?v?(\d+\.\d+\.\d+[\w.\-+]*)', rng.strip())
                if m:
                    out[name] = m.group(1)
    return out

def pins_for(root: str) -> list[tuple[str, str, str]]:
    """Return [(ecosystem, name, version)] for a repository root."""
    pins: dict[tuple[str, str], str] = {}
    req = os.path.join(root, "requirements.txt")
    if os.path.exists(req):
        for name, ver in parse_requirements(req).items():
            pins[("PyPI", name)] = ver
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [x for x in dirnames if x not in {".git", "node_modules", "vendor", ".venv"}]
        for f in filenames:
            if f.startswith("requirements") and f.endswith(".txt") and os.path.join(dirpath, f) != req:
                for name, ver in parse_requirements(os.path.join(dirpath, f)).items():
                    pins.setdefault(("PyPI", name), ver)
        if "package.json" in filenames:
            for name, ver in parse_package_json(dirpath).items():
                pins.setdefault(("npm", name), ver)
    return [(eco, name, ver) for (eco, name), ver in sorted(pins.items())]

if __name__ == "__main__":
    for row in pins_for(sys.argv[1]):
        print(*row)
