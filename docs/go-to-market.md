# Who pays for this, and why

## The buyer

**Head of Application Security at a company with 100 to 3,000 engineers that already pays for a scanner.**
They already have Snyk, GitHub Advanced Security, or Dependabot. Their problem is not detection. Their problem
is that the scanner reports hundreds of findings per service and nobody can say which ones matter, so the team
either ignores all of them (audit risk) or spends sprint time triaging them (delivery risk). The budget line
already exists: it is their existing scanner contract, typically $30k to $150k a year.

Second buyer, same product: **the platform team that owns CI**. They are asked by auditors and by customers
"prove this finding is not exploitable" and today they answer with a screenshot of a ticket.

## The pain, in the buyer's words

"Our SCA tool reported 327 findings across four of our services last quarter. We fixed eleven. The rest are on
packages we do not call, or that are only pulled in by a test tool. Every audit cycle someone asks me to justify
each one and I have no evidence beyond a person's opinion."

That is a real sentence from the shape of this problem, and it is the sentence our output answers.

## What we sell

A triage layer that sits **on top of** the scanner the customer already pays for. Input: the scanner's findings,
the repository, the lockfile. Output, per finding, one of three answers:

| answer | what the customer gets | what it is worth |
|---|---|---|
| **Dismissed** | "this package is not imported by your code and nothing you import declares it" | a defensible close, with the check written down |
| **Reachable** | the call path from an entrypoint to the vulnerable function, every hop at file:line | a real ticket, with the exploit path attached |
| **Undecided** | "we could not prove either way, here is why" | honesty, and a work item instead of a guess |

The unit of value is *a finding closed with evidence*, not a finding found. Scanners sell findings; this sells
closure. That is why it can sit on top of a scanner instead of replacing one, and why it can be sold to the
same buyer without ripping out a contract.

## The proof we can show

Measured on four real public applications and their real pinned dependencies, 327 findings, reproducible with
one command (`make eval`):

- **101 findings dismissed** with a mechanical proof: not imported anywhere in the app, and not declared by any
  package the app imports.
- **5 findings proven reachable** with a quoted path from an entrypoint to the named function.
- **166 findings a retrieval-based triage dismisses**, of which a hand-checked sample of 54 found **30 wrong**:
  it throws away werkzeug, jinja2 and mako, which the app's own Flask and Alembic dependencies pull in.
  Retrieval precision on that sample: 0.44. The graph's dismissals: every one verifiable, 26 of 26 correct.

The single most persuasive case: httpie 0.9.9 ships a copy of **urllib3 1.19.1 inside requests 2.12.3**. The
package is not in the app's dependency list at all, so a scanner never reports it, and a text search of the
app's own code never sees it. The graph finds the path: `httpie/client.py:38 init_poolmanager` →
`requests/adapters.py:141` → `urllib3/poolmanager.py:83 PoolManager`, with two live advisories on that version.

## Why now

- **SBOM and vulnerability-disclosure rules** (US EO 14028, the EU Cyber Resilience Act, SEC disclosure
  practice) turn "we know about it" into "we can show why it is not exploitable". A dismissed finding with a
  written check is an artifact an auditor accepts; a red dashboard is not.
- **Reachability analysis is becoming table stakes in commercial SCA** (Snyk, Endor Labs, Semgrep Supply Chain),
  which proves buyers want it and that a scanner alone is no longer enough.
- The data needed to do it in the open now exists: OSV carries package and version ranges for every ecosystem,
  and fix commits are public. No proprietary vulnerability database is required.

## How it gets sold and shipped

1. **Free CLI** for open-source projects and individual developers. It runs in CI, costs nothing, and produces
   the reproducible benchmark as its own trust artifact.
2. **GitHub App** that comments on pull requests: "this new dependency is flagged, and here is the path that
   reaches it, or the proof that nothing does".
3. **Team plan, $12 per repository per month** or $25 per developer per month, with the audit trail: who
   dismissed what, with which evidence, on which commit.
4. **Self-hosted enterprise** for regulated customers who will not send source to a vendor.

Land with the CI check, expand to the audit trail, and the natural upsell is the historical view: which
dismissals stopped being true when the code changed.

## What we are not

We are not a scanner and we do not claim to find vulnerabilities. We are not a replacement for Snyk. We do not
cover languages or build systems we cannot parse, and we say "undecided" rather than guess. The honest limits
are in the README, next to the numbers, because a triage product that overstates its confidence is worse than
no triage at all.
