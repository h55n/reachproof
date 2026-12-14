import sys
import split
which = sys.argv[1] if len(sys.argv) > 1 else "all"
only = sys.argv[2] if len(sys.argv) > 2 else ""
for a in split.apps(which):
    if only and a["name"] != only:
        continue
    print(f"{a['name']}:{a['path']}")
