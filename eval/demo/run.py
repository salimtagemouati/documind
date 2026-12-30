"""Ask the public demo's own search and answer code the questions of documind-demo.

    backend/.venv/bin/python eval/demo/run.py --split dev --name current
    backend/.venv/bin/python eval/demo/run.py --split dev --name original --revision 07a55a6

Files are stored in a temporary SQLite database with the application's own chunking, and questions go
through the functions behind /query and /query/multi. No server, model, network or application data.
A held-out split needs --allow-heldout: score it once, after recording the frozen code in EXPERIMENTS.md.
"""
import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
from io import BytesIO
from pathlib import Path
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from grade import grade, summary

ANSWER_CODE = ("local_excerpts.py", "excerpt_answers.py", "excerpt_words.py", "ai_service.py", "rag_service.py", "scope.py", "word_vectors.py", "word_vectors.npz", "excerpt_weights.json")


async def ask_all(cases, documents):
    from app.core.security import hash_password
    from app.db.database import AsyncSessionLocal, init_db
    from app.models.models import Document, DocumentStatus, User, UserRole
    from app.services.ai_service import answer_question, synthesize_multi_document_query
    from app.services.document_processor import chunk_text
    from app.services.rag_service import build_document_index

    assert await init_db()
    ids = {}
    async with AsyncSessionLocal() as db:
        user = User(id=uuid4(), email="demo@example.com", hashed_password=hash_password(uuid4().hex), full_name="Demo",
                    role=UserRole.premium, is_verified=True, is_active=True)
        db.add(user)
        await db.flush()
        for key, item in documents.items():
            text = "\f".join(item["pages"])
            chunks = chunk_text(text)
            document = Document(id=uuid4(), user_id=user.id, filename=item["filename"], original_filename=item["filename"],
                                file_type=item["filename"].rsplit(".")[-1], file_size_bytes=len(text), storage_path=f"x/{key}",
                                status=DocumentStatus.ready, raw_text=text, chunk_count=len(chunks),
                                page_count=len(item["pages"]), language=item["language"])
            db.add(document)
            await db.flush()
            ids[key] = document.id
            await build_document_index(db, document.id, chunks, commit=False)
        await db.commit()
        keys = {value: key for key, value in ids.items()}
        responses = []
        for case in cases:
            wanted = [ids[key] for key in case["documents"]]
            start = time.perf_counter()
            if len(wanted) == 1:
                result = await answer_question(db=db, document_id=wanted[0], user_id=user.id, question=case["question"],
                                               query_id=uuid4(), filename=documents[case["documents"][0]]["filename"])
            else:
                result = await synthesize_multi_document_query(db=db, document_ids=wanted, user_id=user.id,
                                                               question=case["question"], query_id=uuid4(),
                                                               documents_meta=[{"id": ids[key], "name": documents[key]["filename"]}
                                                                               for key in case["documents"]])
            responses.append({
                "id": case["id"], "answer": result.answer, "status": result.status,
                "closest": [item.quote for item in getattr(result, "citations", None) or [] if result.status == "insufficient_evidence"],
                "ms": round((time.perf_counter() - start) * 1000, 1),
                "sources": [{"document": keys[getattr(source, "document_id", wanted[0])], "page": source.page_number,
                             "content": source.content} for source in result.sources]})
        return responses


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", choices=("1", "2", "3", "4", "5", "6"), default="1")
    parser.add_argument("--split", choices=("guided", "dev", "heldout"), required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--revision", help="run the application code of this git revision")
    parser.add_argument("--allow-heldout", action="store_true")
    parser.add_argument("--show", action="store_true", help="print the questions that were not answered right")
    parser.add_argument("--dry", action="store_true", help="do not write a result file")
    parser.add_argument("--require-all", action="store_true", help="fail unless every question is answered right")
    options = parser.parse_args()
    if options.split == "heldout" and not options.allow_heldout:
        parser.error("the held-out split is scored once, with --allow-heldout")
    raw = (HERE / f"datasets/v{options.dataset}/dataset.json").read_bytes()
    dataset = json.loads(raw)
    documents = {item["id"]: item for item in dataset["documents"]}
    cases = [case for case in dataset["cases"] if case["split"] == options.split]

    with tempfile.TemporaryDirectory() as work:
        app = ROOT / "backend"
        if options.revision:
            archive = subprocess.run(["git", "archive", options.revision, "backend/app"], cwd=ROOT, check=True, capture_output=True)
            with tarfile.open(fileobj=BytesIO(archive.stdout)) as files:
                files.extractall(work, filter="data")
            app = Path(work) / "backend"
        os.environ.update({
            "ENVIRONMENT": "test", "DATABASE_URL": f"sqlite+aiosqlite:///{work}/demo.db", "LLM_MODEL": "local/excerpts",
            "SECRET_KEY": "0" * 64, "REDIS_URL": "", "ENABLE_RERANKING": "false", "STORAGE_BACKEND": "local",
            "LOCAL_UPLOAD_DIR": f"{work}/uploads", "SUPABASE_URL": "https://unused.invalid", "SUPABASE_ANON_KEY": "",
            "SUPABASE_SERVICE_KEY": "", "LOG_LEVEL": "ERROR"})
        sys.path.insert(0, str(app))
        os.chdir(work)  # so that no .env file is read
        responses = asyncio.run(ask_all(cases, documents))
        os.chdir(ROOT)
        code = hashlib.sha256(b"".join(path.read_bytes() for name in ANSWER_CODE
                                       if (path := app / "app/services" / name).exists())).hexdigest()
    grades = [grade(case, response, documents) for case, response in zip(cases, responses)]
    result = summary(grades, [response["ms"] for response in responses])
    if options.show:
        for case, response, item in zip(cases, responses, grades):
            if not item["correct"] or item["extra"]:
                print("MISS " if not item["correct"] else "extra", item["id"], case["documents"], case["question"], "=>",
                      response["answer"][:230].replace("\n", " "))
    print(json.dumps(result))
    if not options.dry:
        out = HERE / "results" / f"v{options.dataset}" / options.split
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{options.name}.json").write_text(json.dumps({
            "dataset": dataset["name"], "dataset_sha256": hashlib.sha256(raw).hexdigest(), "split": options.split,
            "revision": options.revision or "working tree", "answer_code_sha256": code, "summary": result, "grades": grades,
            "responses": [{**response, "sources": [{k: v for k, v in source.items() if k != "content"}
                                                   for source in response["sources"]]} for response in responses],
        }, ensure_ascii=False, indent=1) + "\n")
    if options.require_all and not all(item["correct"] for item in grades):
        sys.exit("some questions were not answered right")


if __name__ == "__main__":
    main()
