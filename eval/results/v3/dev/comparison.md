# documind-retrieval-v3, dev, selected scope, K=3

55 questions with evidence. Better and worse count questions against Private keywords.

| Run | Recall | Complete | MRR | nDCG | Better | Worse | Sign test p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Private keywords | 0.6545 | 0.6364 | 0.5242 | 0.5534 | - | - | - |
| SQLite demo | 0.5182 | 0.4727 | 0.4455 | 0.4495 | 5 | 16 | 0.027 |
| BM25 | 0.6545 | 0.6000 | 0.5970 | 0.5906 | 10 | 7 | 0.629 |
| Character TF-IDF | 0.6818 | 0.6182 | 0.6303 | 0.6198 | 12 | 10 | 0.832 |
| Nomic | 0.7545 | 0.7091 | 0.7212 | 0.7091 | 22 | 8 | 0.016 |
| Nomic with prefixes | 0.7727 | 0.7273 | 0.7667 | 0.7534 | 20 | 1 | 0.000 |
| Qwen | 0.8455 | 0.7636 | 0.8061 | 0.7860 | 26 | 8 | 0.003 |
| BM25 + Nomic with prefixes | 0.7273 | 0.6909 | 0.7303 | 0.7162 | 20 | 3 | 0.000 |
| BM25 + Qwen | 0.7455 | 0.7091 | 0.7212 | 0.7121 | 20 | 4 | 0.002 |
| Private keywords + Nomic | 0.6909 | 0.6545 | 0.6424 | 0.6410 | 12 | 1 | 0.003 |
| Private keywords + Qwen | 0.7182 | 0.6727 | 0.6667 | 0.6627 | 14 | 0 | 0.000 |

nDCG by category:

| Run | amended | conflicting | cross_lingual | multi_page | near_duplicate_pages | paraphrase | same_language_fr | similar_contracts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Private keywords | 0.85 | 0.75 | 0.16 | 0.50 | 0.83 | 0.18 | 1.00 | 0.77 |
| SQLite demo | 1.00 | 0.75 | 0.00 | 0.41 | 0.67 | 0.09 | 1.00 | 0.49 |
| BM25 | 0.81 | 0.75 | 0.18 | 0.48 | 0.83 | 0.27 | 1.00 | 0.91 |
| Character TF-IDF | 0.73 | 1.00 | 0.36 | 0.39 | 0.89 | 0.26 | 1.00 | 0.91 |
| Nomic | 1.00 | 0.75 | 0.29 | 0.55 | 0.95 | 0.58 | 0.88 | 0.94 |
| Nomic with prefixes | 1.00 | 0.90 | 0.29 | 0.71 | 1.00 | 0.51 | 1.00 | 1.00 |
| Qwen | 0.56 | 0.44 | 0.73 | 0.73 | 1.00 | 0.75 | 1.00 | 0.91 |
| BM25 + Nomic with prefixes | 0.98 | 0.83 | 0.29 | 0.69 | 1.00 | 0.39 | 1.00 | 1.00 |
| BM25 + Qwen | 0.85 | 0.67 | 0.36 | 0.68 | 1.00 | 0.43 | 1.00 | 1.00 |
| Private keywords + Nomic | 1.00 | 0.83 | 0.29 | 0.69 | 0.95 | 0.22 | 1.00 | 0.77 |
| Private keywords + Qwen | 1.00 | 0.83 | 0.36 | 0.65 | 0.95 | 0.30 | 1.00 | 0.77 |
