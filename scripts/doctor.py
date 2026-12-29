#!/usr/bin/env python3
"""Check whether this machine can run DocuMind's private mode. Reads only; changes nothing.

Standard library only, Python 3.9 or newer. Exits with 1 when something blocks private mode.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LMS = Path.home() / ".lmstudio" / "bin" / "lms"
GB = 1024 ** 3
OK, WARN, FAIL = "ok", "warn", "FAIL"

# Local servers only: ignore HTTP_PROXY.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
results: list[tuple[str, str, str, str]] = []


def report(state: str, name: str, detail: str, fix: str = "") -> None:
    results.append((state, name, detail, fix))


def run(*command: str, timeout: int = 15) -> tuple[int, str]:
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        return done.returncode, (done.stdout + done.stderr).strip()
    except FileNotFoundError:
        return 127, "not found"
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 124, type(exc).__name__


def get_json(url: str, body: dict | None = None) -> dict | None:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with _opener.open(request, timeout=4) as response:
            value = json.load(response)
            return value if isinstance(value, dict) else None
    except (OSError, ValueError, urllib.error.URLError):
        return None


def private_settings() -> dict[str, str]:
    """Non-secret values from deploy/private.env, overridden by the environment."""
    names = {"PRIVATE_LLM_PROVIDER", "PRIVATE_LLM_MODEL", "PRIVATE_EMBEDDING_PROVIDER", "PRIVATE_EMBEDDING_MODEL",
             "DOCUMIND_PORT"}
    values: dict[str, str] = {}
    try:
        for line in (ROOT / "deploy" / "private.env").read_text(encoding="utf-8").splitlines():
            name, found, value = line.partition("=")
            if found and name.strip() in names:
                values[name.strip()] = value.strip().strip("\"'")
    except OSError:
        pass
    values.update({name: os.environ[name] for name in names if name in os.environ})
    return values


def check_docker() -> None:
    if shutil.which("docker") is None:
        report(FAIL, "Docker", "not installed", "Install Docker Desktop or another Docker engine.")
        return
    code, output = run("docker", "version", "--format", "{{.Server.Version}}")
    if code:
        report(FAIL, "Docker", "installed, but the engine is not running", "Start Docker, then run this again.")
        return
    code, compose = run("docker", "compose", "version", "--short")
    if code:
        report(FAIL, "Docker", f"engine {output}, without Compose v2", "Install the Docker Compose plugin.")
        return
    report(OK, "Docker", f"engine {output}, Compose {compose}")


def report_models(runtime: str, models: list[tuple[str, str]], wanted: dict[str, str], needed: dict[str, bool],
                  hint: str) -> None:
    for kind, label in (("generation", "generation model"), ("embedding", "embedding model")):
        if not needed[kind]:
            continue
        names = sorted(name for name, model_kind in models if model_kind == kind)
        listed = ", ".join(names) or "none"
        variable = "PRIVATE_LLM_MODEL" if kind == "generation" else "PRIVATE_EMBEDDING_MODEL"
        # Without embeddings, questions still work through keyword search.
        severity = FAIL if kind == "generation" else WARN
        name = f"{runtime} {label}"
        configured = wanted[kind]
        if configured:
            if configured in names or f"{configured}:latest" in names:
                report(OK, name, configured)
            else:
                report(severity, name, f"{configured} is not listed; found: {listed}",
                       f"Install it, or set {variable} to a listed identifier.")
        elif not names:
            report(severity, name, "none installed", hint)
        elif len(names) > 1:
            report(severity, name, f"several installed: {listed}", f"Set {variable} to one of them.")
        else:
            report(OK, name, names[0])


def check_lm_studio(required: bool, wanted: dict[str, str], needed: dict[str, bool]) -> None:
    severity = FAIL if needed["generation"] else WARN
    if not LMS.exists():
        if required:
            report(WARN, "LM Studio command", "lms was not found in ~/.lmstudio/bin",
                   "Open LM Studio once, which installs lms.")
    data = get_json("http://127.0.0.1:1234/api/v0/models")
    if data is None:
        if required or LMS.exists():
            report(severity, "LM Studio server", "not answering on 127.0.0.1:1234",
                   "Start it from the Developer tab or with: lms server start")
        return
    kinds = {"llm": "generation", "vlm": "generation", "embeddings": "embedding"}
    items = [item for item in data.get("data", []) if item.get("id")]
    report(OK, "LM Studio server", f"answering on 127.0.0.1:1234, {len(items)} model(s) listed")
    if required:
        report_models("LM Studio", [(item["id"], kinds.get(item.get("type"), "other")) for item in items], wanted,
                      needed, "Download one in LM Studio.")
        for item in items:
            loaded = item.get("loaded_context_length")
            if kinds.get(item.get("type")) == "generation" and loaded and loaded < 8192:
                report(WARN, "LM Studio context", f"{item['id']} is loaded with {loaded} tokens",
                       f"Reload it: lms load {item['id']} --context-length 8192")
            # Loaded on demand, LM Studio uses its default context. For Qwen3-Embedding that asked for a
            # 10 GB buffer and failed on 16 GB. Passages have at most about 1,000 tokens.
            if (item["id"] == wanted["embedding"] and not loaded
                    and (item.get("max_context_length") or 0) > 8192):
                report(WARN, "LM Studio embedding model", f"{item['id']} is not loaded; loading it on demand may "
                       "run out of memory", f"Load it with a small context: lms load {item['id']} "
                       f"--context-length 2048 --identifier {item['id']}")
    if LMS.exists():
        code, output = run(str(LMS), "link", "status")
        # LM Link serves another machine's models through this address, which no allow-list can see.
        if code == 0 and output and "not running" not in output.lower() and "disabled" not in output.lower():
            report(WARN, "LM Link", "may be active; requests to localhost can then run on another device",
                   "For private mode turn it off: lms link disable")


def check_ollama(required: bool, wanted: dict[str, str], needed: dict[str, bool]) -> None:
    base = "http://127.0.0.1:11434"
    version = get_json(f"{base}/api/version")
    if version is None:
        if required:
            report(FAIL, "Ollama server", "not answering on 127.0.0.1:11434", "Start it with: ollama serve")
        elif shutil.which("ollama") is None:
            report(OK, "Ollama", "not installed; it is only needed as the alternative to LM Studio")
        else:
            report(OK, "Ollama", "installed and stopped; private mode is set to another provider")
        return
    report(OK, "Ollama server", f"version {version.get('version', 'unknown')}")
    models = []
    for item in (get_json(f"{base}/api/tags") or {}).get("models") or []:
        name = item.get("name", "")
        if item.get("remote_host") or item.get("remote_model") or name.endswith(("-cloud", ":cloud")):
            report(WARN, "Ollama cloud model", f"{name} runs on ollama.com; private mode ignores it",
                   f"Remove it with: ollama rm {name}, or start Ollama with OLLAMA_NO_CLOUD=1")
            continue
        if required:
            capabilities = (get_json(f"{base}/api/show", {"model": name}) or {}).get("capabilities")
            if capabilities is None:
                capabilities = ["embedding" if "embed" in name.lower() else "completion"]
            models.append((name, "embedding" if "embedding" in capabilities else "generation"))
    if required:
        report_models("Ollama", models, wanted, needed, "Install one with: ollama pull <model>")


def check_port(port: int) -> None:
    with socket.socket() as probe:
        probe.settimeout(1)
        busy = probe.connect_ex(("127.0.0.1", port)) == 0
    if not busy:
        report(OK, f"Port {port}", "free")
        return
    code, names = run("docker", "ps", "--filter", f"publish={port}", "--format", "{{.Names}}")
    if code == 0 and "documind" in names:
        report(OK, f"Port {port}", "used by the running DocuMind stack")
    else:
        report(FAIL, f"Port {port}", "used by another program",
               f"Find it with: lsof -nP -iTCP:{port} -sTCP:LISTEN, or set DOCUMIND_PORT in deploy/private.env")


def memory_bytes() -> int | None:
    if sys.platform == "darwin":
        code, output = run("sysctl", "-n", "hw.memsize")
        return int(output) if code == 0 and output.isdigit() else None
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (AttributeError, OSError, ValueError):
        return None


def check_machine() -> None:
    total = memory_bytes()
    if total is None:
        report(WARN, "Memory", "could not be read")
    elif total < 15 * GB:
        report(WARN, "Memory", f"{total / GB:.0f} GB",
               "A 9B model at 4 bits needs about 16 GB in total. Use a smaller model or the extractive provider.")
    else:
        report(OK, "Memory", f"{total / GB:.0f} GB")
    free = shutil.disk_usage(ROOT).free
    if free < 5 * GB:
        report(FAIL, "Disk", f"{free / GB:.0f} GB free", "Free at least 5 GB for images and the database.")
    elif free < 15 * GB:
        report(WARN, "Disk", f"{free / GB:.0f} GB free", "Images, models and data need about 15 GB.")
    else:
        report(OK, "Disk", f"{free / GB:.0f} GB free")


def main() -> int:
    settings = private_settings()
    llm = settings.get("PRIVATE_LLM_PROVIDER") or "lmstudio"
    embedding = settings.get("PRIVATE_EMBEDDING_PROVIDER") or "lmstudio"
    wanted = {"generation": settings.get("PRIVATE_LLM_MODEL", ""),
              "embedding": settings.get("PRIVATE_EMBEDDING_MODEL", "")}
    port = settings.get("DOCUMIND_PORT") or "8088"

    def needs(runtime: str) -> dict[str, bool]:
        return {"generation": llm == runtime, "embedding": embedding == runtime}

    print(f"DocuMind private mode on {platform.system()} {platform.machine()} "
          f"(generation: {llm}, embeddings: {embedding})\n")
    check_docker()
    check_lm_studio("lmstudio" in (llm, embedding), wanted, needs("lmstudio"))
    check_ollama("ollama" in (llm, embedding), wanted, needs("ollama"))
    if port.isdigit() and 0 < int(port) < 65536:
        check_port(int(port))
    else:
        report(FAIL, "Port", "DOCUMIND_PORT is not a port number", "Set it in deploy/private.env.")
    check_machine()
    if not (ROOT / "deploy" / "private.env").exists():
        report(WARN, "Settings", "deploy/private.env does not exist yet", "Create it with: make private-env")

    for state, name, detail, fix in results:
        print(f"[{state:>4}] {name}: {detail}")
        if fix:
            print(f"       fix: {fix}")
    blocking = sum(state == FAIL for state, *_ in results)
    print(f"\n{blocking} blocking problem(s), {sum(state == WARN for state, *_ in results)} warning(s).")
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
