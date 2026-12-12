# pagegold data formats

Version 1 of the contract, used by pagegold 0.1.x. Files are UTF-8 JSON. Duplicate object keys, `NaN` and `Infinity` are rejected.

## Dataset

```json
{
  "version": "my-benchmark-1",
  "license": "CC0-1.0",
  "documents": [
    {"id": "handbook", "title": "Employee Handbook", "split": "dev",
     "pages": [{"page": 1, "text": "Employees receive 25 days of paid annual leave."}]}
  ],
  "cases": [
    {"id": "leave", "split": "dev", "category": "single_document",
     "question": "How many days of annual leave do employees get?",
     "document_ids": ["handbook"],
     "supporting_evidence": [{"document_id": "handbook", "page": 1, "quote": "25 days of paid annual leave"}]}
  ]
}
```

| Field | Required | Rule |
| --- | --- | --- |
| `documents[].id` | yes | Non-empty string, unique. |
| `documents[].split` | yes | Non-empty string. A document belongs to exactly one split. |
| `documents[].pages[]` | yes | Non-empty list of `{"page": int ≥ 1, "text": string}`; page numbers unique within a document. Pages are physical, one-based. |
| `cases[].id` | yes | Non-empty string, unique across all splits. |
| `cases[].split` | yes | `dev` is the development split. Every other split is held out. |
| `cases[].question` | yes | Non-empty string. |
| `cases[].document_ids` | yes | Non-empty list of distinct document IDs, all from the case's own split. |
| `cases[].supporting_evidence` | yes | List of `{"document_id", "page"}` within `document_ids`, no duplicates. Empty means no page supports an answer. |
| `supporting_evidence[].quote` | no | If present, must occur on that page (whitespace-normalised). Lets reviewers and tools check labels mechanically. |
| `category`, `tags`, `language`, `expected_behavior`, `expected_answer`, `label_provenance`, `review_status` | no | Carried through to reports where relevant; never used for retrieval scoring. |

Validation warnings (not errors) flag the same question text, or a page of 40+ characters with identical text, in two different splits, both possible leakage.

The dataset is identified by the SHA-256 of its exact bytes. Any change, including whitespace, makes a new dataset; publish it as a new version rather than editing in place.

## Run

```json
{
  "dataset_sha256": "<64 hex characters>",
  "split": "dev",
  "scope": "selected",
  "run_metadata": {"name": "bm25", "anything": "you want recorded"},
  "rankings": {
    "leave": [{"document_id": "handbook", "page": 1, "score": 7.2}],
    "parking": []
  }
}
```

| Field | Required | Rule |
| --- | --- | --- |
| `dataset_sha256` | yes | Must equal the SHA-256 of the dataset file bytes. |
| `rankings` | yes | Exactly one entry per case of the scored split: no missing, extra or other-split IDs. |
| `rankings[id][]` | yes | Ordered best first. Each item `{"document_id": string, "page": int ≥ 1}`. Booleans, floats and numeric strings are rejected as pages. Duplicates are allowed and kept. |
| `score` | no | Number. If every item of a list has one, tied scores that could change a metric are reported. Order of the list, not the score, defines the ranking. |
| `split` | no | If present, must match the split being scored; also the CLI default. |
| `scope` | no | `selected` or `corpus`; if present, must match; also the CLI default. |
| `run_metadata` | no | Object; copied into reports. `name` becomes the run label. |

With scope `selected`, every page must belong to the question's `document_ids`. With scope `corpus`, any page of a document in the same split is accepted. Pages that do not exist are always rejected.

## Reports

`score --format json` returns `tool`, `tool_version`, `dataset` (`sha256`, `version`, `license`), `split`, `heldout`, `scope`, `k`, `notice`, `run`, `counts`, `means`, `by_category`, `cases` (per question: each metric, `ranked`, `missing`, `gold_ranks` with the first rank of each gold page in the full list, optional `unstable_ties`), `without_gold` and `warnings`.

`compare --format json` adds `baseline`, `candidate`, `mean_delta`, `summary`, `significance` (exact sign test and seeded bootstrap interval on the primary metric), per-case `status`, `delta`, `newly_missing`, `newly_found`, `gold_rank_changes`, and `gate` with the thresholds, `violations` and `passed`.

Page references in reports are `[document_id, page]` pairs. Field additions are compatible; removals or meaning changes bump the contract version.
