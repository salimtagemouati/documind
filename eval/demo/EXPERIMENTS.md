# Public demo without a model: experiment log

Dataset `documind-demo-v1`, SHA-256 `d1950d488172d5ea764caef18a051ed05eabdfe0e276a53924c8a8987aba576e`: 151 development and held-out questions (74 / 77) and the 30 questions the demo itself offers. Fictional documents, AI-drafted labels, unreviewed. The same author wrote the documents, the questions and the rules.

## Baseline, before any change

Code of `main` at `07a55a6`. A passage was accepted when it shared one word with the question. Development and guided questions only; the held-out questions were not run.

| | Guided (30) | Development (74) |
| --- | ---: | ---: |
| Right overall | 22 | 28 |
| Answerable questions answered correctly | 19 of 27 | 19 of 44 |
| Declined when the files hold no answer | 2 of 2 | 7 of 27 |
| Unsupported answers | 7 | 30 |

## Development of the new selection

Tuned on the development questions, on `near_misses.txt` (53 questions close to the files but not answered there) and on `unrelated.txt` (96 general-knowledge questions, each put to eight files).

- First version: 56 of 74 development questions right, 3 unsupported, 15 answerable questions declined. Causes: capitalised labels taken for company names, headings ignored, "Q4" not linked to "quarter".
- "How do I write a resume?" returned a summary, because French "résume" loses its accent. "What was Q3 revenue?" returned Q4. "What is the monthly fee?" returned a percentage, then "twelve months". Each was corrected by its cause.
- Final: 73 of 74 development questions, 30 of 30 guided, 0 replies to 768 unrelated pairs. These numbers are from questions the rules were tuned on.

## Freeze record, written before any held-out question was run

- Answer code: SHA-256 of `local_excerpts.py`, `excerpt_answers.py`, `excerpt_words.py`, `ai_service.py`, `rag_service.py`, `scope.py`, joined in this order: `a01d5887cf3c29adcdb754b441af022d812f7bce1f28f0e6d1b706c279a15bea`.
- Both versions answer the 77 held-out questions once. The result is reported whatever it shows.
- Known weakness of this test: the author of the rules also wrote the held-out questions, before the rules, and general vocabulary was chosen by the same person.

## Held-out result, scored once, code of commit `141e7b8`

| 77 questions | Original | New |
| --- | ---: | ---: |
| Right overall | 37 | **64** |
| Answerable questions that got an answer | 34 of 47 | 36 of 47 |
| Answerable questions answered correctly | 26 of 47 | **35 of 47** |
| Declined when the files hold no answer | 11 of 27 | **26 of 27** |
| Unsupported answers | 24 | **2** |
| of these, on unrelated or merely similar questions | 8 of 15 | 0 of 15 |
| Another company's value | 6 | 0 |
| Answers with an extra passage beside the point | 28 of 53 | 3 of 38 |

The two unsupported answers: "How much memory does a node need?" quoted the size of the MemTable, and "What is the maximum compensation?" quoted the wrong sentence about liability. Eleven answerable questions were declined, eight of them reworded or about several files.

## Corrections after the held-out result

The used held-out set is a regression check from here on.

- "Send", "handled" and "respecter" counted as facts missing from the files. They are now ignored like "does".
- "Restored" did not reach the entry "restore". Common endings are now removed before the lookup.
- "What are the opening hours?" now accepts a sentence with two times of day.
- Two items of the same list that fit equally well are quoted together.
- Not corrected: rewordings that need two sentences or real understanding ("Is my computer covered against theft?").

## Second freeze, written before the confirmation questions existed

Answer code, same six files: `57324d7b9d5d305c1ad98005390f6228c64167f5416f71ee3de97a3f68db3de2`. The questions of `documind-demo-v2` are written after this record and run once.

## Confirmation result (v2), scored once, code of commit `6e4d7be`: not good enough

`documind-demo-v2`, SHA-256 `8ad60ec65724ae03d6d28b48c7704e405709562c37b2e5b4012f08ba71994364`, 61 new questions, mostly on new files.

| 61 questions | Original | Second freeze |
| --- | ---: | ---: |
| Right overall | 30 | 42 |
| Answerable questions that got an answer | 28 of 38 | **20 of 38** |
| Answerable questions answered correctly | 21 of 38 | **19 of 38** |
| Declined when the files hold no answer | 8 of 22 | 22 of 22 |
| Unsupported answers | 18 | 0 |

The rules never quoted something beside the point, but on files they were not tuned on they refused almost half of the questions that had an answer. The development result (43 of 44) had hidden this. This version is not used.
