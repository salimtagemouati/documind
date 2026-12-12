# pagegold 0.1.0rc1: evaluator release candidate assessment

Date: 2026-12-12. Scope: Phase 2 of the December 2026 assessment ([REVIEW_DEC_2026.md](REVIEW_DEC_2026.md)): make the retrieval evaluator independently useful. Nothing was committed, pushed, published or released, and no paid API or external model was called.

## Verdict

**Ready as a source release candidate for developers who clone the repository. Not ready for PyPI or a public release announcement.** The scoring engine is verified exhaustively against an independent formulation, the regression CLI works as a CI gate, and three different retrievers run through the same contract with reproducible results. The blocking gap is scientific, not technical: every benchmark label is author-supplied (v2 AI-drafted) and no independent human review exists. The changes are on pull request #4; hosted CI results are on that pull request.

## 1. Audit of the starting evaluator

The December scorer (`eval/score_pages.py`, 106 lines) computed its metrics correctly. Every formula was re-derived and then checked against a separately written reference for 122,850 cases; no numeric error was found, and the published v1 figures reproduce exactly. The weaknesses were in scope, validation and diagnosis.

| # | Finding | Severity | Resolution |
| --- | --- | --- | --- |
| A1 | Hard-wired to the v1 file and the `dev` split; no way to score another split and therefore no held-out guard | High for reuse | Any dataset; `--split`; non-dev splits refused without `--allow-heldout`; reports mark `heldout` |
| A2 | Stopped at the first invalid input; messages lacked the case and position | Medium | All problems collected, each naming `rankings['id'][position]`; exit code 2, no traceback |
| A3 | No dataset validation: cross-split documents, evidence outside a question's documents, missing pages and duplicate evidence went undetected | Medium | `check_dataset`, plus mechanical verification of evidence quotes and cross-split duplicate warnings. v1 and the pilot pass |
| A4 | Multi-evidence questions (comparisons, contradictions) were only partially visible through Recall | Medium | Complete@K and Success@K added; per-category means |
| A5 | Retriever export passed full labelled cases into the application pipeline (unused, but a leakage path) | Low | Retrievers receive only `Dataset.public_view` (documents and questions) |
| A6 | Ranking ties invisible; order silently decided results | Low | Tie groups that can change a metric are reported when scores are supplied |
| A7 | Markdown cells unescaped; `NaN` accepted by the JSON parser | Low | Escaped; `NaN`/`Infinity` and duplicate keys rejected |
| A8 | No comparison mode; regressions were found by `diff` of whole files | High for CI use | `pagegold compare` with gates |

Precision@K keeps K as its denominator for short lists, and duplicates occupy a rank without credit. Both were deliberate December decisions and are retained and documented in [eval/METRICS.md](../eval/METRICS.md).

## 2. Acceptance criteria

| Criterion | Status | Evidence |
| --- | --- | --- |
| Metrics equal an independent reference on an exhaustive small universe | Met | `test_metrics.ExhaustiveTests`: 122,850 combinations |
| Ranking invariants hold (duplicates never help, promoting gold never hurts, relabelling non-gold changes nothing, bounds) | Met | Seeded property tests over 8,500 random draws |
| Published v1 numbers reproduce | Met | Locked test: P@2 0.5000, R@2 0.9643, MRR@2 0.9286, nDCG@2 0.9379 |
| Every malformed input exits 2 with a located message | Met | `test_validation`, `CliTests` |
| Held-out data cannot be scored by accident | Met | CLI refuses without `--allow-heldout`; tested |
| Versioned benchmark across 11 categories, English and French, separate dev/test | Met | `documind-retrieval-v2`, builder reproducibility test |
| Benchmark labels independently validated | **Not met** | Workflow built ([eval/REVIEW.md](../eval/REVIEW.md)); no review run |
| Comparison CLI: improved/degraded cases, missing evidence, rank changes, aggregate deltas, CI thresholds, JSON and Markdown | Met | `CompareTests`, quickstart gate exits 1 |
| At least two genuinely different retrievers measured | Met | DocuMind SQLite pipeline, BM25, character n-gram TF-IDF ([eval/EXPERIMENTS.md](../eval/EXPERIMENTS.md)) |
| Established framework integrations | Partial | Adapters for LangChain, LlamaIndex, Haystack tested only with stand-in objects; labelled theoretical |
| Five-minute start for an unfamiliar developer | Plausible, not verified | Quickstart needs no install and runs in 0.04 s; no unfamiliar developer has tried it |
| Clean install and execution | Met locally | Wheel built (setuptools 84, Python 3.11), installed with `--no-index --no-deps` into a fresh Python 3.13 venv, CLI run from outside the repository; full test suite passes from a fresh copy of the working tree on Python 3.11 |
| Existing application unaffected | Met locally | Backend 168 tests, frontend 11 tests, ruff, fresh-process smoke test and local provenance check pass; v1 application export byte-identical |

## 3. Measured results

From [eval/EXPERIMENTS.md](../eval/EXPERIMENTS.md), nDCG@3 on `documind-retrieval-v2`, scope `selected`:

| Retriever | dev | test (scored once) |
| --- | ---: | ---: |
| BM25 (defaults) | 0.9202 | 0.8989 |
| Character 2–4-gram TF-IDF (chosen on dev) | 0.9386 | 0.9449 |
| DocuMind SQLite application pipeline | 0.8543 | 0.8504 |

The useful findings are failure modes rather than leaderboard positions. The application pipeline dropped cross-lingual evidence on both splits. BM25 returns nothing for paraphrased questions with no shared terms. Scoped retrieval saturates on short documents. The character n-gram advantage in corpus scope did not hold on the held-out split (+0.015, interval spanning zero) and is not claimed.

Unsuccessful or rejected work, recorded rather than hidden: stopword removal (−0.067 nDCG@3), disabling accent folding, BM25 b=0.3 (a one-case difference treated as noise), 4–6-character n-grams, and a first benchmark design whose Recall@5 saturated at 1.0. The last one led to the `corpus` scope. Results were first written under `eval/runs/`, which `.gitignore` excludes because model-harness outputs there can contain source text; they moved to `eval/results/` because they contain only page references.

## 4. Packaging decision

**A standalone package is justified; publishing it is not yet.** Packaging costs nothing at runtime (no dependencies) and gives other repositories a `pip install` and console-script path for CI. Publication should wait for an external user, independent labels and a stable repository URL.

* Name: `pagegold`. On 2026-12-12, `https://pypi.org/pypi/pagegold/json`, the simple index and TestPyPI returned 404. `documind` is taken on PyPI by an unrelated project, so a `documind-*` name would suggest an affiliation that does not exist. PyPI can still reject a name at upload, so check again then. A GitHub account named `pagegold` exists and is not ours.
* Build: setuptools ≥ 77 with SPDX `license = "MIT"`; the wheel contains only the package and the license. Python ≥ 3.10 declared. Python 3.9 was dropped: it reached end of life in October 2025 and GitHub's Ubuntu 26.04 runners no longer provide it, so support could not be verified. Verified locally on 3.11 and 3.13; CI covers 3.10, 3.11 and 3.13.

## 5. Release review

| Area | Finding |
| --- | --- |
| Licensing | Code MIT (root `LICENSE`, copied into `eval/` for the wheel). Datasets CC0-1.0, entirely fictional text written for the project. No third-party content or runtime dependency, so no notices are required for the package. |
| Security | Reads local JSON/CSV and writes only to paths given on the command line. No network access, `eval`, pickle or shell. Strict JSON parsing. Review CSV export neutralises formula-leading cells. No input size limits; a hostile multi-gigabyte run file would exhaust memory, which is acceptable for a local CLI and documented here. |
| Reproducibility | Dataset builder and all development runs regenerate byte for byte; the CI evaluator job enforces it. Bootstrap uses a fixed seed. Freeze record with file hashes precedes the held-out run. |
| Integrity | Splits are disjoint by document; evidence quotes are verified; labels are explicitly marked `unreviewed` with AI-drafted provenance in every case. |
| Documentation | Quickstart, CLI reference, format specification, metric definitions and limitations, review workflow, integration guide with measured versus theoretical status, GitHub Actions example, dataset card, experiment log, contribution priorities. |

## 6. Remaining blockers

1. **Independent label review.** At least two people outside the authoring process, working blind ([eval/REVIEW.md](../eval/REVIEW.md)), then adjudication and a reviewed dataset version. Until then, v2 results describe the tooling and failure modes, not validated retrieval quality.
2. **Hosted CI.** The evaluator job (Python 3.10, 3.11 and 3.13, wheel build with `python -m build`) and the v2 regression gate run on pull request #4. The first run failed only because Python 3.9 is unavailable on the runner image; see that pull request for current results.
3. **Package metadata for PyPI.** The package README uses repository-relative links that will break on PyPI, and there are no `project.urls`. No sdist has been built or inspected. Needs a decision on whether pagegold stays in this repository.
4. **Framework adapters.** They need an integration test against installed LangChain, LlamaIndex and Haystack versions, which requires approval to download those packages.
5. **No dense or reranking retriever measured**, including DocuMind's PostgreSQL hybrid path, and no real-document benchmark. A v3 from redistributable real documents (for example US federal public-domain publications) needs source URLs, retrieval dates and checksums.
6. **Usability unverified.** The five-minute goal needs a timed attempt by someone unfamiliar with the project.
7. **Security contact.** The private vulnerability reporting channel flagged in December is still unresolved and would apply to the package.

## 7. What was not done

No PyPI or TestPyPI upload, git commit, push, tag or GitHub release. No paid model API, embedding model download or third-party framework installation. Claims about stars, downloads, users or external adoption would be false, and none are made.
