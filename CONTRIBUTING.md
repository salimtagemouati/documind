# Contributing

Start with the [pagegold evaluator](eval/README.md) and its [contribution opportunities](eval/README.md#contributing) or follow [local setup](docs/LOCAL_DEV.md) to run the application. Work on a branch, use fictional documents for reproductions and open a pull request describing the observed failure and verification. The [roadmap](docs/REVIEW_DEC_2026.md#next-three-milestones) lists work with acceptance criteria. Contributors follow the [code of conduct](CODE_OF_CONDUCT.md).

From the checkout root with backend dependencies installed:

```sh
python3 -m unittest discover -s eval/tests -t eval/tests
backend/.venv/bin/pytest backend/tests -q
backend/.venv/bin/ruff check backend/app backend/tests
(cd frontend && npm ci && npm run lint && npm test && npm run build)
```

Keep the held-out split untouched during development. Use a new version and checksum for dataset changes. Identify whether a result came from synthetic SQLite, PostgreSQL, a live provider or human review. Follow the [security policy](SECURITY.md) for confidential reports.

## Release conventions

Record user-visible behavior, compatibility and verification in CHANGELOG.md under Unreleased. For future tagged releases, use MAJOR.MINOR.PATCH, bumping major for breaking public contracts, minor for compatible additions and patch for fixes. The manual CI workflow runs the normal checks and prepares a source archive, dependency inventories and checksums as a candidate artifact. A maintainer reviews the candidate, licenses, advisories, migration requirements and unresolved limitations before authorizing publication.
