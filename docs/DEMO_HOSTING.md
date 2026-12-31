# Hosting review of the public demo

Checked on 30 December 2026. Supabase and Render were not changed.

**Recommendation: keep the Vercel demo as the only public version.** The demo needs neither Render nor Supabase, and it runs on the free plan.

## What a visitor finds

| Address | State | Needs Render or Supabase |
| --- | --- | --- |
| [Public demo](https://documind-demo-one.vercel.app/demo) | Works. After a quiet period the server needs about 3 seconds to start | No |
| [Browser reader](https://documind-reader.vercel.app) | Works | No |
| [Old frontend](https://documind-frontend-pink.vercel.app) | Redirects to the public demo. Before, it advertised prices and signing in failed | No |
| Render API (`documind-api-fq31`) | Answers 503 after about 55 seconds: its database is unreachable | Yes |
| Website link on the GitHub repository | Opens the public demo. Before, it led to a Vercel login page | No |

## What works without the cloud database

Everything in the demo: guided questions, free questions, comparing files, page highlighting, and temporary accounts with uploads. Each server instance keeps its own SQLite file, so accounts and uploads disappear when the instance is recycled. That suits a demonstration and nothing else.

## What restoring the cloud version would take

1. Unpause the Supabase project.
2. Back it up, then apply migrations 007 and 008. Never 000 or 009, which are for the private version.
3. Deploy the current backend to Render with a provider key, and check its settings.
4. Replace the old frontend.

Supabase pauses free projects that are not used, so it would stop again. A model key adds a cost and a quota. The private version already shows what the cloud version would add.

## Done on 30 December 2026

- The website link and description on GitHub point to the public demo.
- The old frontend redirects to the public demo. Its former deployment, `dpl_AWBTpNmcBFBmsX8yzVGFqKbNbrSS`, is kept and can be promoted again.
- No live page and no file in this repository calls Render any more.

Left for the owner: suspend the Render service from its dashboard. Leave Supabase paused, and export its data before deleting anything.

## The slow first visit

Vercel's build log gave the cause: "Bundle size (316.78 MB) exceeds the standard size; optimizing dependencies." The standard size is 250 MB. For a larger Python function, the runtime log shows packages being fetched when it starts ("Using cached runtime dependencies"). Most of that weight was LiteLLM and other cloud packages that the demo never uses. The application also downloaded a tokenizer vocabulary and LiteLLM's price list at each start.

`scripts/build_vercel_demo.py` leaves those packages out, and the code imports them only when a feature needs them. Vercel's build tool, run locally, no longer reports an oversized bundle.

| | Before | After |
| --- | ---: | ---: |
| Linux packages, unpacked | 354 MB | 131 MB |
| Loading the application on a laptop | 2.0 s | 0.5 s |
| First answer of the server on Vercel after a quiet period | 7 to 21 s, mostly about 18 s | 3.1 and 3.3 s |
| Fresh start right after a deployment, from the server logs | 17.6 and 18.0 s | 2.5 and 2.5 s |
| Later answers | about 0.3 s | about 0.3 s |

Measured on 30 and 31 December 2026 from one computer in Europe; the server runs in the United States. "After" has only four starts. The time until a visitor can click in the demo is longer than the first answer, because the page then signs in and loads the file list. With a running server that took 0.9 to 3.2 seconds in three tries. It was not measured with a cold one.
