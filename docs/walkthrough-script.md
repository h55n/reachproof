# Walkthrough script, for Hassan to record

Target: 3 minutes 40 seconds, hard ceiling 4:00. Screen **and** face on camera, your own voice.
Loom or unlisted YouTube. No AI voice, no synthetic narration, no slides-only.

## Before you press record

- **Two windows ready.** The site (`web/index.html`, or the deployed URL once it exists) in a clean
  browser window at 100% zoom, no other tabs visible. A terminal in the repo with `make eval`'s
  output on screen, scrolled to the summary table.
- **Face camera on**, small circle bottom-left, not covering the left column of the page.
- **1080p, 30fps.** Loom: "Screen and camera", "Full screen", mic on. Record in one take if you can;
  two or three takes are fine, just keep the same order.
- **Read the words as written, then look up.** They are timed for about 150 words a minute. If you
  ad-lib, cut something else rather than running long.
- **The page has deep links.** `web/index.html?app=httpie&adv=GHSA-pq67-6m6q-mj2v&auto=1` opens
  straight onto the urllib3 answer. Use plain `web/index.html` for the first shot so the click is
  real, and the deep link only if a retake needs to land in the same place fast.

---

## 0:00 – 0:18 · Your face, no screen share yet

**Say:**
> "Every scanner tells you a vulnerable package is in your tree. Almost none of them tell you
> whether the vulnerable function is actually reachable from your code. That is the question this
> answers. I'm Hassan, this is ReachProof, built on HydraDB."

**On screen:** camera only. Nothing else. Do not open with a logo animation.

---

## 0:18 – 0:55 · The site, nothing clicked yet

**Do:** share the screen with the page as it loads. Move the mouse once, slowly, down the header,
then stop. Do not scroll yet.

**Say:**
> "Four real open-source applications, their real pinned dependencies, three hundred and twenty-seven
> real advisories from OSV. Pick an app, pick an advisory, press one button. The answer is either a
> call path, quoted from source, or a reason there is no path. Both are useful. A path tells you to
> patch now. A reason tells you to close the ticket."

---

## 0:55 – 2:05 · The money shot: httpie, urllib3, two hops

This is the centre of the video. Slow down here. Let the viewer read.

**Do:**
1. The page loads on **httpie** with the urllib3 finding already selected. Point at the row.
2. Say the first two lines **before** you click, so the click lands as the payoff.
3. Click **Trace reachability**. Wait for the path to appear. Then read the hops off the screen
   while pointing at each file:line.

**Say:**
> "httpie 0.9.9 depends on requests. requests ships its own copy of urllib3 inside itself, version
> 1.19.1. Two live advisories affect that copy. A manifest scanner never reports it, because urllib3
> is not a dependency of httpie. A text search never finds it, because the string never appears in
> httpie's code. Watch."

**Click.**

> "Two hops. httpie's own HTTP adapter calls requests' adapter, line forty. requests constructs a
> PoolManager, line one hundred and fifty-eight. And that PoolManager is the class the advisory
> names, in requests' bundled copy, line eighty-three. Every hop is a real edge in the graph, and
> every line is quoted. This is the finding nobody else can see."

**Do:** point at the bottom three rows.

> "Manifest scanner: not in the tree. Text search: not found. This: reachable, here is the path."

---

## 2:05 – 2:45 · It is not a toy: the numbers

**Do:** switch to the terminal, `results/table.md` on screen. Keep the same window, do not resize.

**Say:**
> "Same pipeline over all four apps. One hundred and one findings dismissed, each with a mechanical reason:
> the package is not imported by the app and not declared by anything the app imports. Five provable
> paths. And the part that matters for the comparison: on a hand-checked sample of sixty-one
> findings, a flat retrieval baseline over the same text dismissed thirty of them wrongly. Precision
> forty-four percent. It cannot tell presence from reachability, so it guesses."

---

## 2:45 – 3:15 · How it works, in one breath

**Do:** back to the browser, click **flasky** → the bleach finding → trace. This shows a second kind
of edge without needing a diagram.

**Say:**
> "The graph is HydraDB, built by SelfGraph parsing the app and its dependency sources with
> tree-sitter: files, functions, classes, call sites, entrypoints. The query is a breadth-first
> search from each entrypoint over the call edges. This one goes through a SQLAlchemy listener, a
> hook the parser cannot see, so it is a modelled edge and it is labelled as one. Without that edge
> the finding would be a false negative."

---

## 3:15 – 3:45 · Honesty, then out

**Do:** scroll back to the header stats. Face camera a little larger if your tool allows.

**Say:**
> "Two limits, stated on the page and in the README. OSV carries function-level data for almost no
> Python advisories, so seventeen of our three hundred and twenty-seven findings name a function; the
> rest are answered at package level or left undecided. And dismissals describe runtime
> reachability, not whether a developer should care. Everything here reruns from public data with
> `make eval`. No account, no API key, no paid service. Thanks for watching."

**Stop the recording. Do not add a call to action over a logo.**

---

## If a judge asks, afterwards

- **"Why not just use a vector store?"** A vector index answers similarity. This is a path question
  over a typed graph; the answer is a walk, and it has to be exact, because a wrong dismissal is a
  missed patch.
- **"Is the 0.44 baseline fair?"** It searches the app and the dependency sources, not just the app.
  It is the strongest text baseline we could build, and it still loses.
- **"How many dismissals did you check by hand?"** Twenty-six, all correct, but that is consistency,
  not discovery: the gold check applies the same rule the pipeline applies. The discovery is on the
  retrieval side, where the same rule has the same text and still gets thirty wrong.
- **"What is not proven?"** Anything where the advisory names no function. That is most of PyPI, and
  the page says so instead of guessing.
