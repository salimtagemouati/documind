# Answer experiments

Dataset `documind-answers` v1, SHA-256 `67935ec1cbbb315226665c5a44272cb146124eb9377d00412ea9ab5720470271`. Scope: generation only. The held-out split has not been scored.

## 1. First development run, 2026-12-29

`qwen/qwen3.5-9b`, MLX 4-bit, LM Studio 0.4.32, 8192 context, temperature 0, thinking off. Other work was running on the machine, so its timings are not used.

| Measure | Result |
| --- | --- |
| Every expected fact present | 28 of 30 |
| Conflict: both versions reported | 0 of 2 |
| Correct abstention | 6 of 6 |
| False abstention | 0 of 30 |
| Extractive fallbacks | 3 |
| Repairs that succeeded | 0 of 3 |

Causes of the three fallbacks:

- `dev-conflict-01` and `dev-conflict-02`: **a defect in our validation.** The model reported both versions and quoted both, but named its source "Amendment 1", and the check treated "1" as an unsupported figure.
- `dev-warranty-02`: the model corrupted a French word inside a quote ("mécanmechanismes") and repeated it on repair. Rejecting the quote was right. The extract that replaced it contained the correct fact.

Change made after seeing these cases: a numbered label is no longer checked as a figure when it occurs in the name of a cited document. Any other use of the same number is still checked. Both conflict cases then passed when run alone.

Not changed: quotes are not matched approximately. A near match could hide a dropped "not".

Open: the repair step has not helped yet. At temperature 0 the model tends to repeat its first reply.

## 2. Second development run, 2026-12-29

Same model and settings, after the label change. Results: [results/v1/dev](results/v1/dev). Facts 30 of 30, conflicts 2 of 2, abstention 6 of 6, one extractive fallback (`dev-warranty-02`), no repairs that succeeded. Median 3.7 s, p95 8.1 s, with a browser session running for part of the time. One rule was changed after reading these cases, so this is not an unbiased estimate.

### Freeze record

At 2026-12-29T17:07:25Z, before any held-out question was asked, these were frozen: model `qwen/qwen3.5-9b` (MLX 4-bit, LM Studio 0.4.32), 8192 context, temperature 0, thinking off, 512 output tokens.

| File | SHA-256 |
| --- | --- |
| `backend/app/services/grounded.py` | `37708f4b59bcebbe48bbd55979f81b3442ef4e468bce77e90542c30816f1f2a7` |
| `eval/answers/grade.py` | `0d5c5c117721e6723a2e993e7f7de7ed3a48093ee490e5c0b18149d88f1e3ff2` |
| `eval/answers/run.py` | `5b84c3824d112269d8e85479d0cc1fce3cf4e615b7223d32fa90d974f212f86c` |
| `eval/answers/datasets/v1/dataset.json` | `67935ec1cbbb315226665c5a44272cb146124eb9377d00412ea9ab5720470271` |

The held-out split is scored once with this configuration. Choosing between models must use the development split.

## 3. Held-out split, scored once, 2026-12-29

Frozen configuration above, 30 cases. Results: [results/v1/heldout](results/v1/heldout).

| Measure | Result |
| --- | --- |
| Every expected fact present | 24 of 25 (English 12 of 13, French 12 of 12) |
| Unanswerable questions declined | 5 of 5 |
| Answerable questions wrongly declined | 0 of 25 |
| Conflicting documents: both versions reported | 0 of 1 |
| Latency p50 / p95 | 4.3 s / 6.7 s |

The miss is `heldout-conflict-01`. The validator rejected both replies with `unsupported_figure`, and the extractive fallback quoted only one of the two versions. The rejected text is not stored, so whether the model or the validator was wrong is unknown. Nothing was changed in response, and this split must not be used for tuning. Conflicting documents are the weakest area measured: 2 of 2 on dev only after a rule change, 0 of 1 here.

## 4. Qwen 3.5 4B against 9B, 2026-12-29

### Freeze record, written before either model answered these questions

Version 1 cannot compare models fairly: its development questions shaped the rules while 9B was running, and its held-out questions are spent. `documind-answers-v2` was built for this comparison from the questions of `documind-retrieval-v3`. SHA-256 `7900d7b847707248653e227be23b0ba9f174db89d4a138d4fc2c1b7829ed5530`, labels unreviewed.

- 144 cases, 110 of them with an expected answer (8 conflicts) and 34 where declining is right. Of those 34, 24 are **withheld** cases: a real question, without its page, with the most similar wrong pages instead.
- Each case supplies six pages, taken from the recorded search run of the application.
- Same machine, same runtime, both models MLX 4-bit, 8,192 context, temperature 0, thinking off, 512 output tokens. One model is loaded at a time; the embedding model and the private stack stay running for both.
- `backend/app/services/grounded.py` and `grade.py` are unchanged since the freeze in section 2. `run.py` changed: the key setting that private mode now needs, the supplied pages, and memory sampling.

Rule fixed in advance: **9B stays the default** unless 4B is at least level on expected facts, on declining, and on conflicts. If 4B is slightly worse but much faster, it is described as an option for machines with less memory, not as the default. The two-sided sign test is over cases that one model gets right and the other wrong.

This set is spent for prompt or rule tuning once its misses have been read.

### Result

Commit `b095c6e` holds the freeze. Results: [results/v2/comparison](results/v2/comparison). 9B ran first, then 4B, on a MacBook Air M5 with 16 GB.

| Measure | 9B | 4B | Only 9B right / only 4B right, p |
| --- | ---: | ---: | --- |
| Every expected fact present | 93 of 110 | 90 of 110 | 11 / 8, 0.65 |
| English / French | 71 of 80 / 22 of 30 | 66 of 80 / 24 of 30 | |
| Declined when it should | 32 of 34 | 30 of 34 | 4 / 2, 0.69 |
| Conflicts: both versions reported | 4 of 8 | 4 of 8 | 2 / 2, 1.00 |
| Declined although the page was there | 5 of 110 | 8 of 110 | |
| Quotes contain the expected facts | 93 of 105 | 90 of 102 | |
| Quote present on the cited page | 107 of 107 | 106 of 106 | enforced by the application |
| Extractive fallbacks | 12 | 12 | |
| Latency p50 / p95 | 11.8 s / 20.9 s | 5.0 s / 9.8 s | |
| Free memory, median / lowest | 20% / 11% | 30% / 16% | |
| Swap used, start / highest | 5.8 / 8.1 GB | 6.9 / 6.9 GB | |

**By the rule fixed in advance, 9B stays the default**: 4B is not level on facts or on declining. The differences are small enough to be chance, so this does not show that 9B is better.

Reading the misses:

- **4B gave another company's figure as the answer in two of the 24 withheld cases** (`h01`, `h04`): asked about Heron, it quoted Osprey's contract. 9B gave no wrong figure there; its two misses were a hedged reply and a useless fallback passage.
- 9B gave two wrong answers with valid quotes: `h17` (three days instead of forty-five minutes) and `h21` (the old lead time instead of the amended one). 4B gave two as well: `h24` and `h27`, each reporting only one of two versions.
- **The extractive fallback is a weakness of the application, not of a model.** After a rejected reply it can quote the wrong contract (`d05`) or only a page header (`d28`, `d51`). All four conflicts missed by 9B ended there. The rule that rejects a reply with an unsupported figure caused most of these; the rejected text is not stored, so whether it was right is unknown.
- Paraphrases were often declined although the page was supplied: 5 times by 9B and 7 times by 4B.

Limits: memory and swap are for the whole machine, with Docker, the embedding model and other applications running. 9B ran first and pushed other programs into swap, which may have slowed it and left more room for 4B. Prompts and rules were developed with 9B, which favours it. The facts are matched as words, so a right word in a wrong sentence passes.

Nothing was changed in response. These questions must not be reused as a test after a fix.

## 5. A safe fallback: original against improved pipeline, 2026-12-30

Why it was needed: [root causes](../../docs/private-platform/FALLBACK_ROOT_CAUSES.md). Section 4 said the model missed four conflicts and that the cause of the rejections was unknown. The replay showed that the model had reported both versions, and that the validator had rejected correct replies.

### Development

`documind-answers-v3`, development split, plus the spent questions of v2 as a regression look. What was tried, including what failed:

| Step | Dev result | Kept |
| --- | --- | --- |
| Original pipeline | 36 of 40; four answers with another company's value | |
| Names, new statuses, and a second model call that checks every answer | 32 of 40; no wrong company, but **7 right answers refused** | No: the second call was wrong more often than the answers, and changed its mind between runs |
| Second call only where names cannot decide; replaced versions pointed out once | 40 of 40 | Yes |
| The same on 144 spent v2 questions | 132, against 125 before; **three answers for another site of the same manual** | Led to the "several sites" category, five development and six held-out questions |
| Sites that take each other's place in the same phrases; replacement judged by sentence; words borrowed from another section; quotes that share no word with the question | 45 of 45 | Yes |

The grader was made stricter during development: a needless conflict label or a needless question now counts as wrong. One development label was corrected ("lundis").

### Freeze record, written before either pipeline answered a held-out question

- Dataset SHA-256 `a1e88c34f4defc1fa0c412eb31eebbaec2d6df108fff6458876f9efc08b97594`, 58 held-out cases, labels unreviewed.
- Improved pipeline: SHA-256 of `grounded.py` and `scope.py` together `06d693abab18f0272b37b4fb7c5f91083283a9843edc5eb84eec839fe8fd4e8a`. Original: `grounded.py` at commit `51fde80`, `37708f4b59bcebbe48bbd55979f81b3442ef4e468bce77e90542c30816f1f2a7`.
- Grader `grade_v3.py`: `b4bdf526e21a924927a18809cd0266577f35dd04187d0616db93c8dd77ae9fa0`.
- Both run on the same machine with `qwen/qwen3.5-9b` (MLX 4-bit), 8,192 context, temperature 0, thinking off, 512 output tokens, and the same recorded search results. The original gets what the application gave it: no file name for a question about one document.
- The fallback alone is also measured on every question, for both, because a real rejection may be too rare to measure its precision.
- Each configuration is scored once. The comparison is reported whatever it shows, and nothing is tuned afterwards.
- The fix counts as an improvement only if wrong-entity answers fall **and** coverage of answerable questions does not fall by more than two cases.

### Held-out result, scored once, frozen code of commit `8f96879`

Results: [results/v3/heldout](results/v3/heldout/comparison.md). `documind-answers-v3`, 58 held-out questions, evidence from the application's own search (at most 6 passages for one document, 8 for two).

| Measure | Original | Improved |
| --- | ---: | ---: |
| Right overall | 51 of 58 | 54 of 58 |
| Value of another company, contract or edition | **5 of 51** | **0 of 51** |
| Of the answers shown: wrong or incomplete | 7 of 42 | 2 of 40 |
| Answerable questions answered at all | 42 of 42 | 40 of 42 |
| Answerable questions answered correctly | 35 of 42 | 38 of 42 |
| Declined when there was no answer | 16 of 16 | 16 of 16 |
| Conflicts: both versions given / labelled as a conflict | 3 of 4 / 0 of 4 | 4 of 4 / 3 of 4 |
| Ambiguous question: asked which one | 0 of 3 | 3 of 3 |
| Every expected sentence quoted | 36 of 42 | 34 of 40 |
| Fallbacks that were right | 10 of 16 | 1 of 1 |
| Latency p50 / p95 | 4.7 / 20.9 s | 6.2 / 23.4 s |

The rule fixed in advance is met: wrong-entity answers fell and coverage fell by two. **The overall gain, 6 better and 3 worse, can be chance (two-sided sign test p = 0.51).** The improved version is slower.

The fallback alone, on all 58 questions: the original showed something every time, 21 right overall, 13 with another entity's value. The improved one showed 15 answers to answerable questions and was right overall 28 times, **with one value of another entity**.

Misses of the improved pipeline: a yes/no question whose own number was repeated in the answer (`h41`, also missed by the original); a comparison of two editions refused because a quote was not exact (`h44`); a comparison answered correctly but presented as "which one do you mean?" (`h45`); an answer that left out the source of the water (`h54`). The fallback alone also quoted two related but useless sentences (`h13`, `h31`); with a model, a second check looks at those.

### Two corrections after the held-out result

This split is now spent. Two defects it showed were corrected in the code, and nothing else was changed:

1. The first site listed on a page was not recognised as a counterpart of the others, because phrases ran on across paragraphs. This produced the wrong value above.
2. A question that names both documents could be answered with "which one do you mean?".

So **the shipped code is not the code measured above**. It gets its own unseen test:

### Freeze record of the confirmation set, written before either pipeline saw it

- `documind-answers-v4`: 26 new questions on seven new fictional documents, all held out. SHA-256 `7160b1b6bb3cbc24e9ab717833e080fb07b2c24a16ab5911633d3ba6e7413584`. AI-drafted, unreviewed, written after the corrections by the same author.
- Corrected pipeline: SHA-256 of `grounded.py` and `scope.py` together `3c62250d848c3372b72452750ffb576c47556ae962d663968f47caf2a281a766`. Original, grader, model and settings as before.
- Scored once for each pipeline and reported whatever it shows. No further change to the answer rules follows from it in this release, except for a wrong-entity answer, which would block the release.

### Confirmation result (v4), scored once, code of commit `1d64895`

Results: [results/v4/heldout](results/v4/heldout/comparison.md), 26 questions.

| Measure | Original | Corrected |
| --- | ---: | ---: |
| Right overall | 23 of 26 | 25 of 26 |
| Value of another company, contract or edition | 2 of 23 | 0 of 23 |
| Answerable questions answered at all | 18 of 18 | 18 of 18 |
| Declined when there was no answer | 8 of 8 | 8 of 8 |
| Latency p50 / p95 | 3.5 / 10.8 s | 5.0 / 11.1 s |

3 better, 1 worse, sign test p = 0.63. The miss is a correct answer without the figure the label asks for. The fallback alone showed another entity's value 7 times with the original and never with the corrected code; it did quote "The kitchen plan in annex C is not attached" as an answer.

### A contradiction missed in the running application

Asked through the interface, a conflict question from the development set answered "14 lorries" and left out the second document. **The benchmark had hidden this.** The application puts the best passage of each selected document first, in the order they were selected. The recorded cases list passages in search order over both documents. With the inspection report selected first, 2 of 6 answers in the running application dropped a version.

Correction: when a document that is in scope has a sentence about what was asked, with another figure, and the answer does not cite it, the model is told once. `compare.py --order app` and `app-swapped` now use the application's order.

### Freeze record of the order test, written before either pipeline saw it

- `documind-answers-v5`: 14 new questions on four new documents, 5 contradictions, 7 where both documents hold figures that do not contradict each other, 2 without an answer. SHA-256 `96119333033654b395a471dcd20bd8490cb4ff67e1b9147e556a8796e3bb11db`.
- Pipeline: SHA-256 of `grounded.py` and `scope.py` together `e6e3fc9b3219e8b1b4aa050d2f7444f0920ae7d6eaae212dac8f405d8e9ac471`. Original, grader, model and settings as before.
- Each question is asked in both document orders, once per pipeline, and reported whatever it shows.

### Result of the order test (v5), scored once, code of commit `53bd139`

Results: [results/v5/heldout](results/v5/heldout/comparison.md). 14 questions, each in both document orders.

| Measure | Original | With the contradiction check |
| --- | ---: | ---: |
| Contradictions: both versions given | 10 of 10 | 10 of 10 |
| Contradictions: labelled as such | 0 of 10 | 10 of 10 |
| No contradiction: answered plainly and correctly | 13 of 14 | **10 of 14** |
| Declined when there was no answer | 4 of 4 | 4 of 4 |

**The new check did not show the benefit it was written for on this set**: the original also gave both versions here. And it exposed a new mistake. Four answers were labelled "the sources disagree" although the second document only failed to mention the subject. In one question, asked in both orders, the price of a lost helmet was shown beside that of a lost key.

One last correction followed: when one side of a "conflict" speaks about something else, the model is told once. The first version of this correction broke a real conflict, because it counted words that only name the document. It was corrected twice with this set, which is therefore spent.

### Final code, on questions already examined

SHA-256 of `grounded.py` and `scope.py` together: `33add9a52a33521cb100c1d17e2140209ccc27640b629096fd9ac245ebd6b49d`. Passages in the application's order. The committed code has one more change, to display only: quoted versions are preceded by the name of their document (`3a6fe73f859ef91f61dde225048960ef91af1faacc596b9b737dafc9cc117afc`). **This is a regression check, not evidence on unseen questions.**

| Set | Right overall | Another entity's value | Answerable questions answered | Declined when it should | Latency p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| v3 development | 45 of 45 | 0 of 40 | 33 of 33 | 12 of 12 | 4.8 / 10.2 s |
| v3 held-out | 54 of 58 | 0 of 51 | 39 of 42 | 16 of 16 | 4.4 / 23.1 s |
| v4 | 25 of 26 | 0 of 23 | 18 of 18 | 8 of 8 | 3.9 / 10.1 s |
| v5, both orders | 28 of 28 | 0 of 18 | 24 of 24 | 4 of 4 | 3.3 / 7.7 s and 4.4 / 10.2 s |

Misses: `h26` and `h44` (v3) are declined because the model's quote is not exact twice in a row; `h41` as before; `h54` gives an incomplete answer; `h22` (v4) is right but shorter than the label. The cause of the inexact quotes was not studied.

What the unseen results support: across the v3 and v4 held-out questions, before each correction that followed, the original showed another entity's value in 7 of 74 cases and the improved versions in none. The final code differs from those versions by the two contradiction checks above, which have no unseen test of their own beyond the one they first failed.

### Known limits after this work

- It compares words and names. Names written in lower case, abbreviations and misspelled names are not recognised, and the model is then the only safeguard.
- A name that no selected document contains is judged by the model. That check refused right answers when it was tried on everything.
- The application does not know today's date for this purpose. An amendment that takes effect later may be given as the current value.
- A contradiction is reported only if search returned both passages.
- Without a model, the fallback declines most questions (33 of the 93 answerable v3 and v4 questions got an answer) and can still quote a true but useless sentence.
- **The public demo without a model does not use these rules.** Its quote mode (`local_excerpts.py`) is separate and was left unchanged. Asked "Who won the 1998 World Cup?" about the sample services agreement, it quotes a sentence about "world-wide access". The code on `main` before this work does the same. *Later:* the demo got its own way of choosing a quote, measured separately in `eval/demo`, and declines that question.
- Reworded questions are declined although the passage was supplied: 9 of the 144 examined v2 questions.
