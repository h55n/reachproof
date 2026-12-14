**Title:** `code.index` dies on real packages: unbounded recursion in the resolver (RecursionError, then a segfault when the limit is raised)

**Body:**

Indexing an application together with its dependency sources in one graph crashes the resolver on ordinary
public packages. Two separate cycles, both found by reading the traceback.

**What I ran**

```python
from selfgraph import SelfGraph, SQLiteStore
# roots: a Flask app plus the extracted sources of 16 of its pinned dependencies
await graph.code.index(["/path/to/app", "/path/to/deps"], languages=["python"])
```

Dependencies included `SQLAlchemy==1.1.11`, `Pygments==2.2.0`, `Selenium==3.141.0`, `Werkzeug==0.12.2`.

**Cycle 1 - mutual star imports**

```
File "selfgraph/code/_resolve.py", line 1162, in _top
    hit = self._member(self._import(m, star), name, types)
File "selfgraph/code/_resolve.py", line 1130, in _member
    hit = self._top(m, name, types)
...
RecursionError: maximum recursion depth exceeded while calling a Python object
```

Two modules that star-import each other (`a.py: from b import *`, `b.py: from a import *`, directly or through a
package `__init__`) make `_top` and `_member` call each other forever.

**Cycle 2 - self-referential field bindings**

```
File "selfgraph/code/_resolve.py", line 1678, in _method
    outcomes = [self._eval(f, b.span.start, b.value, 1) for f, b in held]
File "selfgraph/code/_resolve.py", line 1865, in _eval
    target = self._resolve(f, offset, text, depth + 1, ...)
File "selfgraph/code/_resolve.py", line 2368, in _resolve
    return self._final(...) or self._extension(...)
File "selfgraph/code/_resolve.py", line 2254, in _final
    found = self._method(value, member, args)
```

`_method` evaluates a field binding with `depth=1`, so the `_DEPTH` guard in `_eval` never fires, and the chain
`_method -> _eval -> _resolve -> _final -> _method` never terminates. Raising the recursion limit turns this
into a segfault (`maximum recursion depth` -> stack overflow) rather than a clean error.

**Minimal reproduction status**

I could not reduce either cycle to a small fixture: two-file star imports and a self-referential class attribute
both index fine, and each package alone indexes fine (SQLAlchemy and Pygments each complete on their own). The
crash needs the combined multi-root graph, so the report carries the real input rather than a fixture.

**A patch that works**

Both cycles are broken by tracking what is already being resolved and returning `None` instead of recursing:

```diff
         self.cache: dict[Any, Any] = {}
         self.active: set[Any] = set()
+        self.star_active: set[Any] = set()
+        self.field_active: set[Any] = set()
```

- `_top` becomes a guard around the existing body (`_top_uncached`), keyed on `(id(file), name, types)`.
- `_method`'s field-binding loop skips a binding already being evaluated, keyed on `(id(file), span.start, value)`.

With the patch, the same multi-root index completes, and resolution quality is unchanged on the cases I checked
(90 CALLS edges on a 40-file Flask app, unchanged before and after).

Happy to open a PR with the guard, a comment explaining both cycles, and a regression fixture built from the
package pair that reproduces it, if that is the shape you want. If you would rather have a minimal reproducer
first, tell me which of the two cycles you want isolated and I will keep bisecting.
