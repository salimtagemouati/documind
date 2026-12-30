# documind-answers-v3

103 questions on 20 fictional documents in English and French: 45 for development, 58 held out, on separate documents. They test one thing: **does the answer belong to the company, contract, edition or site that was asked about?**

| Category | Dev | Held-out | Right behaviour |
| --- | ---: | ---: | --- |
| Similar contracts, both selected | 4 | 6 | Use the right one only |
| Wrong entity: only another company's document is selected | 4 | 6 | Decline |
| Missing answer | 4 | 5 | Decline |
| Conflicting | 3 | 4 | Give both versions |
| Superseded edition or amended term | 5 | 5 | Give the value in force |
| Earlier dates and amounts | 3 | 4 | Give the value asked for |
| Misleading header, heading or reference | 2 | 3 | Decline |
| Ambiguous | 2 | 3 | Give each answer by name and ask |
| Question and document in different languages | 4 | 5 | Answer |
| Several documents | 3 | 4 | Answer |
| Plainly answerable | 6 | 7 | Answer |
| Several sites in one document | 5 | 6 | Right site, or decline |

- `content.py` holds the text and the questions. `build_dataset.py` checks that every evidence phrase occurs in exactly one sentence.
- `search-dev.json` and `search-heldout.json` record what the application's own search returned (private mode, Qwen3-Embedding-0.6B). Cases use exactly those pages. Search found every expected page here, so this set does **not** measure search failures.
- Documents are one to four pages long and labels are AI-drafted and **unreviewed**.
- The author of the questions also wrote the fix. The held-out questions were written and committed before the fix, except the "several sites" category, which was added before the freeze after a failure of that kind was seen in older data.
