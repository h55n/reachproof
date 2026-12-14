# Three-minute demo

Screen: terminal, 18pt, dark. Repo open in a second window. Nothing else on screen.

**0:00 - the problem (20s, no terminal)**

Every scanner tells you a package in your tree is vulnerable. None of them tell you whether the vulnerable
function can be reached from your own code. That is a path question, and a vector index cannot answer a path
question.

**0:20 - one finding, dismissed (40s)**

```bash
./reachproof audit --app flasky --advisory GHSA-8rfp-98v4-mmr6
```

Show the verdict line: `REACHABLE bleach 2.0.0 -> bleach.clean`, then the two hops with file:line and the quoted
call site. Say: the scanner says "bleach 2.0.0, vulnerable". We say: your `PUT /posts/{id}` handler sets
`post.body`, which fires the SQLAlchemy listener at `app/models.py:299`, which calls `bleach.clean` right here.

**1:00 - the one that changes the pitch (50s)**

```bash
./reachproof audit --app httpie --advisory GHSA-pq67-6m6q-mj2v
```

Say: httpie depends on requests 2.12.3. requests ships its own copy of urllib3 1.19.1 inside
`requests/packages/urllib3`. A scanner never reports this - it is not a dependency. A text search of httpie's
code never sees it. The graph walks it: `client.py:38` to `adapters.py:141` to `poolmanager.py:83`, and the class
`PoolManager` is where the advisory lands.

**1:50 - the numbers (40s)**

```bash
make eval && cat results/table.md
```

327 findings across four real apps. The graph dismisses 101 with a proof attached. Flat retrieval dismisses 166,
and on a hand-checked sample of 54 of those, 30 are wrong - it throws away werkzeug, jinja2 and mako, which the
app's own Flask and Alembic dependencies pull in. Presence scanners dismiss nothing.

**2:30 - who pays (25s)**

The buyer is a Head of AppSec who already pays for Snyk and cannot justify the findings they ignore. We do not
replace the scanner, we close its findings with evidence. One page in `docs/go-to-market.md`.

**2:55 - close (5s)**

`make eval` reproduces every number. HydraDB is the graph database, SelfGraph builds the graph, nothing is paid,
nothing is cloud.
