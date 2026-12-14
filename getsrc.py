"""Fetch source only for packages whose advisories name a function.

That is the only question that needs the package's own code. Package-level reachability ("does the app call
into this package at all") is answerable from the app's own call sites, so fetching every flagged package
would multiply index time for no verdict.
"""
import json, sys
import sources
from paths import data

d = json.load(open(data("findings.json")))
wanted = {}
for f in d["findings"]:
    if f["symbols"]:
        wanted[(f["ecosystem"], f["package"])] = f["version"]
print(f"symbol-bearing packages: {len(wanted)} of {len({(f['ecosystem'], f['package']) for f in d['findings']})} flagged")
ok = 0
for (eco, name), ver in sorted(wanted.items()):
    path = sources.fetch_sdist(eco, name, ver)
    print(("OK  " if path else "FAIL"), eco, name, ver)
    ok += bool(path)
print("fetched", ok, "/", len(wanted))
