# Independent review of evidence labels

Every label in `datasets/v1` and `datasets/v2` was supplied by the dataset author; v2 labels were drafted with an AI assistant. None has been independently reviewed. This workflow lets at least two people check them without trusting the author or each other.

## Rules

1. Reviewers are people who did not write the questions or labels, and they are not AI systems. pagegold cannot verify this: the maintainer running the review records who took part and how they were recruited.
2. Use **blind** mode by default. Reviewers see the questions and the full page text, not the proposed evidence, and select supporting pages from scratch. Use **verify** mode only for a second pass, and report it as such.
3. Reviewers work independently: no shared notes, no model output, no looking at the dataset file.
4. Disagreements are adjudicated by a third person who records the decision and its reason. Accepted changes go into a **new dataset version** with a new checksum. The reviewed version records `review_status`, reviewer count and the agreement summary. The old version is never edited.
5. Held-out (`test`) cases are reviewed the same way. Reviewing them does not count as tuning, because no retriever result is shown.

## Steps

```sh
cd eval
python3 -m pagegold review-export --dataset datasets/v2/dataset.json --split dev --mode blind --out review/dev
# Give review/dev/packet.md and a copy of review/dev/form.csv to each reviewer.
# Each reviewer fills supporting_pages (e.g. "harbor-lease:2; harbor-amendment:1"),
# no_supporting_page (yes/no), confidence, notes, and the same reviewer_id on every row.
python3 -m pagegold review-summarize review/dev/alice.csv review/dev/bilal.csv \
  --dataset datasets/v2/dataset.json --split dev --mode blind --json-out review/dev/summary.json
```

The summary reports, for every pair among the dataset labels and each reviewer, the share of questions with identical page sets and Cohen's kappa over every (question, page) decision. Questions where any reviewer disagrees with another or with the labels are listed under `needs_adjudication`. Forms with unknown cases, pages outside a question's documents, missing rows, contradictory answers or a shared reviewer ID are rejected.

## Known judgement calls for reviewers to examine in v2

* Questions answered by absence (for example `d-cross-03`, "Which Northwind document requires multi-factor authentication?") label only the page that states the rule, not the document that is silent.
* Ambiguous questions label every page that answers one interpretation; `expected_behavior` is `clarify`.
* Unanswerable questions have empty evidence even when a page states the information is missing ("The lease does not name a chief executive").
* Multi-page numerical questions (`d-num-03`, `t-num-03`) require both the rule page and the figure page.

No review has been run yet. Do not describe v2 as validated until a summary from at least two independent reviewers and the adjudication record are published with a new version.
