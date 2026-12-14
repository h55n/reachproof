"""Assign each app to train or test from the seed, so the split is reproducible and not chosen by hand."""
from __future__ import annotations
import hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))

def load() -> dict:
    return json.load(open(os.path.join(HERE, "apps.json")))

def order(seed: int, names: list[str]) -> list[str]:
    """Deterministic order from the seed; the first half is train, the rest test."""
    return sorted(names, key=lambda n: hashlib.sha256(f"{seed}:{n}".encode()).hexdigest())

def assign(seed: int, names: list[str]) -> dict[str, str]:
    ranked = order(seed, names)
    half = (len(ranked) + 1) // 2
    return {n: ("train" if i < half else "test") for i, n in enumerate(ranked)}

def apps(which: str = "all") -> list[dict]:
    spec = load()
    labels = assign(spec["seed"], [a["name"] for a in spec["apps"]])
    out = []
    for app in spec["apps"]:
        app = dict(app)
        app["split"] = labels[app["name"]]
        if which == "all" or app["split"] == which:
            out.append(app)
    return out

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    for app in apps(which):
        print(f"{app['name']:18s} {app['split']}")
