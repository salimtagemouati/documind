# Combining keywords and embeddings (documind-retrieval-v3, heldout, K=3)

Model `text-embedding-nomic-embed-text-v1.5`. BM25 and one vector per page, 30 candidates each. The last two columns compare questions with plain RRF, ties to keywords.

| Rule | Scope | Recall | MRR | nDCG | Questions with a tie near the top | Better | Worse |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| keywords only | selected | 0.5727 | 0.5455 | 0.5424 | - | 5 | 15 |
| embeddings only | selected | 0.7091 | 0.7182 | 0.6787 | - | 9 | 13 |
| rrf, ties to keywords | selected | 0.7091 | 0.6697 | 0.6688 | 3 | 0 | 0 |
| rrf, ties to embeddings | selected | 0.7091 | 0.6727 | 0.6712 | 3 | 1 | 0 |
| rrf, embeddings x2 | selected | 0.6909 | 0.6818 | 0.6555 | 0 | 4 | 7 |
| keywords only | corpus | 0.5455 | 0.5152 | 0.5168 | - | 4 | 10 |
| embeddings only | corpus | 0.6455 | 0.6848 | 0.6341 | - | 10 | 13 |
| rrf, ties to keywords | corpus | 0.6000 | 0.5909 | 0.5811 | 3 | 0 | 0 |
| rrf, ties to embeddings | corpus | 0.6091 | 0.5909 | 0.5866 | 3 | 1 | 0 |
| rrf, embeddings x2 | corpus | 0.6273 | 0.6091 | 0.5933 | 0 | 5 | 6 |
