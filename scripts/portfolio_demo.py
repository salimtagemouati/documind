"""Run the local portfolio demo after installing the backend and frontend dependencies."""

import argparse
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8774)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="documind-portfolio-") as directory:
        work = Path(directory)
        dist = work / "dist"
        subprocess.run(
            ["npm", "run", "build", "--", "--outDir", str(dist)],
            cwd=ROOT / "frontend",
            env={**os.environ, "VITE_API_URL": "/api/v1", "VITE_TEMPORARY_WORKSPACE": "true"},
            check=True,
        )
        url = f"http://127.0.0.1:{args.port}"
        env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}
        env.update(
            PYTHONPATH=str(ROOT / "backend"),
            ENVIRONMENT="development",
            DATABASE_URL=f"sqlite+aiosqlite:///{work / 'workspace.db'}",
            LOCAL_UPLOAD_DIR=str(work / "uploads"),
            FRONTEND_DIST_DIR=str(dist),
            FRONTEND_URL=url,
            SECRET_KEY=secrets.token_urlsafe(36),
            STORAGE_BACKEND="local",
            LLM_MODEL="local/excerpts",
            REDIS_URL="",
            SUPABASE_URL="https://unused.invalid",
            SUPABASE_ANON_KEY="",
            SUPABASE_SERVICE_KEY="",
            LITELLM_LOCAL_MODEL_COST_MAP="True",
        )
        print(f"Open {url}/register to upload the sample PDF, or {url}/demo for the sample library.", flush=True)
        print("Ctrl-C stops the server and removes this temporary workspace.", flush=True)
        try:
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(args.port),
                    "--no-access-log",
                ],
                cwd=work,
                env=env,
                check=True,
            )
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
