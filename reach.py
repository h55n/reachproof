"""Step 3: reachability. Walk the call graph from every entrypoint to the function an advisory names."""
from __future__ import annotations
import json, os, re, sys
from collections import deque

from paths import SITE as SITE_ROOT
import os as _os
APP_ROOT = _os.environ.get("REACH_APP", "/downloads/app-flasky")
TRAVERSE = ("CALLS", "CONSTRUCTS", "MODELLED_CALL", "CALL_SITE", "JS_IMPORT_CALL")

def _node_doc(doc: str) -> dict:
    d = json.loads(doc)
    props = json.loads(d.get("properties_json") or "{}")
    return {"id": d["id"], "type": d.get("type"), "name": d.get("name"), "path": props.get("path"),
            "line": props.get("line"), "signature": props.get("signature"), "props": props}

def _rel_doc(doc: str) -> dict:
    d = json.loads(doc)
    return json.loads(d.get("properties_json") or "{}")

class Graph:
    def __init__(self, nodes: dict[str, dict], edges: dict[str, list[tuple[str, str, dict]]], reverse: dict[str, list[tuple[str, str, dict]]]):
        self.nodes, self.edges, self.reverse = nodes, edges, reverse
        self.entry_source = "routes"

    @classmethod
    async def load(cls, g) -> "Graph":
        nodes: dict[str, dict] = {}
        import graphstore
        if graphstore.kind() == "hydradb":
            return await cls._load_hydra(g)
        for row in (await g.run_cypher(
            "MATCH (a:N) WHERE a.label='Entity' RETURN a.id AS id, a.doc AS doc", max_rows=200_000)).rows:
            try:
                n = _node_doc(row["doc"])
            except Exception:
                continue
            if n["type"] in ("Function", "Method", "Class", "File", "Endpoint", "CallSite", "Module",
                             "Package", "PackageVersion", "Advisory"):
                nodes[n["id"]] = n
        edges: dict[str, list] = {}
        reverse: dict[str, list] = {}
        for row in (await g.run_cypher(
            "MATCH (a:N)-[r:R]->(b:N) WHERE r.is_current AND r.etype IN ['CALLS','CONSTRUCTS','MODELLED_CALL','EXPOSES','CALL_SITE','JS_IMPORT_CALL'] "
            "RETURN a.id AS s, b.id AS d, r.etype AS t, r.doc AS doc", max_rows=200_000)).rows:
            props = _rel_doc(row["doc"])
            edges.setdefault(row["s"], []).append((row["d"], row["t"], props))
            reverse.setdefault(row["d"], []).append((row["s"], row["t"], props))
        return cls(nodes, edges, reverse)

    def console_scripts(self) -> list[str]:
        """Functions a console script names, e.g. httpie = httpie.core:main."""
        found: list[str] = []
        for name in ("setup.py", "setup.cfg", "pyproject.toml"):
            path = os.path.join(APP_ROOT, name)
            if not os.path.exists(path):
                continue
            text = open(path, encoding="utf-8", errors="replace").read()
            for mod, func in re.findall(r"([A-Za-z_][\w.]*)\s*:\s*([A-Za-z_]\w*)", text):
                node = f"function:{APP_ROOT.rstrip('/').split('/')[-1]}/{mod.replace('.', '/')}.py:{func}"
                if node in self.nodes:
                    found.append(node)
        return sorted(set(found))

    @classmethod
    async def _load_hydra(cls, g) -> "Graph":
        """HydraDB stores one node label per entity type and one relationship type (RELATES) with r.etype."""
        nodes: dict[str, dict] = {}
        for label in ("Function", "Method", "Class", "File", "Endpoint", "CallSite", "Module",
                      "Package", "PackageVersion", "Advisory", "Project"):
            try:
                rows = (await g.run_cypher(f"MATCH (n:{label}) RETURN n.sid AS sid, n.doc AS doc")).rows
            except Exception:
                continue
            for row in rows:
                try:
                    n = _node_doc(row["doc"])
                except Exception:
                    continue
                nodes[n["id"]] = n
        edges: dict[str, list] = {}
        reverse: dict[str, list] = {}
        for etype in ("CALLS", "CONSTRUCTS", "MODELLED_CALL", "EXPOSES", "CALL_SITE", "JS_IMPORT_CALL"):
            try:
                rows = (await g.run_cypher(
                    f"MATCH (a)-[r:RELATES]->(b) WHERE r.etype = '{etype}' "
                    "RETURN a.sid AS s, b.sid AS d, r.doc AS doc")).rows
            except Exception:
                continue
            for row in rows:
                props = _rel_doc(row["doc"])
                edges.setdefault(row["s"], []).append((row["d"], etype, props))
                reverse.setdefault(row["d"], []).append((row["s"], etype, props))
        return cls(nodes, edges, reverse)

    def entries(self) -> list[str]:
        """Functions control can enter from outside: the handler side of every EXPOSES edge.

        An app with no routes (a CLI, a library, a service behind a framework we do not parse) still has an
        outside surface, so fall back to the app's own functions that nothing inside the app calls.
        """
        scripts = self.console_scripts()
        has_routes = any(t == "EXPOSES" for outs in self.edges.values() for (_d, t, _p) in outs)
        if scripts and not has_routes:
            # A console script is the app's real entry; a method that overrides a framework hook is also a
            # way in, and it is the only way when dispatch through an object attribute is dynamic.
            self.entry_source = "console_scripts+unreferenced"
            loose = self._unreferenced()
            return sorted(set(scripts) | set(loose))
        routed = sorted({s for s, outs in self.edges.items()
                         for (_d, t, _p) in outs if t == "EXPOSES" and self.nodes.get(s, {}).get("type") in ("Function", "Method")})
        if routed:
            self.entry_source = "routes"
            return routed
        self.entry_source = "unreferenced_functions"
        called = {dst for _a, outs in self.edges.items() for (dst, t, _p) in outs
                  if t in ("CALLS", "CONSTRUCTS", "MODELLED_CALL")}
        return self._unreferenced()

    def _unreferenced(self) -> list[str]:
        called = {dst for _a, outs in self.edges.items() for (dst, t, _p) in outs
                  if t in ("CALLS", "CONSTRUCTS", "MODELLED_CALL")}
        app_prefix = APP_ROOT.rstrip("/").split("/")[-1] + "/"
        loose = [nid for nid, n in self.nodes.items()
                 if n.get("type") in ("Function", "Method") and (n.get("path") or "").startswith(app_prefix) and nid not in called]
        # A program's own entry is a module-level function with a conventional name; a method that overrides a
        # framework hook also looks uncalled, and starting there would skip the app's real entry.
        named = [nid for nid in loose if "." not in (self.nodes[nid].get("name") or "")
                 and (self.nodes[nid].get("name") or "").lower() in ("main", "run", "cli", "start", "app")]
        return sorted(named or loose)

    def package_nodes(self, imports: list[str], vendored: bool = False) -> list[str]:
        prefixes = tuple(f"site/{i}/" for i in imports)
        out = []
        for nid, n in self.nodes.items():
            path = n.get("path") or ""
            if not path or n["type"] not in ("Function", "Method", "Class"):
                continue
            inside = any(f"/{i}/" in path for i in imports) if vendored else path.startswith(prefixes)
            if inside:
                out.append(nid)
        return out

    def module_imports(self, names: list[str]) -> list[str]:
        """Module nodes the app imports that stand for these packages.

        `from werkzeug.security import x` imports a submodule, so the node is module:python:werkzeug.security
        and an exact match on the package name would miss it.
        """
        out = []
        for nid in self.nodes:
            if not nid.startswith(("module:python:", "module:javascript:")):
                continue
            mod = nid.split(":", 2)[2]
            head = mod.split(".")[0].split("/")[0]
            if head in names:
                out.append(nid)
        return out

    def package_callsites(self, names: list[str]) -> list[str]:
        """Call sites in the app that name the package as their receiver, e.g. "bleach.clean"."""
        heads = set(names)
        out = []
        for nid, n in self.nodes.items():
            if n.get("type") != "CallSite":
                continue
            callee = (n.get("name") or "")
            if "." in callee and callee.split(".")[0] in heads:
                out.append(nid)
        return out

    def symbol_nodes(self, imports: list[str], symbol: str, vendored: bool = False) -> list[str]:
        """Declarations the symbol could name.

        With vendored=True the package is bundled inside another one (requests ships urllib3), so the path
        carries the host package's prefix and only the member name can be matched.
        """
        tail = symbol.split(".")[-1]
        prefixes = tuple(f"site/{i}/" for i in imports)
        exact, loose = [], []
        for nid, n in self.nodes.items():
            path = n.get("path") or ""
            inside = any(f"/{i}/" in path for i in imports) if vendored else path.startswith(prefixes)
            if not path or not inside or n["type"] not in ("Function", "Method", "Class"):
                continue
            name = (n["name"] or "").split(".")[-1]
            if name != tail:
                continue
            if n["type"] == "Class":
                loose.append(nid)
            elif (n["path"] or "").endswith("__init__.py"):
                exact.append(nid)             # a re-export in a package init
            else:
                exact.insert(0, nid)          # a definition in the module that owns it
        return exact or loose

    def bfs(self, starts: list[str], targets: set[str], max_depth: int = 16) -> list[tuple[str, str, str, dict]] | None:
        if not targets:
            return None
        prev: dict[str, tuple[str, str, dict]] = {}
        seen = set(starts)
        q = deque((s, 0) for s in starts)
        while q:
            cur, depth = q.popleft()
            if cur in targets:
                path = []
                node = cur
                while node in prev:
                    src, etype, props = prev[node]
                    path.append((src, node, etype, props))
                    node = src
                return list(reversed(path))
            if depth >= max_depth:
                continue
            for dst, etype, props in self.edges.get(cur, []):
                if etype not in TRAVERSE or dst in seen:
                    continue
                seen.add(dst)
                prev[dst] = (cur, etype, props)
                q.append((dst, depth + 1))
        return None

    def source_line(self, path: str, line: int) -> str:
        root = APP_ROOT if path.startswith(os.path.basename(APP_ROOT) + "/") else SITE_ROOT
        rel = path.split("/", 1)[1] if path.startswith(os.path.basename(APP_ROOT) + "/") else path.split("/", 1)[1]
        full = os.path.join(root, rel)
        try:
            with open(full, encoding="utf-8", errors="replace") as fh:
                for i, text in enumerate(fh, 1):
                    if i == line:
                        return text.rstrip()
        except OSError:
            return ""
        return ""

    def endpoint_for(self, handler_id: str) -> str | None:
        for dst, etype, _p in self.edges.get(handler_id, []):
            if etype == "EXPOSES":
                return dst
        return None

    def describe(self, node_id: str) -> dict:
        n = self.nodes.get(node_id, {"id": node_id})
        return {"id": node_id, "type": n.get("type"), "name": n.get("name"), "path": n.get("path"), "line": n.get("line")}
