# Public demo evaluation

Does the public demo quote the right sentence, and does it stay silent when the files hold no answer? It runs no language model, so these results say nothing about private mode. Search is measured elsewhere, in `eval/datasets`.

```bash
backend/.venv/bin/python eval/demo/run.py --split guided --name check --dry --show --require-all   # CI runs this
backend/.venv/bin/python eval/demo/run.py --split dev --name check --dry --show
```

`--revision <commit>` runs the application code of another commit on the same questions.

| Path | Content |
| --- | --- |
| `datasets/v1` | 181 questions: 30 guided or suggested, 74 for development, 77 held out |
| `datasets/v2` to `v6` | Held-out questions, one new set for each frozen version. **All are used now**: a new claim needs a new set |
| `datasets/fit` | Practice questions the weights were fitted on, together with v1 to v5 |
| `results` | Each set, for the original demo and the version frozen before it |
| `EXPERIMENTS.md` | Every freeze and result, including the ones that failed |
| `fit.py` | Fits `backend/app/services/excerpt_weights.json` |
| `build_word_table.py` | Builds `backend/app/services/word_vectors.npz` |
| `write_questions.py` | Words new questions with a local model |

An answer is right when the quoted text contains the expected snippet from an allowed page. "Unsupported" means that something was quoted and it does not answer the question. The closest passage shown under "Not enough information" is counted separately, never as an answer.

All documents are fictional. Questions in v4 to v6 were worded by Qwen 3.5 9B on this computer and labelled by the author. **No label has been reviewed by anyone else.**

The word table was computed once with Qwen3-Embedding-0.6B (Apache 2.0): 22,090 English and French words, 1.8 MB. The demo only looks words up in it; no model runs there.
