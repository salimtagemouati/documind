# Why the fallback could mislead: root causes

Written on 2026-12-30, before the fix. Principle: **no answer is better than unrelated evidence presented with confidence.**

## Method

The 19 cases that Qwen 3.5 9B missed in `documind-answers-v2` were reviewed. The 11 that ended in the extractive fallback were replayed, and this time the rejected replies were captured. Those questions are spent: they explain the problem and cannot show that a fix works.

## Result

| Where it failed | Cases | What happened |
| --- | ---: | --- |
| **Validation**, then fallback | 10 | **The model was right.** The validator rejected the reply, and the fallback replaced it with something worse |
| Generation, then fallback | 1 | The model invented a chlorine dose. The validator rejected it correctly; the fallback then showed a cross-reference as the answer |
| Generation: declined with the page in front of it | 5 | Reworded questions |
| Generation: wrong answer, valid quotes | 2 | One unrelated clause, one replaced value |
| Generation: hedged instead of declining | 1 | |
| Retrieval | 0 here | That benchmark adds a missed page. In the recorded searches behind it, 25 of 110 questions lacked an expected page among the first six |

Earlier reports said the cause was unknown because rejected text is not stored. They blamed the model for four missed conflicts. That was wrong: the model reported both versions every time.

## Causes

### 1. The figure check counts numbers that are not claims (validation)

Every number in the answer must occur in a quote. These were treated as unsupported figures:

| Written by the model | Why it is harmless |
| --- | --- |
| "Operating Memorandum **No. 2** records..." | Part of the document's name |
| "**E2** states 20% and **E6** states 35%" | The evidence identifiers we gave it |
| "**1)** ... **2)** ..." | List numbering |
| "**14** rue des Cèdres" | Part of the document's name |
| "section **66**" | The heading of the cited page |

Reporting a conflict almost requires naming the documents, so this check failed most often exactly there.

### 2. The conflict check ignores who the document is about (validation)

If uncited evidence repeats the cited sentence with another figure, the reply is rejected as an unreported conflict. Two companies with the same standard clause look like a contradiction. Asked about Birchfield, the model answered 35% correctly, and was told to add the 20% from Alder Court's contract.

### 3. A one-letter slip in a quote discards the answer (validation)

The model wrote "rémunée" for "rémunérée". Exact matching protects against a dropped "not", but it also discards a harmless slip.

### 4. The repair cannot succeed (repair)

The message says which rule was broken, not which number. At temperature 0 the model repeats itself. In the replay no second attempt fixed anything.

### 5. The fallback ranks by shared words and has no minimum (fallback)

`matching_excerpts` shows the passages that share the most words with the question. One shared word is enough. It never asks:

- **whose** contract it is quoting. The company's name is in the running header, not in the clause, so the clause of the *other* contract scores the same;
- **whether the passage says anything.** A running header such as "Birchfield College Facilities Services Agreement, Page 20 of 31" shares two words with a question about Birchfield, and won;
- **whether it answers what was asked.** "Lost keys must be reported within one hour" shares "must", "within", "reported";
- **whether another document disagrees.** It shows one version without a warning.

It was written for the demo, where the sample documents are short and unrelated to each other.

### 6. Nothing checks the subject of a generated answer (missing check)

A valid quote proves that the text exists. Nothing proved that it was about the company, site or contract in the question. That is how Qwen 3.5 4B gave Osprey's figures for Heron.

### 7. The response cannot say "these disagree" or "which one?" (contract)

The only statuses are answered, insufficient evidence and extractive fallback. A conflict looks like any other answer, and an ambiguous question gets a guess.

## What the symptoms map to

| Symptom | Causes |
| --- | --- |
| Quotes from the wrong contract | 2, 5 |
| Figures belonging to another company | 5, 6 |
| Page headers presented as answers | 1, 5 |
| Irrelevant but valid citations | 5, 6 |
| Missing contradictory evidence | 1, 5, 7, and retrieval when only one version is found |

## Direction of the fix

1. Stop rejecting correct answers: ignore numbers that name documents, evidence, sections and list items, and say in the repair message what exactly was unsupported.
2. Resolve which documents the question is about, from the names in the question and in the documents, and refuse evidence from the others.
3. Check separately that each cited passage is about the same subject and answers the question.
4. Make the fallback earn its answer: right document, real sentence, requested attribute, compatible dates, no disagreement. Otherwise decline.
5. Give conflicts and ambiguous questions their own status.

The demo's own excerpt function is not changed by this work.
