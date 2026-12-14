"""Assemble vendored package sources into one importable tree so the code index can resolve across packages."""
from __future__ import annotations
import json, os, shutil, sys

from paths import VENDOR, SITE, data
HERE = os.path.dirname(os.path.abspath(__file__))

def _inner(root: str) -> str:
    entries = [os.path.join(root, d) for d in os.listdir(root)]
    dirs = [d for d in entries if os.path.isdir(d)]
    return dirs[0] if len(dirs) == 1 else root

NOISE = {"tests", "test", "testing", "examples", "example", "docs", "doc", "scripts", "bin",
         "dummyserver", "contrib_tests", "build", "dist"}

def _importable(root: str) -> list[str]:
    found: list[str] = []
    for base in (root, os.path.join(root, "src"), os.path.join(root, "lib")):
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            p = os.path.join(base, name)
            if os.path.isdir(p) and (os.path.exists(os.path.join(p, "__init__.py")) or
                                     os.path.exists(os.path.join(p, "__init__.pyi"))):
                found.append(p)
            elif os.path.isfile(p) and name.endswith(".py"):
                found.append(p)
    return found

def build_site(only: list[str] | None = None) -> dict:
    if os.path.isdir(SITE):
        shutil.rmtree(SITE)
    os.makedirs(SITE)
    out: dict[str, dict] = {}
    for entry in sorted(os.listdir(VENDOR)):
        vdir = os.path.join(VENDOR, entry)
        if not os.path.isdir(vdir) or entry.startswith("_"):
            continue
        root = _inner(vdir)
        parts = entry.split("-")
        eco = parts[0]
        version = parts[-1]
        name = "-".join(parts[1:-1])
        if only is not None and name.lower() not in {o.lower() for o in only}:
            continue
        copies = []
        importables = _importable(root)
        dirs = [p for p in importables if os.path.isdir(p) and os.path.basename(p).lower() not in NOISE]
        chosen = dirs or importables
        for src in chosen:
            dest = os.path.join(SITE, os.path.basename(src))
            if os.path.exists(dest):
                continue
            if os.path.isdir(src):
                shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            else:
                shutil.copy2(src, dest)
            copies.append(os.path.basename(src))
        if copies:
            out[name] = {"ecosystem": eco, "version": version, "source": root, "imports": copies}
    json.dump(out, open(data("site.json"), "w"), indent=1)
    return out

def wanted_from_findings() -> list[str]:
    """Stage only the packages whose advisories name a function: the only ones we need source for."""
    import json
    try:
        d = json.load(open(data("findings.json")))
    except OSError:
        return []
    return sorted({f["package"] for f in d["findings"] if f["symbols"]})

if __name__ == "__main__":
    only = sys.argv[1:] if len(sys.argv) > 1 else wanted_from_findings()
    m = build_site(only)
    print(f"{len(m)} packages staged into {SITE}")
    for k, v in m.items():
        print(" ", k, v["version"], v["imports"])
