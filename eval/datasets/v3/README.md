# documind-retrieval-v3

A page-level retrieval benchmark for **long documents**: 12 fictional documents of 11 to 84 pages (418 pages, about 290 words each) and 120 questions in English and French. SHA-256 of `dataset.json` is in `SHA256`. License: CC0-1.0.

## Status

**Labels are author-supplied and unreviewed.** Documents, questions, evidence and expected answers were drafted with an AI assistant (Claude) on 2026-12-29 and checked mechanically only: every evidence quote occurs on its page, and the splits share no document or question. Follow [REVIEW.md](../../REVIEW.md) before calling any result on this dataset validated.

The dataset was committed before any retriever was run on it.

## Design

Splits are by document family: development uses facilities contracts, a lease, a brewery staff guide and a water-treatment manual; held-out uses packaging contracts, a lift maintenance contract, a library staff guide and a rail depot handbook. Each split has 60 questions, 55 of them with evidence.

| Category | Per split | What it tests |
| --- | ---: | --- |
| similar_contracts | 8 | One of two contracts with the same clauses and different values |
| paraphrase | 12 | Wording that avoids the page's vocabulary |
| amended | 4 | A clause and the later document that changes it |
| conflicting | 4 | Two documents that disagree, with no stated precedence; both pages are evidence |
| multi_page | 8 | Evidence on two pages |
| near_duplicate_pages | 8 | One of four almost identical pages in an 84-page manual |
| same_language_fr | 4 | French question, French document |
| cross_lingual | 7 | English question on a French document, or the reverse |
| unanswerable | 5 | No supporting page; not scored for retrieval |

Pages carry what real documents carry and short benchmarks lack: a running header, a table of contents that names every section, and references to other sections by title.

## Known limitations

* **Synthetic.** Each section page has one hand-written rule among generic prose built from 20 sentence patterns per language. Real pages hold several related facts, so real documents may be harder. The generic prose also makes the rule stand out, for keywords and for embeddings.
* Section titles describe their content. This helps every method.
* Both splits use the same sentence patterns, the same author and the same page layout, so the held-out split measures new content, not a new style.
* 55 scored questions per split give wide confidence intervals; categories of 4 to 12 questions are illustrations.
* No scans, tables, footnotes or layout. The longest document has 84 pages.
* Retrieval labels say nothing about whether an answer is right.
