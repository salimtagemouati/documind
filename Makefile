# Shortcuts for the commands documented in docs/. `make help` lists them.
PY := backend/.venv/bin/python
COMPOSE := docker compose --env-file deploy/private.env -f deploy/compose.private.yml
.DEFAULT_GOAL := help
.PHONY: help doctor private-env private-up private-down private-logs private-status seed-demo reindex \
	test test-backend test-frontend test-evaluator test-business test-integration eval-retrieval eval-answers benchmark verify

help: ## List the available commands
	@awk -F ':.*## ' '/^[a-z-]+:.*## /{printf "  %-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

doctor: ## Check Docker, the local model server, ports, memory and disk
	@python3 scripts/doctor.py

private-env: ## Create deploy/private.env with random secrets if it does not exist
	@python3 scripts/private_env.py

private-up: private-env ## Build and start the private stack on http://127.0.0.1:8088
	$(COMPOSE) up -d --build --wait
	@echo "DocuMind is running at http://127.0.0.1:$$(sed -n 's/^DOCUMIND_PORT=//p' deploy/private.env)"

private-down: ## Stop the private stack and keep its data
	$(COMPOSE) down

private-logs: ## Follow the private stack's logs
	$(COMPOSE) logs -f --tail=100

private-status: ## Show container state and health
	$(COMPOSE) ps

seed-demo: ## Create the fictional organization, people and documents
	$(PY) scripts/seed_private_demo.py

reindex: ## Build and activate a new embedding index beside the current one
	$(COMPOSE) exec ai-service python -m app.cli.reindex $(ARGS)

test-backend:
	$(PY) -m pytest backend/tests -q
	backend/.venv/bin/ruff check backend/app backend/tests scripts

test-frontend:
	cd frontend && npm run lint && npm test && npx tsc --noEmit && npm run build

test-evaluator:
	python3 -m unittest discover -s eval/tests -t eval/tests
	python3 -m unittest discover -s eval/answers/tests -t eval/answers

test-business:
	business-api/test.sh

test-integration: ## Disposable PostgreSQL checks (needs Docker)
	cd backend && .venv/bin/python ../scripts/check_pgvector.py
	cd backend && .venv/bin/python ../scripts/check_access_control.py
	cd backend && .venv/bin/python ../scripts/check_private_retrieval.py

test: ## Run every test that needs no model (use make -j4 to run suites together)
test: test-backend test-frontend test-evaluator test-business

eval-retrieval: ## Score the lexical baselines on the development split
	python3 eval/retrievers/benchmark.py --split dev --out eval/results/v2/dev \
	  --extra documind-sqlite=eval/results/v2/dev/documind-sqlite.selected.json

eval-answers: ## Ask the configured local model the development questions and grade the answers
	$(PY) eval/answers/run.py --split dev $(ARGS)

benchmark: ## Compare local models: make benchmark MODELS="id1 id2"
	$(PY) eval/answers/run.py --split dev --compare $(MODELS)

verify: test test-integration ## Everything above that is deterministic
