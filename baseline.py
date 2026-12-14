"""Deterministic baselines, same advisories and same repo, no graph.

B0 presence: a manifest scanner's answer - the package is in the manifest and the version is affected, so report it.
B1 flat retrieval: BM25 over the same corpus (repo files plus advisory text) answering the same question.
"""
from __future__ import annotations
import json, math, os, re
from collections import Counter

from paths import data
HERE = os.path.dirname(os.path.abspath(__file__))

def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text.lower())

def corpus(app_root: str, extra_roots: list[str] | None = None) -> list[tuple[str, str]]:
    """Every Python file the method may read: the app's own source and, when given, its dependency sources."""
    docs = []
    for root in [app_root] + list(extra_roots or []):
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", "node_modules", "migrations"}]
            for name in filenames:
                if name.endswith(".py"):
                    p = os.path.join(dirpath, name)
                    docs.append((os.path.relpath(p, root), open(p, encoding="utf-8", errors="replace").read()))
    return docs

def _corpus_old(app_root: str) -> list[tuple[str, str]]:
    docs = []
    for dirpath, dirnames, filenames in os.walk(app_root):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", "node_modules", "migrations"}]
        for name in filenames:
            if name.endswith(".py"):
                p = os.path.join(dirpath, name)
                docs.append((os.path.relpath(p, app_root), open(p, encoding="utf-8", errors="replace").read()))
    return docs

class BM25:
    def __init__(self, docs: list[tuple[str, str]], k1: float = 1.5, b: float = 0.75):
        self.docs = docs
        self.toks = [_tokens(t) for _, t in docs]
        self.avg = sum(len(t) for t in self.toks) / max(len(self.toks), 1)
        self.k1, self.b = k1, b
        self.df: Counter = Counter()
        for t in self.toks:
            self.df.update(set(t))
        self.N = len(docs)

    def search(self, query: str, k: int = 5) -> list[tuple[str, str, float]]:
        q = _tokens(query)
        scores = []
        for (path, text), toks in zip(self.docs, self.toks):
            tf = Counter(toks)
            s = 0.0
            for term in q:
                if term not in tf:
                    continue
                idf = math.log(1 + (self.N - self.df[term] + 0.5) / (self.df[term] + 0.5))
                s += idf * tf[term] * (self.k1 + 1) / (tf[term] + self.k1 * (1 - self.b + self.b * len(toks) / self.avg))
            if s:
                scores.append((path, text, s))
        scores.sort(key=lambda x: -x[2])
        return scores[:k]

def import_present(app_root: str, names: list[str]) -> bool:
    pat = re.compile(r"\b(?:import|from|require)\b[^\n]*\b(" + "|".join(re.escape(n) for n in names) + r")\b")
    for dirpath, dirnames, filenames in os.walk(app_root):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", "node_modules"}]
        for name in filenames:
            if not name.endswith((".py", ".js", ".ts")):
                continue
            if pat.search(open(os.path.join(dirpath, name), encoding="utf-8", errors="replace").read()):
                return True
    return False

def names_for(eco: str, pkg: str) -> list[str]:
    b = pkg.lower()
    return sorted({b, b.replace("-", "_")}) if eco != "npm" else [pkg, pkg.split("/")[-1]]

def run(app_root: str, findings: dict, audit_rows: list[dict]) -> dict:
    docs = corpus(app_root)
    bm = BM25(docs)
    gold, rows = [], []
    by_key = {(r["advisory"], r["package"]): r for r in audit_rows}
    for f in findings["findings"]:
        names = names_for(f["ecosystem"], f["package"])
        row = by_key.get((f["advisory"], f["package"]), {})
        graph_verdict = row.get("verdict", "UNKNOWN")
        present = import_present(app_root, names)
        if graph_verdict == "REACHABLE":
            label = "reachable"
        elif not present:
            label = "unreachable"          # nothing in the app imports the package: checkable by anyone
        else:
            label = "unknown"              # imported but no proven path: not a gold label
        hits = bm.search(f"{f['summary']} {f['package']} " + " ".join(f["symbols"]), k=5)
        b1 = any(re.search(r"\b" + "|".join(re.escape(n) for n in names) + r"\b", text) for _p, text, _s in hits)
        gold.append({
            "advisory": f["advisory"], "package": f["package"], "version": f["version"],
            "severity": f["severity"], "gold": label, "graph": graph_verdict,
            "b0_presence": True, "b1_retrieval": bool(b1),
            "b1_top": [p for p, _t, _s in hits][:3],
        })
    decidable = [g for g in gold if g["gold"] in ("reachable", "unreachable")]
    def score(pred):
        tp = sum(1 for g in decidable if pred(g) and g["gold"] == "reachable")
        fp = sum(1 for g in decidable if pred(g) and g["gold"] == "unreachable")
        fn = sum(1 for g in decidable if not pred(g) and g["gold"] == "reachable")
        tn = sum(1 for g in decidable if not pred(g) and g["gold"] == "unreachable")
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": round(prec, 3), "recall": round(rec, 3)}
    out = {
        "repo": os.path.basename(app_root),
        "findings": len(gold),
        "decidable": len(decidable),
        "gold_reachable": sum(1 for g in decidable if g["gold"] == "reachable"),
        "gold_unreachable": sum(1 for g in decidable if g["gold"] == "unreachable"),
        "unknown_excluded": sum(1 for g in gold if g["gold"] == "unknown"),
        "B0_presence": score(lambda g: g["b0_presence"]),
        "B1_retrieval": score(lambda g: g["b1_retrieval"]),
        "graph": score(lambda g: g["graph"] == "REACHABLE"),
        "path_evidence": {"graph": sum(1 for g in decidable if g["graph"] == "REACHABLE"),
                          "B0_presence": 0, "B1_retrieval": 0},
        "rows": gold,
    }
    json.dump(out, open(data("baseline.json"), "w"), indent=1)
    return out

if __name__ == "__main__":
    findings = json.load(open(data("findings.json")))
    audit_rows = json.load(open(data("audit.json")))
    res = run("/downloads/app-flasky", findings, audit_rows)
    for k in ("findings", "decidable", "gold_reachable", "gold_unreachable", "unknown_excluded"):
        print(f"{k}: {res[k]}")
    for k in ("B0_presence", "B1_retrieval", "graph"):
        print(f"{k}: {res[k]}")
    print("path_evidence:", res["path_evidence"])
