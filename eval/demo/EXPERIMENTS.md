# Public demo without a model: experiment log

Dataset `documind-demo-v1`, SHA-256 `d1950d488172d5ea764caef18a051ed05eabdfe0e276a53924c8a8987aba576e`: 151 development and held-out questions (74 / 77) and the 30 questions the demo itself offers. Fictional documents, AI-drafted labels, unreviewed. The same author wrote the documents, the questions and the rules.

## Baseline, before any change

Code of `main` at `07a55a6`. A passage was accepted when it shared one word with the question. Development and guided questions only; the held-out questions were not run.
