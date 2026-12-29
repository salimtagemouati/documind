# Combining keywords and embeddings (documind-retrieval-v2, dev, K=3)

Model `text-embedding-qwen3-embedding-0.6b`. BM25 and one vector per page, 30 candidates each. The last two columns compare questions with plain RRF, ties to keywords.

| Rule | Scope | Recall | MRR | nDCG | Questions with a tie near the top | Better | Worse |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| keywords only | selected | 1.0000 | 0.9000 | 0.9202 | - | 1 | 1 |
| embeddings only | selected | 0.9875 | 0.8208 | 0.8658 | - | 3 | 10 |
| rrf, ties to keywords | selected | 0.9875 | 0.9000 | 0.9161 | 19 | 0 | 0 |
| rrf, ties to embeddings | selected | 0.9875 | 0.8250 | 0.8678 | 19 | 3 | 9 |
| rrf k=10, ties to embeddings | selected | 0.9875 | 0.8250 | 0.8678 | 19 | 3 | 9 |
| rrf, embeddings x2 | selected | 0.9875 | 0.8250 | 0.8678 | 0 | 3 | 9 |
| rrf, embeddings x3 | selected | 0.9875 | 0.8250 | 0.8678 | 0 | 3 | 9 |
| keywords only | corpus | 0.8875 | 0.8500 | 0.8386 | - | 4 | 5 |
| embeddings only | corpus | 0.9250 | 0.7833 | 0.8165 | - | 4 | 10 |
| rrf, ties to keywords | corpus | 0.9375 | 0.8417 | 0.8556 | 14 | 0 | 0 |
| rrf, ties to embeddings | corpus | 0.9375 | 0.8167 | 0.8407 | 14 | 3 | 5 |
| rrf k=10, ties to embeddings | corpus | 0.9375 | 0.8167 | 0.8407 | 14 | 3 | 5 |
| rrf, embeddings x2 | corpus | 0.9375 | 0.8167 | 0.8420 | 0 | 4 | 5 |
| rrf, embeddings x3 | corpus | 0.9375 | 0.8083 | 0.8354 | 0 | 4 | 7 |
