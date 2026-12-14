"""Which graph database a run uses.

The hackathon rule is HydraDB as the graph database, with SelfGraph on top. Kuzu stays available as an
embedded fallback for a laptop with no node running, and every number we publish states which store produced it.
"""
from __future__ import annotations
import os
from selfgraph import SelfGraph, HydraDBStore, KuzuStore

HYDRA_URI = os.environ.get("HYDRA_URI", "bolt://127.0.0.1:17687")
HYDRA_TOKEN = os.environ.get("HYDRA_TOKEN", "local-dev-auth-token-32-characters-long")

def kind() -> str:
    return os.environ.get("REACH_STORE", "hydradb").lower()

def open_graph(path: str = "") -> SelfGraph:
    if kind() == "kuzu":
        return SelfGraph(store=KuzuStore(path or "/tmp/reach.kuzu"))
    return SelfGraph(store=HydraDBStore(HYDRA_URI, auth=("neo4j", HYDRA_TOKEN)))

def describe() -> dict:
    if kind() == "kuzu":
        return {"store": "kuzu", "detail": "embedded, no server"}
    return {"store": "hydradb", "detail": f"graph-node over Bolt at {HYDRA_URI}"}
