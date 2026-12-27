"""Resolve a repo's dependency constraints to the versions that were current when the repo was last committed.

Apps that pin exactly need no resolution. Apps that ship ranges (httpie: requests>=2.11.0) do, and guessing
today's version would audit an environment nobody ever ran. The commit date plus PyPI's upload times gives
the environment a user of that commit would have had, and the choice is reproducible from the two dates.
"""
from __future__ import annotations
import ast, json, os, re, subprocess, urllib.request
from paths import CACHE

SPEC = re.compile(r"^\s*([A-Za-z0-9_.\-]+)\s*(.*)$")

def _pypi(name: str) -> dict:
    """PyPI metadata for a package, cached on disk once a lookup succeeds.

    Only a real answer is cached. A failed fetch used to be written out as `{}`,
    which then looked like a valid cache hit forever and left every range in that
    package unresolved. A corrupt cache file is treated as a miss and refetched
    instead of raising.
    """
    path = os.path.join(CACHE, f"pypi-{name.lower()}.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                cached = json.load(f)
            if cached:
                return cached
        except (OSError, ValueError):
            pass
    try:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=45) as response:
            data = json.load(response)
    except Exception:
        return {}
    if not data:
        return {}
    tmp = path + ".tmp"
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except OSError:
        pass
    return data

def commit_date(root: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", root, "log", "-1", "--format=%cI"], capture_output=True, text=True, timeout=30)
        return out.stdout.strip() or None
    except Exception:
        return None

def _ast_strings(node: ast.AST, env: dict[str, ast.AST]) -> list[str] | None:
    """Strings of a list/tuple expression, following module-level names and + concatenation."""
    if isinstance(node, (ast.List, ast.Tuple)):
        out = []
        for elt in node.elts:
            got = _ast_strings(elt, env)
            if got is None:
                return None
            out.extend(got)
        return out
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _ast_strings(node.left, env), _ast_strings(node.right, env)
        return None if left is None or right is None else left + right
    if isinstance(node, ast.Name) and node.id in env:
        return _ast_strings(env[node.id], env)
    return None

def _setup_constraints_ast(root: str) -> list[str]:
    """install_requires from a setup.py, following module-level names such as `requires = [...]`."""
    path = os.path.join(root, "setup.py")
    if not os.path.exists(path):
        return []
    try:
        tree = ast.parse(open(path, encoding="utf-8", errors="replace").read())
    except SyntaxError:
        return []
    env: dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    env[target.id] = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            env[node.target.id] = node.value
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for kw in node.keywords:
                if kw.arg == "install_requires":
                    got = _ast_strings(kw.value, env)
                    if got:
                        return got
    return []

def _setup_constraints(root: str) -> list[str]:
    got = _setup_constraints_ast(root)
    if got:
        return got
    path = os.path.join(root, "setup.py")
    if os.path.exists(path):
        text = open(path, encoding="utf-8", errors="replace").read()
        m = re.search(r"install_requires\s*=\s*\[(.*?)\]", text, re.S)
        if m:
            try:
                return [str(x) for x in ast.literal_eval("[" + m.group(1) + "]")]
            except Exception:
                return re.findall(r"['\"]([^'\"]+)['\"]", m.group(1))
    cfg = os.path.join(root, "setup.cfg")
    if os.path.exists(cfg):
        text = open(cfg, encoding="utf-8", errors="replace").read()
        m = re.search(r"install_requires\s*=\s*\n((?:[ \t]+[^\n]+\n)+)", text)
        if m:
            return [l.strip() for l in m.group(1).splitlines() if l.strip()]
    return []

def constraints_for(root: str) -> list[str]:
    out: list[str] = []
    paths = [os.path.join(root, "requirements.txt")]
    reqdir = os.path.join(root, "requirements")
    if os.path.isdir(reqdir):
        paths += [os.path.join(reqdir, f) for f in sorted(os.listdir(reqdir)) if f.endswith(".txt")]
    for p in paths:
        if not os.path.exists(p):
            continue
        for line in open(p, encoding="utf-8", errors="replace"):
            line = line.split("#")[0].strip()
            if line and not line.startswith("-"):
                out.append(line)
    out.extend(_setup_constraints(root))
    return sorted(set(out))

def _satisfies(version: str, spec: str) -> bool:
    from packaging.specifiers import SpecifierSet
    from packaging.version import Version
    try:
        return Version(version) in SpecifierSet(spec)
    except Exception:
        return False

def resolve(root: str) -> list[tuple[str, str, str, str]]:
    """[(ecosystem, name, version, provenance)]"""
    from packaging.version import Version
    date = commit_date(root)
    out, seen = [], set()
    for raw in constraints_for(root):
        m = SPEC.match(raw)
        if not m:
            continue
        name, spec = m.group(1), m.group(2).strip()
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        if spec.startswith("=="):
            out.append(("PyPI", name, spec[2:].split(";")[0].strip(), "exact"))
            continue
        data = _pypi(name)
        releases = data.get("releases") or {}
        if not releases or not date:
            continue
        best = None
        for version, files in releases.items():
            if not files:
                continue
            upload = files[0].get("upload_time_iso_8601") or files[0].get("upload_time") or ""
            if upload and upload > date:
                continue
            if spec and not _satisfies(version, spec):
                continue
            try:
                key = Version(version)
            except Exception:
                continue
            if best is None or key > best[0]:
                best = (key, version)
        if best:
            out.append(("PyPI", name, best[1], f"resolved@{date[:10]}"))
    return sorted(out)

def _pypi_release(name: str, version: str) -> dict:
    """PyPI metadata for one released version, cached on disk once a lookup succeeds.

    Only a real answer is cached. A failed fetch used to be written out as `{}`,
    which then looked like a valid cache hit and left that package's dependencies
    out of `closure()` for good. A corrupt cache file is a miss and is refetched
    instead of raising.
    """
    path = os.path.join(CACHE, f"pypi-{name.lower()}-{version}.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                cached = json.load(f)
            if cached:
                return cached
        except (OSError, ValueError):
            pass
    try:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=45) as response:
            data = json.load(response)
    except Exception:
        return {}
    if not data:
        return {}
    tmp = path + ".tmp"
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except OSError:
        pass
    return data

def requires(name: str, version: str) -> list[str]:
    """The dependency constraints a released package states (PyPI metadata for that release, no download)."""
    data = _pypi_release(name, version)
    return list((data.get("info") or {}).get("requires_dist") or [])

def closure(root: str, depth: int = 3) -> list[tuple[str, str, str, str]]:
    """The app's own constraints resolved, then each resolved package's constraints resolved the same way."""
    from packaging.version import Version
    date = commit_date(root)
    env: dict[str, tuple[str, str]] = {}
    direct = resolve(root)
    for eco, name, ver, prov in direct:
        env[name.lower()] = (name, ver)
    for _ in range(depth):
        for name, ver in list(env.values()):
            for raw in requires(name, ver):
                if ";" in raw:
                    continue
                m = SPEC.match(raw)
                if not m:
                    continue
                dep, spec = m.group(1), m.group(2).strip()
                if dep.lower() in env:
                    continue
                if spec.startswith("=="):
                    env[dep.lower()] = (dep, spec[2:].split(";")[0].strip())
                    continue
                data = _pypi(dep)
                best = None
                for version, files in (data.get("releases") or {}).items():
                    if not files:
                        continue
                    upload = files[0].get("upload_time_iso_8601") or files[0].get("upload_time") or ""
                    if date and upload and upload > date:
                        continue
                    if spec and not _satisfies(version, spec):
                        continue
                    try:
                        key = Version(version)
                    except Exception:
                        continue
                    if best is None or key > best[0]:
                        best = (key, version)
                if best:
                    env[dep.lower()] = (dep, best[1])
    direct_names = {n.lower() for _e, n, _v, _p in direct}
    out = []
    for name, ver in env.values():
        prov = "exact" if name.lower() in direct_names and any(p == "exact" for _e, n, _v, p in direct if n.lower() == name.lower()) else (f"resolved@{date[:10]}" if date else "resolved")
        out.append(("PyPI", name, ver, prov))
    return sorted(out)

if __name__ == "__main__":
    import sys
    for row in resolve(sys.argv[1]):
        print(*row)
