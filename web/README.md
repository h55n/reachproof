# The product site

A single static page. No framework, no build step, no network calls: `index.html`, `style.css`,
`app.js`, and `data.js`, which is generated from `results/` and `data/<app>/audit.json`.

Open `index.html` in a browser and it works. Host it anywhere that serves files.

What a visitor does: pick one of the four applications, pick an advisory from its real OSV
findings, press **Trace reachability**. The answer is the verdict, the call path quoted at
file:line, and what a manifest scanner and a text search would have said about the same finding.

## Regenerating the data

```
python3 web/gen_data.py     # rewrites web/data.js from results/ and data/<app>/audit.json
```

Run `make eval` first if `results/` is not current. The page never computes anything itself: it
is a reader over the frozen run, so the numbers on the site are the numbers `make eval` prints.

## Deploying

Any static host works. The site is four files totalling about 220 KB, 208 KB of which is the
finding data.

**GitHub Pages** (free, no card). Push the repo, then Settings → Pages → Source: *Deploy from a
branch*, branch `main`, folder `/web`, Save. The site lands at
`https://<user>.github.io/<repo>/` within a minute. A `CNAME` file is not needed for that.

**Cloudflare Pages** (free, no card). Create a project, connect the repo, set build command to
none and output directory to `web`. Or upload the `web/` folder directly with
`npx wrangler pages deploy web --project-name reachproof`.

**Vercel** (free, no card). `npx vercel deploy web --prod` from the repo, or import the repo and
set the output directory to `web`.

None of these need a build step or an environment variable.
