# Answer evaluation

Grades cited answers from local models on fictional bilingual documents. It is separate from [pagegold](../README.md), which scores page retrieval and stays free of providers.

```bash
make eval-answers                                   # the configured LM Studio model, development split
make benchmark MODELS="qwen/qwen3.5-9b OTHER_ID"    # installed models, one loaded at a time
```

- `datasets/v1`: 66 cases, 36 development and 30 held-out, on separate documents. `build_dataset.py` checks that every gold quote occurs on its page. Labels were drafted by an AI assistant together with the documents and are **unreviewed**.
- `datasets/v2`: 144 cases built from `documind-retrieval-v3` to compare models, with six supplied pages each and 24 cases whose page is withheld. Run it with `run.py --dataset 2 --compare MODEL MODEL`. Its misses have been read, so do not use it to test a fix.
- `datasets/v3`: 92 cases (40 development, 52 held-out) about wrong companies, missing answers, contradictions, replaced versions and ambiguous questions. Evidence is what the application's own search returned (`search-*.json`). Used to compare two versions of the answer pipeline: `compare.py`, graded by `grade_v3.py`. Both splits are now examined.
- `datasets/v4` (26 cases) and `datasets/v5` (14 cases in both document orders): small sets written to test corrections made after the v3 and v4 results. Also examined now.
- `grade.py`: deterministic, standard library only. Each measure has its own denominator, and there is no combined score.
- `run.py`: sends each question through the application's own prompt, validation and repair step. All readable pages of the selected documents are supplied, so results describe generation, not retrieval.
- `RUBRIC.md`: the human review that automatic grading cannot replace. It has not been carried out.
- `EXPERIMENTS.md`: every run and change, including failures.

What the numbers cannot show: whether prose is misleading around a correct figure, how the model behaves on long or badly scanned documents, and anything beyond 66 short cases. Time to the first token is not reported, because the application validates a complete reply before showing it.
