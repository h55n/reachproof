"""Clone the benchmark apps into apps/ if they are not there yet, then print name:path.

The four applications are public repositories pinned in apps.json. They are cloned on first run so a clean
clone of this repo needs nothing but git and python3: no pre-staged /downloads tree, no manual step.
"""
import json, os, subprocess, sys
import split

HERE = os.path.dirname(os.path.abspath(__file__))
which = sys.argv[1] if len(sys.argv) > 1 else "all"
only = sys.argv[2] if len(sys.argv) > 2 else ""
os.makedirs(os.path.join(HERE, "apps"), exist_ok=True)
for a in split.apps(which):
    if only and a["name"] != only:
        continue
    dst = os.path.join(HERE, a["path"])
    if not os.path.isdir(os.path.join(dst, ".git")):
        print(f"cloning {a['repo']} at {a['ref']} -> {a['path']}", file=sys.stderr)
        subprocess.run(["git", "clone", "-q", a["repo"], dst], check=True)
        subprocess.run(["git", "-C", dst, "checkout", "-q", a["ref"]], check=True)
    print(f"{a['name']}:{dst}")
