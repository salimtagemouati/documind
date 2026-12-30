"""Have the local model word questions about each file. It sees one file at a time and nothing about the rules.

    backend/.venv/bin/python eval/demo/write_questions.py v4 drafts.json      # needs LM Studio

The drafts are not reproducible: the model samples. content.py keeps the ones whose labels were checked.
"""
import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "eval/answers"), str(ROOT / "backend")]
# Which files of eval/answers each set of questions is about.
SETS = {
    "v4": {"v3": ["halden", "gardens", "larkspur", "sauvane", "travel26"], "v4": ["rosmead"], "v5": ["rental", "colonie"]},
    "fit": {"v3": ["morrow", "kerdrel", "montclar", "stonecrop", "lab5", "refuges", "inspection"],
            "v4": ["quillon", "ferries", "archive"], "v5": ["log", "courrier"]},
    # These come from eval/datasets/v2, which the demo's rules were never tried on.
    "v5": {"v2": ["harbor-lease", "northwind-policy", "brightline-fleet", "la-verriere", "meridian-agreement", "ashford-handbook",
                  "hillcrest-solar", "tilleuls-charte"]},
    # The four sample files again, in a recruiter's words, and files of eval/datasets that were never used here.
    "v6": {"v2": ["harbor-amendment", "quarry-manual", "ward-handbook"], "v1": ["atlas", "cedar", "gale"]},
}
RECRUITER = """You are a recruiter with five minutes to try a document question tool on a portfolio site. You are not an expert in the \
subject and you type quickly, the way you would type into a chat. Do not copy the wording of the file.
"""
GENERAL = {"type": "object", "properties": {"questions": {"type": "array", "items": {"type": "string"}, "minItems": 24, "maxItems": 24}},
           "required": ["questions"], "additionalProperties": False}
GENERAL_PROMPT = """Write 24 questions that people ask a search engine and that have nothing to do with contracts, reports or staff rules: \
science, sport, cooking, travel, history, music, health, computers, everyday problems. Write 16 in English and 8 in French. \
Vary the form: who, what, when, where, why, how, how much, how many, can I, is it."""
FRENCH = {"sauvane", "colonie", "kerdrel", "montclar", "refuges", "ferries", "archive", "courrier", "la-verriere", "tilleuls-charte"}
ITEM = {"type": "object", "properties": {"question": {"type": "string"}, "sentence": {"type": "string"}},
        "required": ["question", "sentence"], "additionalProperties": False}
SCHEMA = {"type": "object", "properties": {
    "answered": {"type": "array", "items": ITEM, "minItems": 9, "maxItems": 9},
    "not_answered": {"type": "array", "items": {"type": "string"}, "minItems": 4, "maxItems": 4}},
    "required": ["answered", "not_answered"], "additionalProperties": False}
PROMPT = """You are a visitor trying a document question tool. Below is one file. Write questions the way different people type them: \
some short, some long, some in everyday words that the file does not use. Vary what you ask about: people, dates, amounts, conditions, \
exceptions, reasons.
1. "answered": 9 questions the file answers. For each, copy the one sentence that answers it, word for word, from the file.
2. "not_answered": 4 questions a reader could reasonably ask about this subject, but that the file does not answer.
Write the questions in {language}. Each question must make sense on its own.

FILE:
{text}"""


async def main(name, out):
    import run
    run.configure("lmstudio")
    os.environ["PRIVATE_LLM_MODEL"] = "qwen/qwen3.5-9b"
    from app.services.providers import get_provider
    provider = get_provider()
    texts = {}
    if name in ("v4", "v6"):
        samples = json.loads((Path(__file__).parent / "datasets/v1/samples.json").read_text())
        texts = {key: ("English", "\n".join(item["pages"])) for key, item in samples.items()}
    for version, keys in SETS[name].items():
        folder = "eval/datasets" if name in ("v5", "v6") else "eval/answers/datasets"
        data = json.loads((ROOT / folder / version / "dataset.json").read_text())
        for item in data["documents"]:
            if item["id"] in keys:
                language = "French" if item["id"] in FRENCH else "English"
                texts[item["id"]] = (language, "\n".join(page["text"] for page in item["pages"]))
    if name == "v4":  # The samples are in English, and French visitors ask about them too.
        texts |= {f"{key}-fr": ("French", texts[key][1]) for key in ("linden", "saas")}
    drafts = {}
    if name == "v6":
        texts |= {f"{key}-fr": ("French", texts[key][1]) for key in ("linden", "apex")}
    if name in ("v5", "v6"):
        reply = await provider.generate([{"role": "user", "content": GENERAL_PROMPT + (" Avoid the most common trivia questions." if name == "v6" else "")}], schema=GENERAL, max_tokens=1500)
        drafts["general"] = json.loads(reply.text)["questions"]
    for key, (language, text) in texts.items():
        prompt = (RECRUITER if name == "v6" else "") + PROMPT.format(language=language, text=text)
        reply = await provider.generate([{"role": "user", "content": prompt}],
                                        schema=SCHEMA, max_tokens=1800)
        drafts[key] = json.loads(reply.text)
        print(key, file=sys.stderr, flush=True)
        Path(out).write_text(json.dumps(drafts, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:3]))
