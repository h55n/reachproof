"""Cross-package edges for JavaScript.

The code index resolves calls inside a package but not from an app into a dependency: `node_modules` is skipped
by the index, and `require('lodash')` does not bind to a second root that merely declares `name: lodash`.
So we read the app's own require/import bindings and connect the call sites the index already recorded
(`callsite:<file>:_.merge`) to the declaration of that member in the dependency's source.
"""
from __future__ import annotations
import os, re

REQ = re.compile(r"""(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*require\(\s*['"]([^'"]+)['"]\s*\)""")
REQ_DESTRUCT = re.compile(r"""(?:const|let|var)\s*\{([^}]+)\}\s*=\s*require\(\s*['"]([^'"]+)['"]\s*\)""")
IMPORT = re.compile(r"""import\s+([A-Za-z_$][\w$]*)\s*(?:,\s*\{[^}]*\})?\s+from\s+['"]([^'"]+)['"]""")
IMPORT_NAMED = re.compile(r"""import\s+\{([^}]+)\}\s+from\s+['"]([^'"]+)['"]""")

def bindings(app_root: str) -> dict[str, dict[str, str]]:
    """file -> {local name: package}"""
    out: dict[str, dict[str, str]] = {}
    for dirpath, dirnames, filenames in os.walk(app_root):
        dirnames[:] = [d for d in dirnames if d not in {".git", "node_modules", "dist", "build"}]
        for name in filenames:
            if not name.endswith((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")):
                continue
            p = os.path.join(dirpath, name)
            text = open(p, encoding="utf-8", errors="replace").read()
            found: dict[str, str] = {}
            for m in REQ.finditer(text):
                found[m.group(1)] = m.group(2)
            for m in REQ_DESTRUCT.finditer(text):
                for part in m.group(1).split(","):
                    local = part.split(":")[-1].strip()
                    if local:
                        found[local] = m.group(2)
            for m in IMPORT.finditer(text):
                found[m.group(1)] = m.group(2)
            for m in IMPORT_NAMED.finditer(text):
                for part in m.group(1).split(","):
                    local = part.split(" as ")[-1].strip()
                    if local:
                        found[local] = m.group(2)
            if found:
                out[os.path.relpath(p, app_root)] = found
    return out

def package_dir(site_root: str, pkg: str) -> str | None:
    """Where a staged npm package's source lives."""
    cand = os.path.join(site_root, pkg.replace("@", "").replace("/", "__"))
    if os.path.isdir(cand):
        return cand
    cand = os.path.join(site_root, pkg.split("/")[-1])
    return cand if os.path.isdir(cand) else None

def facts(app_root: str, site_root: str, nodes: dict, file_to_path) -> dict:
    """file_to_path(rel) -> the source id prefix the graph used for that app file."""
    binds = bindings(app_root)
    by_member: dict[str, list[str]] = {}
    for nid, n in nodes.items():
        if n.get("type") in ("Function", "Method", "Class") and n.get("path", "").startswith(site_root.split("/")[-1] + "/"):
            by_member.setdefault((n.get("name") or "").split(".")[-1], []).append(nid)
    callsites: dict[str, list[tuple[str, str]]] = {}
    for nid, n in nodes.items():
        if n.get("type") == "CallSite":
            callsites.setdefault(n.get("path") or "", []).append((nid, n.get("name") or ""))
    relations = []
    for rel, b in binds.items():
        prefix = file_to_path(rel)
        for callsite_id, callee in callsites.get(prefix, []):
            if "." not in callee:
                continue
            head, member = callee.rsplit(".", 1)
            pkg = b.get(head)
            if not pkg:
                continue
            for target in by_member.get(member, []):
                relations.append({"from_entity": callsite_id, "type": "JS_IMPORT_CALL", "to_entity": target,
                                  "properties": {"package": pkg, "callee": callee}})
    return {"relations": relations}
