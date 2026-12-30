import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

BACKEND = Path(__file__).parents[1]


def load_bundle():
    path = BACKEND.parent / "scripts/build_vercel_demo.py"
    spec = importlib.util.spec_from_file_location("demo_bundle", path)
    bundle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bundle)
    return bundle


def test_demo_deploy_uses_only_public_command_line_settings():
    bundle = load_bundle()
    with patch.object(bundle.subprocess, "run") as run:
        bundle.deploy()
    assert run.call_count == 2
    for call in run.call_args_list:
        assert all("SECRET_KEY" not in arg for arg in call.args[0])
    assert "LLM_MODEL=local/excerpts" in run.call_args.args[0]


_VISIT = """
import io, socket, sys, time
blocked = set(sys.argv[1].split(","))
class Missing:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in blocked:
            raise ModuleNotFoundError(name)
sys.meta_path.insert(0, Missing())
def offline(*args, **kwargs):
    raise AssertionError("the demo looked up a host")
socket.getaddrinfo = offline
from docx import Document
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app, raise_server_exceptions=False) as client:
    token = client.post("/api/v1/auth/demo", json={}).json()["access_token"]
    demo = {"Authorization": "Bearer " + token}
    files = client.get("/api/v1/documents/", headers=demo).json()["items"]
    linden = next(item["id"] for item in files if item["original_filename"].startswith("linden"))
    ask = lambda question, headers=demo, document=linden: client.post(
        "/api/v1/query/", headers=headers, json={"document_id": document, "question": question}).json()
    assert "24 months" in ask("How long does the warranty last?")["answer"]
    assert ask("Who won the 1998 World Cup?")["status"] == "insufficient_evidence"
    # A failure must still reach the visitor as a handled error, not as a missing package.
    from app.api.routes import query
    keep = query.answer_question
    async def fail(**kwargs):
        raise TimeoutError
    query.answer_question = fail
    failed = client.post("/api/v1/query/", headers=demo, json={"document_id": linden, "question": "When is it due?"})
    assert failed.status_code == 504, failed.text
    query.answer_question = keep
    # A temporary workspace with its own file.
    account = {"email": "visitor@example.com", "password": "Visitor-pass-1", "full_name": "Visitor"}
    client.post("/api/v1/auth/register", json=account)
    login = client.post("/api/v1/auth/login", json={k: account[k] for k in ("email", "password")}).json()
    own = {"Authorization": "Bearer " + login["access_token"]}
    paper, data = Document(), io.BytesIO()
    paper.add_paragraph("The annual membership costs 45 euros.")
    paper.save(data)
    sent = client.post("/api/v1/documents/upload", headers=own, files={"file": ("club.docx", data.getvalue())}).json()
    document = sent.get("document_id") or sent.get("id")
    for _ in range(50):
        if client.get(f"/api/v1/documents/{document}", headers=own).json()["status"] == "ready":
            break
        time.sleep(0.1)
    assert "45 euros" in ask("How much is the annual membership?", own, document)["answer"]
print("VISIT OK")
"""


def test_demo_works_without_the_packages_left_out_of_its_bundle(tmp_path):
    bundle = load_bundle()
    modules = [name.replace("-", "_") for name in bundle.NOT_IN_DEMO]
    env = bundle.DEMO_ENV | {
        "PATH": os.environ["PATH"], "HOME": str(tmp_path), "PYTHONPATH": str(BACKEND), "SECRET_KEY": "0" * 64,
        "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/demo.db", "LOCAL_UPLOAD_DIR": str(tmp_path / "uploads"),
    }
    done = subprocess.run([sys.executable, "-c", _VISIT, ",".join(modules)], env=env, cwd=tmp_path,
                          capture_output=True, text=True, timeout=60)
    assert "VISIT OK" in done.stdout, done.stdout[-1500:] + done.stderr[-2500:]
