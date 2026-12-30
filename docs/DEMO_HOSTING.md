# Hosting review of the public demo

Checked on 30 December 2026. Nothing was changed on Render, Supabase or Vercel.

**Recommendation: keep the Vercel demo as the only public version, and stop sending visitors to the old one.** The demo needs neither Render nor Supabase, and it runs on the free plan.

## What a visitor finds

| Address | State | Needs Render or Supabase |
| --- | --- | --- |
| [Public demo](https://documind-demo-one.vercel.app/demo) | Works. The first visit after a quiet period took 19 to 21 seconds | No |
| [Browser reader](https://documind-reader.vercel.app) | Works | No |
| [Old frontend](https://documind-frontend-pink.vercel.app) | The page opens, but sign-in, sign-up and its demo fail. It still advertises prices, Gemini and FAISS | **Yes** |
| Render API (`documind-api-fq31`) | Answers 503 after about 55 seconds: its database is unreachable | Yes |
| Website link on the GitHub repository | **Redirects to a Vercel login page** | - |

The last row matters most: it is the first link a recruiter sees on GitHub.

## What works without the cloud database

Everything in the demo: guided questions, free questions, comparing files, page highlighting, and temporary accounts with uploads. Each server instance keeps its own SQLite file, so accounts and uploads disappear when the instance is recycled. That suits a demonstration and nothing else.

## What restoring the cloud version would take

1. Unpause the Supabase project.
2. Back it up, then apply migrations 007 and 008. Never 000 or 009, which are for the private version.
3. Deploy the current backend to Render with a provider key, and check its settings.
4. Replace the old frontend.

Supabase pauses free projects that are not used, so it would stop again. A model key adds a cost and a quota. The private version already shows what the cloud version would add.

## Proposed actions, each needing the owner's approval

1. On GitHub, set the website to the public demo and rewrite the description, which still says "Gemini + FAISS".
2. Redirect the old frontend to the public demo, or take it offline.
3. Suspend the Render service. Leave Supabase paused, and export its data before deleting anything.
4. Shorten the first visit. Loading the application takes 1.9 seconds on a laptop, 1.2 of them for a model library (`litellm`) that the demo never uses. Loading it only when needed should help; the effect on Vercel is not measured.
