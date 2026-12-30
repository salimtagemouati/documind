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

## Corrections after the confirmation result

- "Title words" were the first 260 characters of a file. In a short file that is half of its content, so its subjects lost half their weight. Now: file name, first line and the names in the opening.
- "Net Dollar Retention" was still read as a company name when a sentence began with it.
- A sentence that holds the amount, date or duration asked for now needs to cover 0.5 of the question, others 0.6. Both were set on all questions used so far. At 0.45, "How much does an iPhone cost?" got an answer from seven files.
- The vocabulary was widened by field (time, staff, building, services), not only by the words that had failed.
- A price word alone is never the subject.

On all 242 used questions: 231 right, 146 of 156 answerable ones correct, 2 unsupported. 96 general-knowledge questions put to 16 files: 0 replies in 1,536. **These are development numbers.**

## Third freeze, written before the questions of `documind-demo-v3` existed

Answer code, same six files: `05c164d30d9358068298916a89d77cab05b5f07521d0448c32f62506391eb1cf`.

## Third unseen set (v3), scored once, code of commit `73efb5f`: still refuses too much

`documind-demo-v3`, SHA-256 `5ecf506855803a4372a21301230ef123a5df434c50ee35fafe45621c25744da6`, 66 questions.

| 66 questions | Original | Third freeze |
| --- | ---: | ---: |
| Right overall | 35 | 42 |
| Answerable questions answered correctly | 23 of 42 | **19 of 42** |
| Declined when the files hold no answer | 11 of 22 | 22 of 22 |
| Unsupported answers | 19 | 0 |

Adding vocabulary does not carry over to new files. The misses have a pattern: in a reworded question the word the file lacks is mostly a verb ("void", "drove", "attend"). In a question about something else it is mostly a noun ("piano", "tennis"). Both had counted the same.

## Corrections after the third set

- A verb the file lacks counts for a third of a noun it lacks, except in "who" questions, where the verb is what is asked.
- Common irregular forms ("drove", "lost"), "per day", "how fast", and questions about the document itself ("How long is the contract with X?").
- Tried and dropped: accepting a sentence that literally holds two words of the question, one of them rare. No answer gained, one unsupported.
- On all 308 used questions: 290 right, 182 of 198 answerable ones correct, 2 unsupported; 0 replies to 1,920 unrelated pairs. Changing the threshold for verbs from 0.2 to 0.5 changes nothing. **Development numbers.**

## Fourth freeze, before the questions of `documind-demo-v4` existed

Answer code, same six files: `89662628ad4594b59cd27366709b8277a985eeef1fa06e1125b4d50a9ba48cbf`.

The author's own questions had twice given too good a picture. The next questions are worded by the local model (Qwen 3.5 9B), which sees only a file and never the rules. The files come from `eval/answers` and were never used with the demo's code, plus the four samples. The author checks the labels before the run and may remove a question whose label is wrong, but not reword one.

## Fourth unseen set (v4), scored once, code of commit `21e0f55`: a poor trade

`documind-demo-v4`, SHA-256 `45516c60ab133fe341fbfd7ada63d92643f67eb6c6454336addc2f9b43273943`, 161 questions worded by a local model that saw one file at a time and none of the rules. 21 of its 182 drafts were removed because their label was wrong; none was reworded.

| 161 questions | Original | Fourth freeze |
| --- | ---: | ---: |
| Right overall | 82 | 96 |
| Answerable questions answered correctly | **77 of 121** | **67 of 121** |
| Declined when the file holds no answer | 5 of 40 | 29 of 40 |
| Unsupported answers | 65 | 17 |

Fewer unsupported answers, but also fewer correct ones. Three rounds of adding words and moving thresholds by hand did not fix this, because each round fitted the questions already seen. The method has to change, not the word list.

## A fitted score instead of hand-set thresholds

Changed after the fourth set:

- **How much each sign counts is fitted, not chosen.** A logistic regression over 27 signs (words covered, kind of answer, heading, how far ahead of the next sentence, ...) replaces the thresholds. `fit.py` fits it on 761 practice questions and stores plain numbers in `excerpt_weights.json`.
- **A table of word meanings.** 22,090 English and French words with 96 numbers each (1.8 MB), computed once with Qwen3-Embedding-0.6B on the author's computer. Reading it runs no model.
- **More practice questions.** The local model wrote questions about 12 more files (`datasets/fit`), and general questions are put to files that cannot answer them.
- **A level between answer and refusal.** From a chance of 0.5 a sentence is quoted. From 0.1 it is only offered as the closest passage, under the heading "Not enough information".
- Plain bugs: "three times a day" was not a frequency, "maximum weight" did not ask for a figure, "Dogs: Dunley" was not a heading, a question about Q2 accepted a sentence about Q4.

Each file scored with weights fitted without it: 291 of 374 right sentences quoted, 6 wrong ones, 19 of 139 answered although the file holds no answer, 0 of 248 general questions answered. The hand-written words were tuned on many of these questions, so this is still a development result.

## Fifth freeze, before the questions of `documind-demo-v5` existed

Answer code, now with the table and the weights: `db7ecb61ff222d0685ef89dac55c5615369d2608b10175e145bd75baedc12f7a`.

The questions are again worded by the local model. The files come from `eval/datasets/v2` and were never used with the demo's rules. The 24 general questions are new too. Same rule as before: a question may be removed for a wrong label, never reworded.

## Fifth unseen set (v5), scored once, code of commit `c98f50f`

`documind-demo-v5`, SHA-256 `842334c6ab8a862f84d142b5e55f6e5e7411074d616d24beebc84e667ffa4b37`, 164 questions: 98 about eight new files, 66 general.

| 164 questions | Original | Fifth freeze |
| --- | ---: | ---: |
| Right overall | 119 | 129 |
| Answerable questions answered correctly | **58 of 72** | **42 of 72** |
| Not quoted, but the closest passage holds the answer | - | 6 |
| Declined when the file holds no answer | 61 of 92 | 87 of 92 |
| Unsupported answers | 43 | 8 |
| of which on general questions | 6 of 66 | 1 of 66 |

Still too many refusals. A third of the misses are rows of a table, which the code did not read as such. Others come from rules that rule a sentence out completely: "Who maintains the roof?" was refused because "the landlord" is not a capitalised name. These files are very short (two or three sentences a page), which favours the original: it always quotes something.

## Corrections after the fifth set

- Rows of a table are read with their column names, and "the third year" matches "Year 3".
- "Up to 10 items" says "maximum". "Twice" answers "how many times". "What happens if the rent is late?" does not ask for a price. "The landlord" answers "who".
- A sentence without the kind of thing asked for is no longer ruled out: it can be the closest passage, never the answer.

Each file scored with weights fitted without it (899 practice questions): 346 of 442 right sentences quoted, 8 wrong ones, 23 of 209 answered although the file holds no answer, 0 of 248 general questions. Development result.

## Sixth and last freeze, before the questions of `documind-demo-v6` existed

Answer code: `126e0d23eeee47a8b7734dc534e4bc3c58c18bd470332a6332d2394033ae739b`. The last set is about the four sample files, asked in a recruiter's words, two 30-page manuals, four short files and new general questions. Whatever it shows is the result that is reported: no change to the answers follows it.

## Final result (v6), scored once, code of commit `d22820b`

`documind-demo-v6`, SHA-256 `05d7aa436a85f503f4cd9628f133b5691181cf9bdf74d6d80a87b65b73ece68f`, 204 questions: 63 about the four sample files, 69 about six other files, and 24 general questions put to three files each.

| 204 questions | Original | Released |
| --- | ---: | ---: |
| Right overall | 122 | **169** |
| Answerable questions answered correctly | 48 of 93 | **62 of 93** |
| Not quoted, but the closest passage holds the answer | - | 12 more |
| Refused although the file answers | 23 of 93 | 28 of 93 |
| Declined when the file holds no answer | 74 of 111 | **107 of 111** |
| Unsupported answers | 59 | **7** |
| of which on general questions | 9 of 72 | **1 of 72** |
| Another company or place | 0 | 0 |
| Answers with a passage beside the point | 68 of 107 | 8 of 69 |
| Time per question, median / 95th percentile | 0.4 / 0.7 ms | 5.2 / 18 ms |

The target of zero unsupported answers on general questions was missed once: "What are the key differences between classical and jazz piano?" matched "Key investment priorities" in the financial report. It is not patched here, because a fix for a seen question proves nothing.

One citation in each version is counted as invalid: the text of that file contains "[Source 77, Page 19]", which the grader reads as a citation. The citation the application added is right.

The answers were not changed after this run.
