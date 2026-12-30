# Private deployment

Runs DocuMind on one machine with a local model. Tested on a MacBook Air M5 (16 GB, macOS 27.3) with OrbStack and LM Studio 0.4.32. Linux with the Ollama profile is configured but **has not been tested**.

## Prerequisites (need the internet once)

1. Docker with Compose: OrbStack or Docker Desktop.
2. [LM Studio](https://lmstudio.ai) with one chat model and one embedding model:
   ```bash
   ~/.lmstudio/bin/lms get qwen/qwen3.5-9b
   ~/.lmstudio/bin/lms get https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF
   ```
3. Start its server. It listens on 127.0.0.1 only, which is enough: containers reach it through the host.
   ```bash
   ~/.lmstudio/bin/lms server start
   ~/.lmstudio/bin/lms load qwen/qwen3.5-9b --context-length 8192
   ~/.lmstudio/bin/lms load text-embedding-qwen3-embedding-0.6b --context-length 2048 --identifier text-embedding-qwen3-embedding-0.6b
   ```

   Repeat the two `load` commands after restarting LM Studio. **Keep the embedding context at 2048.** At its default of 8,192 LM Studio asks for a 10.4 GB buffer and the load fails on a 16 GB Mac. DocuMind's passages have at most about 1,000 tokens; LM Studio silently ignores text beyond the context, so do not go lower.

The first build also downloads base images and packages. After that the stack needs no internet connection.

## Start

```bash
make doctor        # what is missing, and how to fix it
make private-up    # builds, migrates and starts; prints the address
```

`make private-up` creates `deploy/private.env` with random secrets on first use. The file is git-ignored and readable only by you. **Back it up with the database**: the passwords inside protect the data volume.

| Command | Effect |
| --- | --- |
| `make private-status`, `make private-logs` | Health and logs |
| `make seed-demo` | Fictional organization; sign-in details go to `deploy/private-demo.json` |
| `make private-down` | Stop and keep all data |
| `backend/.venv/bin/python scripts/private_e2e.py` | 37 checks through the public entry point |

## Choosing models

Set identifiers in `deploy/private.env`, using the names the runtime reports (`curl http://localhost:1234/v1/models`), then run `make private-up` again. An empty name selects the only installed model of that type. With several, DocuMind says so instead of guessing. Every LM Studio installation includes a Nomic embedding model, so set `PRIVATE_EMBEDDING_MODEL` once you add another. **Set `PRIVATE_LLM_MODEL` before installing a second chat model**; otherwise answers stop until you name one.

Use Ollama instead by setting both providers to `ollama` and `INFERENCE_UPSTREAM=host.docker.internal:11434`. On Linux without a native runtime, use `INFERENCE_UPSTREAM=ollama:11434` and add `--profile ollama` to the compose command. Plan for a GPU, or expect slow answers.

## Changing the embedding model

Vectors from different models are never compared. After changing `PRIVATE_EMBEDDING_MODEL`, search uses keywords only, and says so, until you reindex:

```bash
make reindex                        # builds beside the current index, verifies, then switches
make reindex ARGS=--status
make reindex ARGS=--rollback        # return to the previous index
```

An interrupted run continues where it stopped. The previous index is kept until you run `--prune`.

## Upgrades and backups

`make private-up` applies new migrations once, in order, and refuses to start if an applied file has changed. Before an upgrade, stop the stack and copy the `documind-private_postgres_data` and `documind-private_uploads` volumes together with `deploy/private.env`. No automated backup is provided. It also adds a token signing key to a `private.env` created before 2026-12-29; everyone then has to sign in again once.

## Troubleshooting

| Symptom | Cause |
| --- | --- |
| "LM Studio isn't running" | Start its server; no restart of DocuMind is needed |
| Uploads fail with an embedding message | The embedding model is missing, several are installed, or it could not be loaded; `make doctor` says which |
| First answer is slow | The model is being loaded (about 17 s here); load it beforehand |
| The Mac swaps heavily | Unload the model before building images |

## Limits

One machine, one AI worker, one generation at a time. No TLS: the interface is published on 127.0.0.1 only. Put a TLS proxy in front before opening it to a network, and review [SECURITY_MODEL.md](SECURITY_MODEL.md) first. Scanned PDFs need OCR before upload.
