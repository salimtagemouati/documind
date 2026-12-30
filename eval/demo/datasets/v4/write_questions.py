"""Have the local model word questions about each file. It sees one file at a time and nothing about the rules.

    backend/.venv/bin/python eval/demo/datasets/v4/write_questions.py > drafts.json      # needs LM Studio

The drafts are not reproducible: the model samples. content.py keeps the ones whose labels were checked.
"""
import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT / "eval/answers"), str(ROOT / "backend")]
FILES = {"v3": ["halden", "gardens", "larkspur", "sauvane", "travel26"], "v4": ["rosmead"], "v5": ["rental", "colonie"]}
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


async def main():
    import run
    run.configure("lmstudio")
    os.environ["PRIVATE_LLM_MODEL"] = "qwen/qwen3.5-9b"
    from app.services.providers import get_provider
    provider = get_provider()
    samples = json.loads((Path(__file__).parent / "samples.json").read_text())
    texts = {key: ("English", "\n".join(item["pages"])) for key, item in samples.items()}
    for version, keys in FILES.items():
        data = json.loads((ROOT / f"eval/answers/datasets/{version}/dataset.json").read_text())
        for item in data["documents"]:
            if item["id"] in keys:
                language = "French" if item["id"] in ("sauvane", "colonie") else "English"
                texts[item["id"]] = (language, "\n".join(page["text"] for page in item["pages"]))
    # The samples are in English, and French visitors ask about them too.
    texts |= {f"{key}-fr": ("French", texts[key][1]) for key in ("linden", "saas")}
    drafts = {}
    for key, (language, text) in texts.items():
        reply = await provider.generate([{"role": "user", "content": PROMPT.format(language=language, text=text)}],
                                        schema=SCHEMA, max_tokens=1800)
        drafts[key] = json.loads(reply.text)
        print(key, file=sys.stderr, flush=True)
    print(json.dumps(drafts, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
