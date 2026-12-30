# Combining keywords and embeddings (documind-retrieval-v3, dev, K=3)

Model `text-embedding-qwen3-embedding-0.6b`. BM25 and one vector per page, 30 candidates each. The last two columns compare questions with plain RRF, ties to keywords.

| Rule | Scope | Recall | MRR | nDCG | Questions with a tie near the top | Better | Worse |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| keywords only | selected | 0.6545 | 0.5970 | 0.5906 | - | 2 | 15 |
| embeddings only | selected | 0.8455 | 0.8061 | 0.7860 | - | 14 | 12 |
| rrf, ties to keywords | selected | 0.7455 | 0.7121 | 0.7028 | 6 | 0 | 0 |
| rrf, ties to embeddings | selected | 0.7455 | 0.7212 | 0.7121 | 6 | 2 | 1 |
| rrf k=10, ties to embeddings | selected | 0.8182 | 0.7485 | 0.7508 | 7 | 6 | 1 |
| rrf, embeddings x2 | selected | 0.8091 | 0.7545 | 0.7461 | 0 | 9 | 6 |
| rrf, embeddings x3 | selected | 0.8545 | 0.7697 | 0.7737 | 0 | 12 | 6 |
| keywords only | corpus | 0.6182 | 0.5788 | 0.5647 | - | 1 | 15 |
| embeddings only | corpus | 0.8000 | 0.7788 | 0.7508 | - | 14 | 13 |
| rrf, ties to keywords | corpus | 0.7091 | 0.6848 | 0.6731 | 8 | 0 | 0 |
| rrf, ties to embeddings | corpus | 0.7273 | 0.6909 | 0.6833 | 8 | 2 | 2 |
| rrf k=10, ties to embeddings | corpus | 0.7818 | 0.7242 | 0.7221 | 10 | 6 | 2 |
| rrf, embeddings x2 | corpus | 0.7818 | 0.6848 | 0.6925 | 0 | 8 | 7 |
| rrf, embeddings x3 | corpus | 0.7727 | 0.6970 | 0.6902 | 0 | 9 | 9 |
