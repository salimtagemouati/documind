# Private platform: decisions

| # | Decision | Why | Cost |
| --- | --- | --- | --- |
| 1 | `DOCUMIND_MODE` with an unset default that keeps today's behaviour; private must be explicit | Existing demo and cloud deployments need no change | Three modes to test |
| 2 | FastAPI stays the only identity system; ASP.NET Core validates its tokens | One user table, one token issuer | Superseded in part by row 14: the gateway no longer holds a key that can create tokens |
| 3 | ASP.NET Core owns organizations, groups, grants, audit reading and the public gateway | These need no Python code, and the gateway lets the AI service stay unpublished | A second language and image to maintain |
| 4 | A signed, 60-second internal token plus the user's own token on every internal call | The AI service rejects direct calls and still checks permissions itself | Another secret |
| 5 | One SQL function defines access; RLS uses it as a second barrier | Two services cannot drift apart | A Python equivalent is needed for SQLite and is tested against it |
| 6 | Administrators get no implicit access to content | Managing people is not a reason to read HR files | A document whose owner leaves needs a deliberate recovery step |
| 7 | Embeddings live in versioned side tables; the 768-dimension column stays for cloud mode | A new model never overwrites or mixes with a working index | Exact search in private mode, adequate for small collections and not measured at scale |
| 8 | LM Studio is the default runtime, Ollama the alternative (owner's choice, 2026-12-29) | It is installed on the target Mac and runs MLX models | The runtime is a desktop app the user must start |
| 9 | Private mode calls local runtimes with `httpx`, not LiteLLM | A small client with an exact host allow-list is easier to check than a multi-provider library | Two code paths for generation |
| 10 | The AI service joins only an internal Docker network; a relay forwards one port to the model server | Isolation holds even if application code is wrong | One more container |
| 11 | A Makefile was added | The repository had no task runner | - |
| 12 | Answer evaluation is separate from `pagegold` | Keeps the retrieval evaluator dependency-free | Two evaluators |
| 13 | Qwen3-Embedding-0.6B is the embedding model (owner's choice, 2026-12-29) | Intended for French and English matching on longer documents | No measured gain over Nomic yet; 639 MB instead of 84 MB, and it must be loaded with a 2,048-token context |
| 14 | User tokens use ES256 in private mode; demo and cloud keep HS256 | The gateway is the most exposed service and never needs to issue tokens. See [token signing](TOKEN_SIGNING.md) | One more key pair, one forced sign-in at upgrade, and no overlap when the key is replaced |
| 15 | An answer must belong to the subject of the question, checked by name in code; the model is asked only when names cannot decide (2026-12-30) | A second model call on every answer refused 7 of 30 right answers and changed its mind between runs | Lower-case or misspelled names are not recognised |
| 16 | The quoted fallback declines unless one sentence passes every test | No answer is better than unrelated evidence shown with confidence | Without a model, most questions are declined |
