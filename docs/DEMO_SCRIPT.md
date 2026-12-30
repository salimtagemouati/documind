# 90-second demonstration

Everything shown is fictional. Prepare once:

```bash
~/.lmstudio/bin/lms server start && ~/.lmstudio/bin/lms load qwen/qwen3.5-9b --context-length 8192
~/.lmstudio/bin/lms load text-embedding-qwen3-embedding-0.6b --context-length 2048 --identifier text-embedding-qwen3-embedding-0.6b
make private-up && make seed-demo
```

Sign-in details are in `deploy/private-demo.json`. Use three browser profiles: **Sana** (sales), **Hugo** (HR) and **Aude** (auditor). Ask one question beforehand so the model is warm.

| Time | Do | Say |
| --- | --- | --- |
| 0:00 | As Sana, open the app and click **Private** | "The model runs on this laptop. This panel shows what the server is really using, not a setting." |
| 0:12 | Open `norvane-supply-contract.pdf`, ask **How long is the warranty?** | "The answer comes with its source." |
| 0:25 | Point at the highlighted sentence on page 3 | "It quotes the contract, and the server checked that the quote is really there." |
| 0:35 | Ask **Who is the managing director of Norvane?** | "The contract doesn't say, so it declines instead of guessing." |
| 0:45 | Show Sana's file list | "There is a salary policy in this company. Sana can't see that it exists, and neither can the administrator." |
| 0:55 | As Hugo, open `politique-salariale-2026.pdf`, ask **What is the profit-sharing bonus per employee?** | "Hugo is in HR. He asks in English about a French document and gets the French sentence as proof." |
| 1:12 | As Aude (auditor), open **Audit log** | "Every action is recorded, without the questions or the answers." |
| 1:22 | Open **Evaluation** | "These are measured results on fictional questions whose labels are still unreviewed." |

## If something goes wrong

| Problem | Fallback |
| --- | --- |
| Slow first answer | The model is loading; continue with the file list and come back |
| "LM Studio isn't running" | Start its server; the page recovers without a restart |
| No laptop | The [public demo](https://documind-demo-one.vercel.app/demo) shows citations and abstention without a model |

## Questions to expect

- **Is it always right?** No. A valid quote proves the text exists, not that the answer follows from it. See [EVALUATION_REPORT.md](EVALUATION_REPORT.md).
- **Why two backends?** Python does the AI work. ASP.NET Core owns organizations, permissions and the audit log, and is the only way in.
- **Is it production-ready?** It is a tested prototype for one machine. The gaps are listed in [SECURITY_MODEL.md](SECURITY_MODEL.md).
