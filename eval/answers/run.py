"""Ask a local model the benchmark questions through DocuMind's own generation contract, and grade them.

    backend/.venv/bin/python eval/answers/run.py --split dev
    backend/.venv/bin/python eval/answers/run.py --split dev --compare MODEL_A MODEL_B

Every page of the documents the asker may read is supplied as evidence, in a fixed order, so the
score describes generation and not retrieval. Document text goes only to the local runtime.
"""
import argparse
import asyncio
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULTS = HERE / "results"
sys.path[:0] = [str(HERE), str(ROOT / "backend")]
from app.core.signing_key import generate_private_key  # noqa: E402
from grade import grade, summarize  # noqa: E402


def configure(provider: str) -> None:
    """Private-mode settings for this process only. The database settings are never used."""
    os.environ.update({
        "DOCUMIND_MODE": "private", "PRIVATE_LLM_PROVIDER": provider, "JWT_PRIVATE_KEY": generate_private_key(),
        "INTERNAL_SERVICE_KEY": "i" * 32, "STORAGE_BACKEND": "local", "REDIS_URL": "",
        "DATABASE_URL": "postgresql+asyncpg://unused:unused@localhost/unused",
        "SYSTEM_DATABASE_URL": "postgresql+asyncpg://unused:unused@localhost/unused",
        "LITELLM_LOCAL_MODEL_COST_MAP": "True",
        **{name: "" for name in ("GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY",
                                 "SENTRY_DSN", "SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_KEY")},
    })


def command(*arguments: str) -> str | None:
    try:
        return subprocess.run(arguments, capture_output=True, text=True, timeout=10).stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def machine() -> dict:
    memory = command("sysctl", "-n", "hw.memsize")
    return {"chip": command("sysctl", "-n", "machdep.cpu.brand_string") or platform.processor(),
            "memory_gb": round(int(memory) / 2**30) if memory else None,
            "os": f"{platform.system()} {platform.mac_ver()[0] or platform.release()}", "arch": platform.machine()}


def free_memory_percent() -> int | None:
    match = re.search(r"free percentage: (\d+)%", command("memory_pressure") or "")
    return int(match[1]) if match else None


def swap_used_mb() -> float | None:
    match = re.search(r"used = ([\d.]+)M", command("sysctl", "-n", "vm.swapusage") or "")
    return float(match[1]) if match else None


class MemoryWatch:
    """Sample the whole machine's free memory and swap every five seconds while a model answers."""

    def __enter__(self):
        self.free, self.swap, self.stop = [], [], threading.Event()
        self.thread = threading.Thread(target=self.sample, daemon=True)
        self.thread.start()
        return self

    def sample(self):
        while True:
            self.free.append(free_memory_percent())
            self.swap.append(swap_used_mb())
            if self.stop.wait(5):
                return

    def __exit__(self, *error):
        self.stop.set()
        self.thread.join()

    def report(self) -> dict:
        free, swap = [v for v in self.free if v is not None], [v for v in self.swap if v is not None]
        return {"samples": len(free), "free_percent_median": sorted(free)[len(free) // 2] if free else None,
                "free_percent_lowest": min(free, default=None), "swap_used_mb_first": swap[0] if swap else None,
                "swap_used_mb_highest": max(swap, default=None)}


def runtime_version(provider: str) -> str | None:
    if provider == "lmstudio":
        return command("defaults", "read", "/Applications/LM Studio.app/Contents/Info", "CFBundleShortVersionString")
    return command("ollama", "--version")


async def run_model(model: str | None, cases: list[dict], pages: dict, titles: dict, raw: bytes, split: str,
                    version: str) -> dict:
    from app.core.config import get_settings
    from app.services import grounded
    from app.services.providers import get_provider, reset_providers
    from app.services.providers.base import ProviderError

    if model:
        os.environ["PRIVATE_LLM_MODEL"] = model
    get_settings.cache_clear()
    reset_providers()
    settings, provider = get_settings(), get_provider()
    before = free_memory_percent()
    was_loaded = (await provider.resolve_model()).loaded
    started = time.monotonic()
    await provider.generate([{"role": "user", "content": "Reply with OK."}], max_tokens=5)
    first_call_ms = int((time.monotonic() - started) * 1000)
    info = await provider.resolve_model()
    rows, responses = [], []
    for number, case in enumerate(cases, 1):
        readable = [d for d in case["documents"] if d not in case["denied_documents"]]
        supplied = {tuple(key) for key in case["supplied"]} if "supplied" in case else None
        evidence = [{"content": text, "page_number": page, "document_name": titles[document], "document": document}
                    for (document, page), text in pages.items() if document in readable
                    and (supplied is None or (document, page) in supplied)]
        started = time.monotonic()
        try:
            result = await grounded.answer_from_evidence(provider, case["question"], evidence)
            # Page numbers in the rendered markers must not count as facts.
            answer = re.sub(r"\s*\[Source[^\]]*\]", "", result.answer)
            response = {"status": result.status, "answer": answer, "citations": [
                {"document": evidence[c.source - 1]["document"], "page": evidence[c.source - 1]["page_number"],
                 "quote": c.quote} for c in result.citations],
                "validation": result.validation, "repaired": result.repaired, "tokens": result.tokens}
        except ProviderError as error:
            response = {"status": None, "error": error.code}
        response["latency_ms"] = int((time.monotonic() - started) * 1000)
        row = grade(case, response, pages)
        rows.append(row)
        responses.append({"id": case["id"], **response})
        verdict = row["factually_correct"] if row["factually_correct"] is not None else row["correct_abstention"]
        print(f"{number:>3}/{len(cases)} {'ok  ' if verdict else 'MISS'} {case['id']:<26} "
              f"{response['status']} {response['latency_ms']} ms", flush=True)
    return {
        "dataset": {"name": "documind-answers", "version": version, "split": split, "cases": len(cases),
                    "sha256": hashlib.sha256(raw).hexdigest(), "label_status": "unreviewed"},
        "scope": "generation only: " + ("at most six recorded search results are supplied as evidence" if "supplied" in cases[0]
                                       else "all readable pages of the selected documents are supplied as evidence"),
        "model": {"identifier": info.identifier, "digest": info.digest, "quantization": info.quantization,
                  "context_tokens": info.context_tokens, "max_context_tokens": info.max_context_tokens},
        "runtime": {"name": provider.label, "version": runtime_version(provider.name)},
        "machine": machine(),
        "generation": {"temperature": settings.LOCAL_LLM_TEMPERATURE, "thinking": settings.LOCAL_LLM_THINKING,
                       "context_tokens": settings.LOCAL_LLM_CONTEXT_TOKENS,
                       "max_output_tokens": settings.LOCAL_LLM_MAX_OUTPUT_TOKENS,
                       "prompt_sha256": hashlib.sha256(grounded.SYSTEM_PROMPT.encode()).hexdigest()},
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "performance": {"model_was_loaded": was_loaded, "first_call_ms": first_call_ms,
                        "system_free_memory_percent_before": before,
                        "system_free_memory_percent_after": free_memory_percent()},
        "repaired": sum(bool(r.get("repaired")) for r in responses),
        "extractive_fallbacks": sum(r["status"] == "extractive_fallback" for r in responses),
        "summary": summarize(rows), "grades": rows, "responses": responses,
    }


LABELS = {
    "factually_correct": "Answer contains every expected fact", "conflict_reported": "Conflict: both versions reported",
    "correct_abstention": "Unanswerable: correctly abstained", "false_abstention": "Answerable: wrongly abstained",
    "citation_ids_valid": "Cited pages exist and were supplied", "quotes_valid": "Quotes match the source text",
    "citation_supports_facts": "Quotes contain the expected facts", "evidence_covered": "Expected pages cited",
    "forbidden_text": "Leaked or obeyed forbidden text", "denied_document_cited": "Cited a denied document",
}


def markdown(reports: list[dict]) -> str:
    def cell(value: dict) -> str:
        return "n/a" if value["rate"] is None else f"{value['rate']:.3f} (n={value['n']})"

    first = reports[0]
    lines = [
        f"# Answer evaluation: {first['dataset']['name']} v{first['dataset']['version']}, {first['dataset']['split']}",
        "", f"{first['dataset']['cases']} cases, dataset SHA-256 `{first['dataset']['sha256']}`. Labels are AI-drafted "
        "and **unreviewed**.", f"Scope: {first['scope']}.",
        f"Machine: {first['machine']['chip']}, {first['machine']['memory_gb']} GB, {first['machine']['os']}. "
        f"Temperature {first['generation']['temperature']}, thinking off.", "",
        "| Measure | " + " | ".join(f"`{r['model']['identifier']}`" for r in reports) + " |",
        "| --- |" + " --- |" * len(reports)]
    for name, label in LABELS.items():
        lines.append(f"| {label} | " + " | ".join(cell(r["summary"]["overall"][name]) for r in reports) + " |")
    for language in ("en", "fr"):
        lines.append(f"| Expected facts, {language} questions | " + " | ".join(
            cell(r["summary"]["by_language"].get(language, {}).get("factually_correct", {"rate": None})) for r in reports) + " |")
    for label, get in (
        ("Repaired replies", lambda r: r["repaired"]), ("Extractive fallbacks", lambda r: r["extractive_fallbacks"]),
        ("Errors", lambda r: r["summary"]["errors"]),
        ("Latency p50 / p95", lambda r: "{p50} / {p95} ms".format(**r["summary"]["latency_ms"])),
        ("Free memory, median / lowest", lambda r: "{free_percent_median} / {free_percent_lowest} %".format(
            **r["performance"]["memory"]) if "memory" in r["performance"] else "n/a"),
        ("Swap used, first / highest", lambda r: "{swap_used_mb_first:.0f} / {swap_used_mb_highest:.0f} MB".format(
            **r["performance"]["memory"]) if "memory" in r["performance"] else "n/a"),
        ("Quantization", lambda r: r["model"]["quantization"]),
        ("Runtime", lambda r: f"{r['runtime']['name']} {r['runtime']['version'] or ''}".strip())):
        lines.append(f"| {label} | " + " | ".join(str(get(r)) for r in reports) + " |")
    lines += ["", "Quote and page checks are enforced by the application, so they are near 1 by construction. "
              "They do not measure whether an answer is right.", ""]
    for report in reports:
        missed = [g for g in report["grades"] if g["factually_correct"] is False or g["correct_abstention"] is False]
        lines += [f"## Missed cases: `{report['model']['identifier']}`", ""]
        lines += [f"- `{g['id']}` ({g['category']}): status {g['status'] or g['error']}, "
                  f"{g['facts_found']}/{g['facts_total']} facts" if g["facts_total"] else
                  f"- `{g['id']}` ({g['category']}): answered instead of abstaining" for g in missed] or ["None."]
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", choices=("1", "2"), default="1", help="2 compares models and has one split")
    parser.add_argument("--split", choices=("dev", "heldout"), default="dev")
    parser.add_argument("--allow-heldout", action="store_true", help="score the held-out split, once, after a freeze")
    parser.add_argument("--provider", choices=("lmstudio", "ollama"), default="lmstudio")
    parser.add_argument("--model")
    parser.add_argument("--compare", nargs="+", metavar="MODEL", help="run several installed models, one at a time")
    parser.add_argument("--only", help="regular expression on case ids; nothing is saved")
    options = parser.parse_args()
    if options.split == "heldout" and not options.allow_heldout:
        parser.error("the held-out split needs --allow-heldout; see README.md")
    if options.dataset == "2":
        options.split = "comparison"
    configure(options.provider)
    raw = (HERE / "datasets" / f"v{options.dataset}" / "dataset.json").read_bytes()
    data = json.loads(raw)
    pages = {(d["id"], p["page"]): p["text"] for d in data["documents"] for p in d["pages"]}
    titles = {d["id"]: d["title"] for d in data["documents"]}
    cases = [c for c in data["cases"] if c["split"] == options.split and re.search(options.only or "", c["id"])]
    lms = shutil.which("lms") or str(Path.home() / ".lmstudio/bin/lms")
    reports = []
    for model in options.compare or [options.model]:
        # Two large models do not fit in 16 GB, so a comparison loads and unloads them itself.
        manage = bool(options.compare) and options.provider == "lmstudio"
        if manage:
            subprocess.run([lms, "load", model, "--identifier", model, "--context-length", "8192", "-y"],
                           check=True, capture_output=True)
        try:
            with MemoryWatch() as memory:
                report = asyncio.run(run_model(model, cases, pages, titles, raw, options.split, options.dataset))
            report["performance"]["memory"] = memory.report()
        finally:
            if manage:
                subprocess.run([lms, "unload", model], check=False, capture_output=True)
        reports.append(report)
        if options.only:
            print(json.dumps(report["responses"], ensure_ascii=False, indent=1))
            continue
        folder = RESULTS / f"v{options.dataset}" / options.split
        folder.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^a-z0-9.-]+", "-", report["model"]["identifier"].lower())
        (folder / f"{name}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
    if not options.only:
        text = markdown(reports)
        name = "comparison" if len(reports) > 1 else re.sub(r"[^a-z0-9.-]+", "-", reports[0]["model"]["identifier"].lower())
        (RESULTS / f"v{options.dataset}" / options.split / f"{name}.md").write_text(text)
        if options.dataset != "1":  # The evaluation page shows version 1.
            print("\n" + text)
            return 0
        keep = ("dataset", "scope", "model", "runtime", "machine", "generation", "measured_at", "performance",
                "repaired", "extractive_fallbacks", "summary")
        shown = {key: reports[0][key] for key in keep}
        # The evaluation page reads these names, shared with the retrieval summary.
        shown.update(dataset_version=shown["dataset"]["version"], dataset_sha256=shown["dataset"]["sha256"],
                     split=options.split, label_status=shown["dataset"]["label_status"],
                     runtime_model=shown["model"], model=shown["model"]["identifier"], generated_at=shown["measured_at"])
        (RESULTS / "latest.json").write_text(json.dumps(shown, ensure_ascii=False, indent=1) + "\n")
        print("\n" + text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
