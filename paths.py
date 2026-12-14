"""Where each run keeps its artifacts.

Code lives next to this file. Downloaded package sources and the OSV cache are shared across apps;
everything derived from one app (staged site, findings, graph, audit, baseline) lives under DATA,
which REACH_HOME moves so several apps can be audited side by side.
"""
from __future__ import annotations
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("REACH_HOME", HERE)
VENDOR = os.path.join(HERE, "vendor")
CACHE = os.path.join(HERE, "cache")
SITE = os.path.join(DATA, "site")
os.makedirs(DATA, exist_ok=True)
os.makedirs(VENDOR, exist_ok=True)
os.makedirs(CACHE, exist_ok=True)

def data(name: str) -> str:
    return os.path.join(DATA, name)
