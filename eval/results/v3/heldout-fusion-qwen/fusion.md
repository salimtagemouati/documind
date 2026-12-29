# Combining keywords and embeddings (documind-retrieval-v3, heldout, K=3)

Model `text-embedding-qwen3-embedding-0.6b`. BM25 and one vector per page, 30 candidates each. The last two columns compare questions with plain RRF, ties to keywords.

| Rule | Scope | Recall | MRR | nDCG | Questions with a tie near the top | Better | Worse |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| keywords only | selected | 0.5727 | 0.5455 | 0.5424 | - | 4 | 14 |
| embeddings only | selected | 0.7545 | 0.7333 | 0.7028 | - | 14 | 16 |
| rrf, ties to keywords | selected | 0.7364 | 0.6364 | 0.6468 | 9 | 0 | 0 |
| rrf, ties to embeddings | selected | 0.7273 | 0.6455 | 0.6494 | 9 | 3 | 2 |
| rrf, embeddings x2 | selected | 0.7545 | 0.6697 | 0.6715 | 0 | 8 | 3 |
| keywords only | corpus | 0.5455 | 0.5152 | 0.5168 | - | 4 | 8 |
| embeddings only | corpus | 0.7273 | 0.7242 | 0.6867 | - | 15 | 12 |
| rrf, ties to keywords | corpus | 0.6273 | 0.5758 | 0.5740 | 9 | 0 | 0 |
| rrf, ties to embeddings | corpus | 0.6273 | 0.5848 | 0.5822 | 9 | 3 | 1 |
| rrf, embeddings x2 | corpus | 0.6364 | 0.6091 | 0.5955 | 0 | 7 | 3 |
