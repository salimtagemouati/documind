# Combining keywords and embeddings (documind-retrieval-v3, dev, K=3)

Model `text-embedding-nomic-embed-text-v1.5`. BM25 and one vector per page, 30 candidates each. The last two columns compare questions with plain RRF, ties to keywords.

| Rule | Scope | Recall | MRR | nDCG | Questions with a tie near the top | Better | Worse |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| keywords only | selected | 0.6545 | 0.5970 | 0.5906 | - | 0 | 16 |
| embeddings only | selected | 0.7727 | 0.7667 | 0.7534 | - | 9 | 4 |
| rrf, ties to keywords | selected | 0.7273 | 0.7212 | 0.7095 | 8 | 0 | 0 |
| rrf, ties to embeddings | selected | 0.7273 | 0.7303 | 0.7162 | 8 | 1 | 0 |
| rrf k=10, ties to embeddings | selected | 0.7545 | 0.7485 | 0.7390 | 8 | 4 | 0 |
| rrf, embeddings x2 | selected | 0.7727 | 0.7545 | 0.7516 | 0 | 6 | 0 |
| rrf, embeddings x3 | selected | 0.7818 | 0.7667 | 0.7642 | 0 | 9 | 0 |
| keywords only | corpus | 0.6182 | 0.5788 | 0.5647 | - | 0 | 15 |
| embeddings only | corpus | 0.7000 | 0.6970 | 0.6831 | - | 7 | 5 |
| rrf, ties to keywords | corpus | 0.6818 | 0.6788 | 0.6675 | 6 | 0 | 0 |
| rrf, ties to embeddings | corpus | 0.6818 | 0.6879 | 0.6742 | 6 | 1 | 0 |
| rrf k=10, ties to embeddings | corpus | 0.7000 | 0.6939 | 0.6833 | 7 | 2 | 0 |
| rrf, embeddings x2 | corpus | 0.7455 | 0.7152 | 0.7138 | 0 | 6 | 0 |
| rrf, embeddings x3 | corpus | 0.7364 | 0.7121 | 0.7132 | 0 | 8 | 0 |
