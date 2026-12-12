# Two-minute portfolio demo

A reviewer uploads a fictional service agreement, checks the warranty against the physical PDF page, then asks about something the agreement never mentions. The demo runs the React interface, FastAPI, PDF parser and SQLite retrieval on one machine. The answer is a quoted passage selected by the local excerpt engine. No provider account is required.

## Start

From the repository root, install the [backend and frontend dependencies](../LOCAL_DEV.md) once. Then run:

```sh
backend/.venv/bin/python scripts/portfolio_demo.py
```

Open [the local registration page](http://127.0.0.1:8774/register) and create a temporary account using fictitious details. Each run has its own SQLite database and upload directory. Ctrl-C stops the server and discards them. Use `--port 8775` if the default port is occupied.

## Walkthrough

1. Upload [linden-agreement.pdf](linden-agreement.pdf). Open the document when it shows **Ready**. The overview reports two pages and two chunks.
2. Open **Q&A** and ask **How long does the warranty last?** The answer quotes “The warranty lasts 24 months from the installation date.” Open the PDF to page 2 and compare the sentence to the source shown in the UI.
3. Ask **Which spaceship launched?** The app says it cannot find the information. Open **History** to see both outcomes.
4. For an engineering audience, run the [retrieval evaluator](../../eval/README.md) on the separate frozen benchmark. At K=2 the cross-document question `delta-07` misses both supporting pages. Inspecting that failure demonstrates what the evaluation adds beyond a single successful answer.

![Browser result showing the warranty answer and its page 2 source](warranty-answer.png)

The sample agreement is fictional and provided under the repository's MIT license. This walkthrough exercises the local excerpt engine. Hosted generation, pgvector ranking and semantic faithfulness require separate evaluation.
