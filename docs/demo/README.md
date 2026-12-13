# Two-minute portfolio demo

A reviewer uploads a fictional service agreement, checks the warranty against the physical PDF page, then asks about something the agreement never mentions. The demo runs the React interface, FastAPI, PDF parser and SQLite retrieval on one machine. The answer is a quoted passage selected by the local excerpt engine. No provider account is required.

## Start

Use Python 3.11+ and Node.js 22.12+. From the repository root, install the dependencies once. Skip this block if the virtual environment and frontend packages are already installed.

```sh
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
(cd frontend && npm ci)
```

Start the local app from the repository root.

```sh
backend/.venv/bin/python scripts/portfolio_demo.py
```

## Guided tour

Open [the sample library](http://127.0.0.1:8774/demo). These read-only examples call the real API. They use pre-extracted fictional samples so you can try them without uploading a file.

1. Choose **Check a page citation** and follow **Check original PDF** to compare the highlighted warranty with page 2.
2. Return to **Sample library** and choose **Compare two agreements**. Check the $90 setup fee and 99.9% monthly uptime against their separate sources.
3. Choose **Try a missing fact**. The sample contains no spaceship launch, so the answer should have no sources.
4. Edit a question and press **Ask** to run your own search on the selected files.

![Guided citation check with the warranty sentence highlighted](../screenshots/guided-citation.png)

## Try your own upload

Select **Create a workspace** in the document sidebar or open [the local registration page](http://127.0.0.1:8774/register) and create a temporary account using fictitious details. Each run has its own SQLite database and upload directory. Ctrl-C stops the server and discards them. Use `--port 8775` if the default port is occupied.

### Walkthrough

1. Upload [linden-agreement.pdf](../../frontend/src/samples/linden-agreement.pdf). Open the document when it shows **Ready**. The overview reports two pages and two chunks.
2. Open **Q&A** and ask **How long does the warranty last?** The answer quotes “The warranty lasts 24 months from the installation date.” Open the PDF to page 2 and compare the sentence to the source shown in the UI.
3. Ask **Which spaceship launched?** The app says it cannot find the information. Open **History** to see both outcomes.
4. Open **Billing** to check the retained file count and daily usage. Payments are disabled in this temporary workspace.
5. For an engineering audience, run the [retrieval evaluator](../../eval/README.md) on the separate frozen benchmark. In the v1 development split with selected documents at K=2, the cross-document question `delta-07` misses both supporting pages. Inspecting that failure demonstrates what the evaluation adds beyond a single successful answer.

![Browser result showing the warranty answer and its page 2 source](warranty-answer.png)

The sample agreement is fictional and provided under the repository's MIT license. This walkthrough exercises the local excerpt engine. Hosted generation, pgvector ranking and semantic faithfulness require separate evaluation.
