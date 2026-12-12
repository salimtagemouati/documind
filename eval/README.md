# Score a retrieval pipeline

From a clone, run the page scorer with Python 3.11 or later. It uses the standard library and reads two local JSON files.

```sh
python3 eval/score_pages.py eval/examples/sqlite-dev.json -k 2
```

To evaluate another retriever, index the four development documents in `datasets/v1/dataset.json`. Run each development question against its selected document IDs. Emit the same JSON shape as the example. Supply the SHA-256 of the dataset bytes and map every development case ID to an ordered array of objects with `document_id` and one-based integer `page`. Use an empty array for zero results. Keep the candidate order, including duplicate pages from different chunks. Give the retriever only the documents and question. Gold evidence, expected answers and curated context belong exclusively to evaluation.

Add `--format markdown` for a table showing each question’s selected and missing pages. The JSON output gives per-case missing pages and macro means across the 28 cases with gold evidence. Precision divides unique relevant hits by K even for short lists. Recall divides by the number of distinct gold pages. RR credits the first hit, and binary nDCG discounts later hits. Duplicate pages consume a rank and receive credit once. The four questions without a gold page have separate returned-page counts. A retrieved page on a negative question cannot tell us whether the generator correctly abstained.

To export DocuMind's own development rankings, install backend requirements, then run:

```sh
backend/.venv/bin/python scripts/export_retrieval.py /tmp/documind-pages.json
python3 eval/score_pages.py /tmp/documind-pages.json -k 2
diff -u eval/examples/sqlite-dev.json /tmp/documind-pages.json
python3 -m unittest discover -s eval
```

The export calls the existing application SQLite retrieval and document balancing pipeline with reranking disabled. CI compares its ordered output to the reviewed snapshot. For an intentional ranking change, inspect affected cases and record both gains and losses before updating the snapshot. The source pages are fictional and the dataset declares CC0-1.0. See the [dataset notes](datasets/v1/README.md) and [measurement record](../docs/REVIEW_DEC_2026.md).
