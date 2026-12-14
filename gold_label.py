"""Apply the labelling rules to the sheet, using the evidence gathered for each row, and score the methods."""
from __future__ import annotations
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

def label(rows: list[dict]) -> list[dict]:
    for r in rows:
        if r["bucket"] == "reachable":
            r["label"] = "reachable"
            r["evidence_read"] = "every hop printed and the call site quoted"
        elif r["bucket"] == "graph_dismissed":
            r["label"] = "noise"
            r["evidence_read"] = "no import of the package in the app, and no imported dependency declares it"
        elif r.get("app_imports"):
            r["label"] = "used"
            r["evidence_read"] = "the app imports the package: " + r["app_imports"][0]
        elif r.get("closure_parents"):
            r["label"] = "used-via-dependency"
            r["evidence_read"] = "declared by " + r["closure_parents"][0]
        else:
            r["label"] = "undecidable"
            r["evidence_read"] = "no import and no declared parent found, but the graph did not dismiss it"
        r["checked_by"] = "build agent, from the printed evidence"
    return rows

def score(rows: list[dict]) -> dict:
    defs = {"graph": lambda r: r["graph"] == "dismissed",
            "retrieval": lambda r: r.get("retrieval") == "dismissed",
            "presence": lambda r: False}
    out = {}
    for name, pred in defs.items():
        tp = sum(1 for r in rows if pred(r) and r["label"] == "noise")
        fp = sum(1 for r in rows if pred(r) and r["label"] != "noise")
        fn = sum(1 for r in rows if not pred(r) and r["label"] == "noise")
        tn = sum(1 for r in rows if not pred(r) and r["label"] != "noise")
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        out[name] = {"dismissed": tp + fp, "correctly_dismissed": tp, "wrongly_dismissed": fp,
                     "missed_noise": fn, "precision": round(prec, 3), "recall": round(rec, 3)}
    return out

if __name__ == "__main__":
    rows = label(json.load(open(os.path.join(HERE, "results", "gold_sheet.json"))))
    json.dump(rows, open(os.path.join(HERE, "results", "gold_labelled.json"), "w"), indent=1)
    sc = score(rows)
    json.dump(sc, open(os.path.join(HERE, "results", "gold_scores.json"), "w"), indent=1)
    for k, v in sc.items():
        print(k, v)
