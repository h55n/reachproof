"""Copies of a package bundled inside another package.

requests 2.12.3 ships urllib3 inside `requests/packages/urllib3`. A manifest scanner cannot see that copy at
all: the package is not in the app's dependencies, it is inside one of them. The version comes from the
bundled copy's own __init__, so the advisory lookup is the same one a direct dependency would get.
"""
from __future__ import annotations
import os, re

VERSION = re.compile(r"""__version__\s*=\s*['"]([^'"]+)['"]""")
CONTAINERS = ("packages", "vendor", "vendored", "_vendor", "extern")

def find(site_root: str) -> list[dict]:
    out: list[dict] = []
    if not os.path.isdir(site_root):
        return out
    for top in sorted(os.listdir(site_root)):
        base = os.path.join(site_root, top)
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            if os.path.basename(dirpath) not in CONTAINERS:
                continue
            for child in sorted(dirnames):
                init = os.path.join(dirpath, child, "__init__.py")
                if not os.path.exists(init):
                    continue
                try:
                    text = open(init, encoding="utf-8", errors="replace").read(4000)
                except OSError:
                    continue
                m = VERSION.search(text)
                if m:
                    out.append({"package": child, "version": m.group(1), "inside": top,
                                "path": os.path.relpath(os.path.join(dirpath, child), site_root)})
    return out
