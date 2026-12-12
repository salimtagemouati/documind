# documind-retrieval-v2

A page-level retrieval benchmark of 14 fictional documents (88 pages) and 88 questions in English and French. SHA-256 of `dataset.json` is in `SHA256`. License: CC0-1.0.

## Status

**Labels are author-supplied and unreviewed.** Documents, questions, evidence pages, quotes and expected answers were drafted with an AI assistant (Claude) on 2026-12-12 and checked mechanically only: every evidence quote occurs on its page, every reference exists, and splits share no document or question. No person other than the author has validated them. Follow [REVIEW.md](../../REVIEW.md) before describing any result on this dataset as validated.

## Provenance and redistribution

Every organisation, person, address and figure is invented for this dataset; no third-party text is included, so there is nothing to attribute or license beyond CC0. `build_dataset.py` regenerates `dataset.json` byte for byte (a test enforces it). The two 30-page manuals are generated from templates with fixed seeds (2027 and 2028), so their near-duplicate pages are reproducible distractors.

## Design

| | dev | test (held out) |
| --- | ---: | ---: |
| Documents | 7 | 7 |
| Pages | 44 | 44 |
| Questions | 44 | 44 |
| Questions with gold pages | 40 | 40 |
| French questions | 6 | 6 |

Splits are by document: a document, and every question about it, belongs to one split. Both splits have the same category mix:

| Category | Per split | What it tests |
| --- | ---: | --- |
| single_document | 5 | One fact on one page |
| table | 4 | A row of a pipe-delimited table |
| numerical | 4 | Pages needed for a calculation (two are multi-page) |
| cross_document | 3 | Evidence in an agreement and its amendment |
| contradictory | 2 | Two documents disagree with no stated precedence; both pages are gold |
| ambiguous | 3 | Several readings; every page answering one is gold; expected behaviour `clarify` |
| unanswerable | 4 | No supporting page; one names a site that does not exist among near-duplicates |
| long_document | 5 | Target page inside a 30-page manual |
| distractor | 4 | Near-identical pages for other sites in the same manual |
| paraphrase | 5 | Question wording avoids the page's vocabulary |
| multilingual | 5 | French→French, English→French and French→English |

`tags` record secondary properties (for example a long-document question that is also a distractor). `expected_behavior` (`answer`, `abstain`, `report_conflict`, `clarify`) and `expected_answer` support separate answer-level evaluation; they do not affect retrieval scores.

## Use

Tune on `dev`. Score `test` once with a frozen configuration and `--allow-heldout`, and record it. The held-out labels are public, as in most open benchmarks; keeping them out of tuning is a discipline, enforced only by the CLI's refusal without the flag.

## Known limitations

* Small: 40 answerable questions per split gives wide confidence intervals.
* Short pages (≈20–80 words). Most documents have two or three pages, so with `--scope selected` retrieval of short documents nearly saturates at K ≥ 3; use `--scope corpus` and rank-sensitive metrics for discrimination.
* Synthetic, clean text: no OCR noise, layout, headers or footers. Tables are pipe-delimited text.
* One author (AI-assisted). Style and question phrasing are homogeneous.
* French coverage is 12 questions over two documents.
* A real-document extension from redistributable sources (for example public-domain government publications), with URLs, retrieval dates and checksums, is planned as a separate version.
