# Why BM25 beats the SQLite ranking (documind-retrieval-v2, dev, selected scope, K=3)

| Rules | Recall | MRR | nDCG | Better than application | Worse |
| --- | ---: | ---: | ---: | --- | --- |
| application (committed run) | 0.9500 | 0.8167 | 0.8543 | - | - |
| application rules | 0.9500 | 0.8167 | 0.8543 | - | - |
| only fold | 0.9500 | 0.8167 | 0.8543 | - | - |
| only short | 0.9500 | 0.8042 | 0.8451 | d-multi-05 | d-num-01, d-long-01, d-para-05 |
| only idf | 0.9500 | 0.8625 | 0.8814 | d-table-04, d-num-03, d-ambig-03, d-para-02, d-para-05 | - |
| only tf | 0.9500 | 0.8708 | 0.8874 | d-num-02, d-num-03, d-ambig-03, d-para-02, d-para-05 | d-num-01 |
| only merge | 0.9500 | 0.8167 | 0.8523 | - | d-cross-01 |
| + fold, short | 0.9750 | 0.8125 | 0.8576 | d-multi-03, d-multi-05 | d-num-01, d-long-01, d-para-05 |
| + fold, short, idf | 1.0000 | 0.8792 | 0.9064 | d-table-04, d-num-03, d-ambig-03, d-para-02, d-multi-03, d-multi-05 | - |
| + fold, short, idf, tf | 1.0000 | 0.9000 | 0.9222 | d-table-04, d-num-02, d-num-03, d-ambig-03, d-para-02, d-para-05, d-multi-03, d-multi-05 | d-multi-01 |
| + fold, short, idf, tf, merge | 1.0000 | 0.9000 | 0.9202 | d-table-04, d-num-02, d-num-03, d-ambig-03, d-para-02, d-para-05, d-multi-03, d-multi-05 | d-cross-02, d-multi-01 |
