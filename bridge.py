"""Modelled call edges for dispatch the parser cannot see: framework hooks that call a handler later.

db.event.listen(Model.attr, 'set', Handler) -> any code that assigns Model.attr calls Handler.
Recorded as MODELLED_CALL with the assignment line as evidence, so a reviewer can check the claim.
"""
from __future__ import annotations
import ast, os

def _qual(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return _qual(node.value) + "." + node.attr
    return ""

def scan(root: str):
    listeners, assignments = [], []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", "node_modules", "migrations", "tests"}]
        for name in filenames:
            if not name.endswith(".py"):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            try:
                tree = ast.parse(open(path, encoding="utf-8", errors="replace").read())
            except SyntaxError:
                continue
            func_stack: list[ast.AST] = []

            class V(ast.NodeVisitor):
                def visit_FunctionDef(self, node):
                    func_stack.append(node)
                    self.generic_visit(node)
                    func_stack.pop()
                visit_AsyncFunctionDef = visit_FunctionDef

                def visit_Call(self, node):
                    fn = _qual(node.func)
                    if fn.endswith("listen"):
                        args = node.args
                        if len(args) >= 3 and isinstance(args[1], ast.Constant) and args[1].value in ("set", "insert", "update"):
                            first, cls, attr = args[0], "", ""
                            if isinstance(first, ast.Attribute):
                                attr = first.attr
                                if isinstance(first.value, ast.Name):
                                    cls = first.value.id
                                elif isinstance(first.value, ast.Attribute):
                                    cls = first.value.attr
                            if cls:
                                listeners.append({"class": cls, "attr": attr, "handler": _qual(args[2]),
                                                  "file": rel, "line": node.lineno})
                    self.generic_visit(node)

                def visit_Assign(self, node):
                    for t in node.targets:
                        if isinstance(t, ast.Attribute) and func_stack:
                            receiver = ""
                            if isinstance(t.value, ast.Name):
                                receiver = t.value.id
                            elif isinstance(t.value, ast.Attribute):
                                receiver = t.value.attr
                            assignments.append({"attr": t.attr, "file": rel, "line": node.lineno,
                                                "owner": func_stack[-1].name, "receiver": receiver})
                    self.generic_visit(node)
            V().visit(tree)
    return listeners, assignments

def _line_text(root: str, rel: str, line: int) -> str:
    try:
        with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as fh:
            for i, text in enumerate(fh, 1):
                if i == line:
                    return text.strip()[:200]
    except OSError:
        pass
    return f".{rel}:{line}"

def facts(root: str, nodes: dict) -> dict:
    listeners, assignments = scan(root)
    by_name: dict[str, list[str]] = {}
    for nid, n in nodes.items():
        if n.get("type") in ("Function", "Method"):
            by_name.setdefault((n.get("name") or "").split(".")[-1], []).append(nid)
    relations, notes = [], []
    for L in listeners:
        handlers = by_name.get(L["handler"].split(".")[-1], [])
        if not handlers:
            notes.append(f"listener handler {L['handler']} not in graph")
            continue
        matched = [A for A in assignments if A["attr"] == L["attr"]]
        exact = [A for A in matched if A.get("receiver", "").lower() == L["class"].lower()]
        others = {o["class"].lower() for o in listeners} - {L["class"].lower()}
        targets = handlers
        if not exact:
            matched = [A for A in matched if A.get("receiver", "").lower() not in others]
        if exact:
            typed = [h for h in handlers
                     if (nodes.get(h, {}).get("name") or "").lower().startswith(L["class"].lower() + ".")]
            targets = typed or handlers
        for A in (exact or matched):
            for caller in by_name.get(A["owner"].split(".")[-1], []):
                for handler in targets:
                    if caller == handler:
                        continue
                    relations.append({
                        "from_entity": caller, "type": "MODELLED_CALL", "to_entity": handler,
                        "properties": {"reason": f"{L['class']}.{L['attr']} set listener", "line": A["line"],
                                       "registered_at": f"{L['file']}:{L['line']}"},
                        "evidence": [{"source_id": A["file"], "quote": _line_text(root, A["file"], A["line"])}],
                    })
    return {"relations": relations, "notes": notes}
