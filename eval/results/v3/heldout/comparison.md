# documind-retrieval-v3, heldout, selected scope, K=3

55 questions with evidence. Better and worse count questions against Private keywords.

| Run | Recall | Complete | MRR | nDCG | Better | Worse | Sign test p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Private keywords | 0.6182 | 0.5818 | 0.5545 | 0.5565 | - | - | - |
| SQLite demo | 0.5182 | 0.4909 | 0.4455 | 0.4562 | 5 | 13 | 0.096 |
| BM25 | 0.5727 | 0.5455 | 0.5455 | 0.5424 | 9 | 6 | 0.607 |
| Character TF-IDF | 0.6545 | 0.6182 | 0.6545 | 0.6330 | 11 | 5 | 0.210 |
| Nomic | 0.5909 | 0.5273 | 0.6212 | 0.5772 | 16 | 15 | 1.000 |
| Nomic with prefixes | 0.7091 | 0.6364 | 0.7182 | 0.6787 | 22 | 12 | 0.121 |
| Qwen | 0.7545 | 0.6727 | 0.7333 | 0.7028 | 20 | 13 | 0.296 |
| BM25 + Nomic with prefixes | 0.7091 | 0.6909 | 0.6727 | 0.6712 | 19 | 8 | 0.052 |
| BM25 + Qwen | 0.7273 | 0.6909 | 0.6455 | 0.6494 | 19 | 7 | 0.029 |
| Private keywords + Nomic | 0.6455 | 0.5818 | 0.5879 | 0.5788 | 11 | 8 | 0.648 |
| Private keywords + Qwen | 0.6909 | 0.6182 | 0.6394 | 0.6233 | 10 | 2 | 0.039 |

nDCG by category:

| Run | amended | conflicting | cross_lingual | multi_page | near_duplicate_pages | paraphrase | same_language_fr | similar_contracts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Private keywords | 0.83 | 0.90 | 0.14 | 0.57 | 0.91 | 0.08 | 1.00 | 0.74 |
| SQLite demo | 1.00 | 0.75 | 0.00 | 0.54 | 0.74 | 0.00 | 0.75 | 0.61 |
| BM25 | 0.98 | 0.90 | 0.09 | 0.60 | 0.86 | 0.00 | 0.75 | 0.88 |
| Character TF-IDF | 1.00 | 0.98 | 0.57 | 0.55 | 0.86 | 0.08 | 0.91 | 0.88 |
| Nomic | 0.71 | 0.46 | 0.36 | 0.63 | 0.88 | 0.38 | 0.25 | 0.88 |
| Nomic with prefixes | 0.71 | 0.79 | 0.47 | 0.81 | 0.94 | 0.51 | 0.25 | 0.88 |
| Qwen | 0.71 | 0.54 | 0.66 | 0.64 | 0.95 | 0.42 | 0.82 | 1.00 |
| BM25 + Nomic with prefixes | 0.96 | 1.00 | 0.23 | 0.74 | 1.00 | 0.36 | 0.57 | 0.88 |
| BM25 + Qwen | 0.96 | 0.83 | 0.29 | 0.66 | 0.95 | 0.33 | 0.66 | 0.88 |
| Private keywords + Nomic | 0.83 | 0.58 | 0.29 | 0.76 | 1.00 | 0.19 | 0.50 | 0.74 |
| Private keywords + Qwen | 0.73 | 0.90 | 0.43 | 0.65 | 0.95 | 0.17 | 1.00 | 0.74 |
