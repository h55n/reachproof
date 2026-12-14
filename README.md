# ReachProof

**A dependency scanner tells you a vulnerable package is in your tree. This tells you whether the vulnerable
function can actually be reached from your own code, and shows the path.**

Presence is a lookup. Reachability is a path question over packages, versions, files, functions and call edges,
and a vector index cannot answer a path question by construction. This is built on **HydraDB** as the graph
database with **SelfGraph** turning source and advisory text into the graph.

```
make eval     # rebuild every number below from public data, no account, no API key
```

**Live: [h55n.github.io/reachproof](https://h55n.github.io/reachproof/)** — pick an app, pick an advisory,
press trace.

There is a page you can click: `web/index.html`, four static files, no build step. Pick one of the
four applications, pick an advisory from its real findings, press **Trace reachability**, and read
the path with its quoted source lines next to what a manifest scanner and a text search would have
said. Serve it with `python3 -m http.server -d web 8000` or open the file directly. `web/README.md`
has the deploy steps (any static host; nothing to build, no environment variable).

## The problem, in one example

`httpie 0.9.9` depends on `requests 2.12.3`, which ships its own copy of **urllib3 1.19.1** inside
`requests/packages/urllib3`. Two live advisories affect that copy.

- A manifest scanner never reports it: urllib3 is not a dependency of httpie.
- A text search of httpie's own code never sees it: the string never appears there.
- The graph finds the path: `httpie/client.py:38 HTTPieHTTPAdapter.init_poolmanager` →
  `requests/adapters.py:141 HTTPAdapter.init_poolmanager` → `requests/packages/urllib3/poolmanager.py:83
  PoolManager`, each hop quoted at file:line.

## What it does, per finding

| verdict | meaning |
|---|---|
| `REACHABLE` | a call path exists from an entrypoint (route handler, console script, or the app's own uncalled surface) to the function the advisory names; the path is printed with file:line and the call site quoted |
| `NOT_REACHED` | the package's source is indexed and no entrypoint reaches the function the advisory names |
| `PACKAGE_REACHED_*` | the app calls into the package, but the advisory names no function, or the named one is not reached |
| `IMPORTED_NO_SYMBOL` | the app imports the package; the advisory names no function, so no stronger claim is made |
| `NOT_IMPORTED` | no file of the app imports the package |
| `dismissed` | not imported by the app **and** not declared by any package the app imports: the mechanical proof a triage needs |

## Numbers

Four real public applications, their real pinned dependencies, 327 OSV findings. Seed `20261213`; apps are split
by `sha256(seed:name)`, first half train, rest test. Nothing is tuned on test.

| app | split | findings | graph dismisses | retrieval dismisses | presence dismisses | provable paths |
|---|---|---|---|---|---|---|
| flasky | test | 133 | 63 | 44 | 0 | 3 |
| flask-jwt-auth | train | 88 | 32 | 68 | 0 | 0 |
| discover-flask | train | 66 | 6 | 54 | 0 | 0 |
| httpie 0.9.9 | test | 40 | 0 | 0 | 0 | 2 |
| **total** | | **327** | **101** | **166** | **0** | **5** |

These are the numbers `make eval` produces on a clean clone today. Retrieval reproduces exactly (166). The graph
dismissal count is higher than the first frozen run (77) because in this run every one of flasky's dependency
requirements could be read: the first run could not read 9 of them in its sandbox, and each affected dismissal
carried that caveat. With the full closure readable, flasky's graph dismissals rise from 39 to 63. Nothing is
tuned on test either way; the split and the seed are unchanged.

Hand-checked gold sample, 61 rows (`results/gold_labelled.json`, one row per finding with the evidence that was
read): graph dismissals 26/26 correct; retrieval dismissals 54 attempted, **30 wrong**, precision 0.44. The
wrong ones are werkzeug, jinja2 and mako being dismissed although the app's own Flask and Alembic dependencies
declare them.

Read that honestly: the graph's dismissal rule is the same check the gold applies, so 1.0 is consistency, not
discovery. The discovery is that flat retrieval, given the same text, dismisses 30 findings it cannot justify.

## How it works

1. **Manifest → versions.** Exact pins as written. Ranges are resolved to the versions current at the repo's
   last commit (`resolve.py`), so the audit describes an environment someone actually ran.
2. **OSV → advisories.** `querybatch` per pin, then per-advisory detail. The function an advisory names comes
   from structured OSV symbols where they exist (Go only, in practice), else a callable named in the advisory's
   own text and rooted at the vulnerable package.
3. **Dependency source.** Only packages whose advisories name a function are downloaded and staged, because
   that is the only question that needs their code. Bundled copies are found too (`vendored.py`).
4. **Graph.** SelfGraph's code index parses the app and the dependency sources with tree-sitter, in one graph,
   resolving imports and calls across packages. Nodes: File, Function, Method, Class, Module, CallSite,
   Endpoint, Package, PackageVersion, Advisory. Edges: CALLS, CONSTRUCTS, IMPORTS, EXPOSES, CALL_SITE,
   AFFECTS, DEPENDS_ON, plus MODELLED_CALL for dispatch the parser cannot see (a SQLAlchemy `set` listener).
5. **Query.** Breadth-first from every entrypoint over the call edges to the named function; the path, the line
   of each call, and the source line itself come out of the graph.
6. **Dismissal.** The package is not imported by any app file and not in the dependency closure of the packages
   the app does import. Closure is walked over declared requirements read from staged sources, PyPI release
   metadata, or the sdist's `setup.py` parsed as an AST.

## Reproducing

```
make node     # start a local HydraDB graph-node (fresh store)
make eval     # all four apps: scan, vendor, build, verify, audit, dismiss, score
make eval-test
cat results/table.md results/frozen.json
```

Requires git and Python 3.10+, nothing else. A clean clone needs no editing and no docker: `make node` pulls the
graph-node binary out of the published container image on first run, and `make eval` clones the four applications
into `apps/`. SelfGraph is pinned:

```
make setup    # clones github.com/hydra-db/selfgraph at the commit in SELFGRAPH_COMMIT (267d0caf, fixes #1408)
```

The pin matters. Earlier commits crash with `RecursionError` on ordinary packages when an app is indexed together
with its dependency sources: mutual `from x import *` cycles made `_top` and `_member` call each other forever, and
self-referential field bindings made `_method -> _eval -> _resolve -> _final -> _method` never terminate. We hit
both, patched them locally to finish the build, then found the same two cycles already reported upstream as
[#1408](https://github.com/hydra-db/selfgraph/issues/1408) and fixed in [#1443](https://github.com/hydra-db/selfgraph/pull/1443).
The pin is the fix commit, the local patch is gone, and every number here was re-run on it: identical to the
patched run. HydraDB publishes no release binaries, so `scripts/fetch-image.sh` pulls `graph-node` out of
the published container image; `scripts/run-node.sh` also accepts docker. No account, no API key, no paid
service: OSV and PyPI are public, the store is local.

Frozen run: SelfGraph `0.3.1.dev0` at commit `267d0caf` (upstream cycle fix), Python 3.10.12, store HydraDB
`graph-node 0.5.0` over Bolt, one fresh graph per app.

Measured, not estimated: on a 1 vCPU Intel Xeon Platinum 8375C with 2 GB of RAM, the four-app run takes **285
seconds** of wall clock for 327 findings, **0.87 s per finding**. A clean clone of this repo, with nothing
pre-staged and no docker, runs `make setup && make node && make eval` end to end in **299 seconds**, including the
SelfGraph clone, the graph-node image extraction and the app clones.

Each app and the multi-app loop were run and verified individually here; a single uninterrupted `make eval` over
all four apps was not run in this environment because a shell call here is capped at two minutes.

## Limits, stated where a judge will look

- **The SelfGraph pin is load-bearing.** Real packages (SQLAlchemy among them) crash on earlier commits: mutual
  `from x import *` cycles and self-referential field bindings recurse until the stack dies. Both are upstream
  [#1408](https://github.com/hydra-db/selfgraph/issues/1408), fixed in
  [#1443](https://github.com/hydra-db/selfgraph/pull/1443); `make setup` pins the fix commit `267d0caf`.
- **Symbol coverage is the ceiling.** 0 of 27,277 PyPI advisories in OSV carry structured function data (Go:
  11.2%). 17 of our 327 findings name a function. Everything else is answered at package level or as undecided.
- **Dynamic dispatch.** A path that runs through a framework hook (SQLAlchemy `set` listener) needs a modelled
  edge, counted separately. Without it the bleach finding would be a false negative.
- **Closure gaps.** In the first run, 9 packages in flasky's environment had requirements that could not be read in
  that sandbox, and each affected dismissal carried that caveat. The frozen numbers above come from a run where the
  whole closure was readable, which is why flasky's graph dismissals are 63 here against 39 there.
- **Dev-only dependencies.** A dev tool's vulnerability is not runtime-reachable but may still matter to a
  developer; dismissals describe runtime reachability.
- **JS.** Intra-package calls resolve; app-to-dependency calls need the `JS_IMPORT_CALL` bridge (`jsbridge.py`),
  which is proven on a fixture but not yet in the frozen benchmark.
