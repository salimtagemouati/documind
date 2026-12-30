"""Run documind-answers-v3 or v4 with the current answer pipeline or with an earlier one from git.

    backend/.venv/bin/python eval/answers/compare.py --split dev --name current
    backend/.venv/bin/python eval/answers/compare.py --split dev --name original --revision 51fde80
    backend/.venv/bin/python eval/answers/compare.py --split dev --name current-extractive --extractive
    python3 eval/answers/compare.py --split dev --report original current      # no model needed

``--extractive`` measures the fallback alone, on every question, as if no model had answered.

Same questions, same recorded search results, same model and settings. Only the pipeline differs.
A revision before 2026-12-30 gets what the application gave it then: no file name when a question
is about one document.
"""
import argparse
import asyncio
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from math import comb
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from grade_v3 import MEASURES, grade, summarize


def pipeline(revision):
    """The answer module, and the SHA-256 of its source."""
    path = ROOT / "backend/app/services/grounded.py"
    if revision:
        source = subprocess.run(["git", "show", f"{revision}:backend/app/services/grounded.py"], cwd=ROOT, check=True,
                                capture_output=True).stdout
        path = Path(tempfile.mkdtemp(prefix="documind-pipeline-")) / "grounded_original.py"
        path.write_bytes(source)
    spec = importlib.util.spec_from_file_location("app.services.grounded" if not revision else "grounded_original", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    parts = [path] if revision else [path, path.with_name("scope.py")]
    return module, hashlib.sha256(b"".join(part.read_bytes() for part in parts)).hexdigest()


async def run(options, cases, pages, titles, texts):
    from app.core.config import get_settings
    from app.services.providers import get_provider
    from app.services.providers.base import ProviderError
    from run import MemoryWatch, machine, runtime_version

    module, source = pipeline(options.revision)
    settings, provider = get_settings(), get_provider()
    model = {"identifier": "none, quoted sentences only"}
    if not options.extractive:
        await provider.generate([{"role": "user", "content": "Reply with OK."}], max_tokens=5)
        info = await provider.resolve_model()
        model = {"identifier": info.identifier, "quantization": info.quantization}
    rows, responses = [], []
    with MemoryWatch() as memory:
        for number, case in enumerate(cases, 1):
            named = not options.revision or len(case["documents"]) > 1
            supplied = [tuple(key) for key in case["supplied"]]
            if options.order != "recorded":
                chosen = case["documents"] if options.order == "app" else case["documents"][::-1]
                per_document = [[key for key in supplied if key[0] == document] for document in chosen]
                supplied = [keys[0] for keys in per_document if keys] + [key for keys in per_document for key in keys[1:]]
            evidence = [{"content": pages[document, page], "page_number": page, "document_id": document,
                         **({"document_name": titles[document]} if named else {})} for document, page in supplied]
            extra = {}
            if not options.revision:
                # The application reads the full text of the selected documents from its database.
                extra["documents"] = {document: texts[document] for document in case["documents"]}
            started = time.monotonic()
            try:
                if options.extractive:
                    result = module.extract(case["question"], evidence, "extractive_provider", **extra)
                else:
                    result = await module.answer_from_evidence(provider, case["question"], evidence, **extra)
                response = {"status": result.status, "answer": re.sub(r"\s*\[Source[^\]]*\]", "", result.answer),
                            "citations": [{"document": evidence[c.source - 1]["document_id"],
                                           "page": evidence[c.source - 1]["page_number"], "quote": c.quote}
                                          for c in result.citations],
                            "validation": result.validation, "repaired": result.repaired, "tokens": result.tokens}
            except ProviderError as error:
                response = {"status": None, "error": error.code}
            response["latency_ms"] = int((time.monotonic() - started) * 1000)
            rows.append(grade(case, response, pages))
            responses.append({"id": case["id"], **response})
            print(f"{number:>3}/{len(cases)} {'ok  ' if rows[-1]['correct'] else 'MISS'} {case['id']:<26} {response['status']} "
                  f"{response.get('validation')} {response['latency_ms']} ms", flush=True)
            if options.show and not rows[-1]["correct"]:
                print("      Q:", case["question"], "\n      A:", (response.get("answer") or "")[:300].replace("\n", " "), flush=True)
    return {"name": options.name, "pipeline_sha256": source, "revision": options.revision or "working tree", "order": options.order,
            "model": model, "machine": machine(),
            "runtime": {"name": provider.label, "version": runtime_version(provider.name)},
            "generation": {"temperature": settings.LOCAL_LLM_TEMPERATURE, "context_tokens": settings.LOCAL_LLM_CONTEXT_TOKENS,
                           "max_output_tokens": settings.LOCAL_LLM_MAX_OUTPUT_TOKENS, "thinking": settings.LOCAL_LLM_THINKING},
            "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "memory": memory.report(),
            "summary": summarize(rows), "grades": rows, "responses": responses}


def sign_test(better, worse):
    n = better + worse
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(better, worse) + 1)) / 2 ** n) if n else 1.0


def report(results, split, names):
    data = [json.loads((results / split / f"{name}.json").read_text(encoding="utf-8")) for name in names]
    lines = [f"# documind-answers {results.name}, {split}", "", (f"{data[0]['summary']['cases']} cases, dataset SHA-256 "
             f"`{data[0]['dataset_sha256']}`. Labels are AI-drafted and **unreviewed**. Model `{data[0]['model']['identifier']}`."), "",
             "| Measure | " + " | ".join(names) + " |", "| --- |" + " ---: |" * len(names)]

    def line(label, get):
        cells = [get(d["summary"]) for d in data]
        lines.append(f"| {label} | " + " | ".join(f"{c['count']} of {c['n']}" if c["n"] else "none" for c in cells) + " |")

    line(MEASURES["correct"], lambda s: s["overall"]["correct"])
    line("Answer in the files: answered correctly", lambda s: s["answerable_correct"])
    line("Answer in the files: showed an answer (coverage)", lambda s: s["coverage"])
    for name in list(MEASURES)[2:]:
        line(MEASURES[name], lambda s, name=name: s["overall"][name])
    lines.append("| Latency p50 / p95 | " + " | ".join("{p50} / {p95} ms".format(**d["summary"]["latency_ms"]) for d in data) + " |")
    lines += ["", "Right overall, by category:", "", "| Category | " + " | ".join(names) + " |", "| --- |" + " ---: |" * len(names)]
    for category in data[0]["summary"]["by_category"]:
        lines.append(f"| {category} | " + " | ".join("{count} of {n}".format(
            **d["summary"]["by_category"][category]["correct"]) for d in data) + " |")
    first = {g["id"]: g["correct"] for g in data[0]["grades"]}
    for other in data[1:]:
        better = [g["id"] for g in other["grades"] if g["correct"] and not first[g["id"]]]
        worse = [g["id"] for g in other["grades"] if first[g["id"]] and not g["correct"]]
        lines += ["", (f"`{other['name']}` against `{names[0]}`: {len(better)} better, {len(worse)} worse, two-sided sign test "
                  f"p = {sign_test(len(better), len(worse)):.4f}."), "", f"Worse: {', '.join(worse) or 'none'}."]
    for d in data:
        lines += ["", f"## Misses: {d['name']}", ""]
        lines += [f"- `{g['id']}`: expected {g['expected']}, got {g['status'] or g['error']}"
                  + (", **another entity's value**" if g["wrong_entity"] else "") for g in d["grades"] if not g["correct"]] or ["None."]
    text = "\n".join(lines) + "\n"
    (results / split / "comparison.md").write_text(text, encoding="utf-8")
    print(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", choices=("3", "4", "5"), default="3")
    parser.add_argument("--split", choices=("dev", "heldout"), default="dev")
    parser.add_argument("--allow-heldout", action="store_true", help="score the held-out split, once, after a freeze")
    parser.add_argument("--name", default="current")
    parser.add_argument("--revision", help="git revision of backend/app/services/grounded.py")
    parser.add_argument("--model", default="qwen/qwen3.5-9b")
    parser.add_argument("--extractive", action="store_true", help="quoted sentences only, without a model")
    parser.add_argument("--order", choices=("recorded", "app", "app-swapped"), default="recorded",
                        help="order of the passages: as recorded, or as the application orders several documents")
    parser.add_argument("--only", help="regular expression on case ids; nothing is saved")
    parser.add_argument("--show", action="store_true", help="print the misses")
    parser.add_argument("--report", nargs="+", metavar="NAME", help="write comparison.md from saved runs")
    options = parser.parse_args()
    dataset, results = HERE / f"datasets/v{options.dataset}/dataset.json", HERE / f"results/v{options.dataset}"
    if options.report:
        return report(results, options.split, options.report)
    if options.split == "heldout" and not options.allow_heldout:
        parser.error("the held-out split needs --allow-heldout; see EXPERIMENTS.md")
    from run import configure

    configure("lmstudio")
    import os
    os.environ["PRIVATE_LLM_MODEL"] = options.model
    raw = dataset.read_bytes()
    data = json.loads(raw)
    pages = {(d["id"], p["page"]): p["text"] for d in data["documents"] for p in d["pages"]}
    texts = {d["id"]: "\n".join(p["text"] for p in d["pages"]) for d in data["documents"]}
    titles = {d["id"]: d["title"] for d in data["documents"]}
    cases = [c for c in data["cases"] if c["split"] == options.split and re.search(options.only or "", c["id"])]
    result = asyncio.run(run(options, cases, pages, titles, texts))
    s = result["summary"]
    print("correct {count}/{n}".format(**s["overall"]["correct"]), "coverage {count}/{n}".format(**s["coverage"]),
          "wrong entity {count}/{n}".format(**s["overall"]["wrong_entity"]), s["latency_ms"])
    if not options.only:
        (results / options.split).mkdir(parents=True, exist_ok=True)
        (results / options.split / f"{options.name}.json").write_text(json.dumps(
            {"dataset_sha256": hashlib.sha256(raw).hexdigest(), "split": options.split, **result}, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
