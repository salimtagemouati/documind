"""End-to-end check of a running private stack through its public entry point only.

    make private-up && backend/.venv/bin/python scripts/private_e2e.py

It seeds the fictional organization, then uses extra throwaway accounts and documents. With a
local model running it checks real answers; `--no-model` checks everything that needs none.
"""

import argparse
import csv
import io
import secrets
import subprocess
import time
from pathlib import Path

from private_client import ApiError, Client, make_pdf
from seed_private_demo import seed, wait_ready

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = [
    "docker",
    "compose",
    "--env-file",
    str(ROOT / "deploy/private.env"),
    "-f",
    str(ROOT / "deploy/compose.private.yml"),
]
results: list[tuple[str, bool]] = []


def check(name: str, passed: bool, note: object = "") -> None:
    results.append((name, bool(passed)))
    print(f"{'PASS' if passed else 'FAIL'}  {name}{'' if passed else f'  [{note}]'}", flush=True)


def refused(action, *codes: int) -> bool:
    try:
        action()
    except ApiError as error:
        return error.status in codes
    return False


def ask(client: Client, document_id: str, question: str) -> dict:
    return client.call("POST", "/query/", {"document_id": document_id, "question": question})


def main(base: str, model: bool) -> int:
    world = seed(base)
    clients, documents, groups = world["clients"], world["documents"], world["groups"]
    admin, hr, sales, auditor = (clients[key] for key in ("admin", "hr", "sales", "auditor"))
    organization = f"/organizations/{world['organization']}"
    contract, salaries = documents["norvane-supply-contract.pdf"], documents["politique-salariale-2026.pdf"]

    status = sales.call("GET", "/system/status")
    check(
        "status reports private mode without external processing",
        status["mode"] == "private" and status["external_processing"] is False,
        status,
    )

    code, body, headers = sales.raw("GET", f"/documents/{contract}/file")
    check("original PDF opens for an authorized user", code == 200 and body.startswith(b"%PDF"), code)
    for name, client in (("sales member", sales), ("administrator without a grant", admin), ("auditor", auditor)):
        blocked = all(
            client.raw("GET", f"/documents/{salaries}{path}")[0] == 404 for path in ("", "/analysis", "/file")
        )
        check(f"HR document is invisible to the {name}", blocked)
        check(
            f"HR document cannot be queried by the {name}",
            refused(lambda client=client: ask(client, salaries, "Quelle est la prime ?"), 404),
        )
        listed = [d["id"] for d in client.call("GET", "/documents/?page_size=100")["items"]]
        check(f"HR document is not listed for the {name}", salaries not in listed)
    check(
        "mixed multi-document query with one unreadable document is refused",
        refused(
            lambda: sales.call(
                "POST", "/query/multi", {"document_ids": [contract, salaries], "question": "Compare them"}
            ),
            404,
        ),
    )

    # A second organization, unrelated to the first.
    suffix, password = secrets.token_hex(4), "Tmp1-" + secrets.token_urlsafe(18)
    outsider_email = f"outsider-{suffix}@elsewhere.example.com"
    Client(base).call(
        "POST", "/auth/register", {"email": outsider_email, "password": password, "full_name": "Outsider"}
    )
    outsider = Client.login(base, outsider_email, password)
    outsider.call("POST", "/organizations", {"name": f"Elsewhere {suffix}"})
    check(
        "other organization cannot read the document",
        refused(lambda: outsider.call("GET", f"/documents/{contract}"), 404),
    )
    check(
        "other organization cannot read members, groups or audit",
        all(
            refused(lambda path=path: outsider.call("GET", organization + path), 404)
            for path in ("/members", "/groups", "/audit-events")
        ),
    )
    check(
        "grant to someone outside the organization is refused",
        refused(
            lambda: sales.call(
                "POST",
                f"/documents/{contract}/permissions",
                {"grantee_type": "user", "grantee_id": outsider.call("GET", "/auth/me")["id"], "permissions": ["read"]},
            ),
            400,
            404,
            409,
            422,
        ),
    )

    # Sharing, revocation and history on a throwaway document.
    code_word = f"QX-{secrets.token_hex(3).upper()}"
    shared = sales.upload(
        f"handover-{suffix}.pdf",
        make_pdf(
            [["Handover note"], [f"The storage code is {code_word}.", "The spare key is kept at the front desk."]]
        ),
        world["organization"],
    )["id"]
    check("uploaded PDF is indexed", wait_ready(sales, shared)["status"] == "ready")
    check("new document is private to its owner", refused(lambda: hr.call("GET", f"/documents/{shared}"), 404))
    hr_id = hr.call("GET", "/auth/me")["id"]
    sales.call(
        "POST",
        f"/documents/{shared}/permissions",
        {"grantee_type": "user", "grantee_id": hr_id, "permissions": ["query"]},
    )
    check("direct grant opens the document", hr.call("GET", f"/documents/{shared}")["id"] == shared)
    check("query grant does not allow deletion", refused(lambda: hr.call("DELETE", f"/documents/{shared}"), 403))
    if model:
        answer = ask(hr, shared, "What is the storage code?")
        check("shared document answers with the fact", code_word in answer["answer"], answer.get("status"))
        check(
            "answer cites physical page 2 with an exact quote",
            any(c["page_number"] == 2 and code_word in c["quote"] for c in answer.get("citations") or []),
            answer.get("citations"),
        )
        warranty = ask(sales, contract, "How long is the warranty?")
        check(
            "contract warranty is answered from page 3",
            "24" in warranty["answer"] and any(c["page_number"] == 3 for c in warranty["citations"]),
            warranty["answer"],
        )
        nothing = ask(sales, contract, "Who is the managing director of Norvane?")
        check("unsupported question abstains", nothing["status"] == "insufficient_evidence", nothing["answer"])
        raise_answer = ask(hr, salaries, "What is the profit-sharing bonus per employee?")
        check(
            "HR member gets the restricted answer across languages",
            "450" in raise_answer["answer"],
            raise_answer["answer"],
        )

    def past() -> list[dict]:
        return hr.call("GET", f"/query/history?document_id={shared}")["items"]

    for grant in sales.call("GET", f"/documents/{shared}/permissions")["grants"]:
        sales.call("DELETE", f"/documents/{shared}/permissions/{grant['id']}")
    check("revoked user cannot open the document", refused(lambda: hr.call("GET", f"/documents/{shared}"), 404))
    check(
        "revoked user cannot repeat the cached question",
        refused(lambda: ask(hr, shared, "What is the storage code?"), 404),
    )
    if model:
        item = past()[0]
        check(
            "history hides the answer after revocation",
            item["access_revoked"] and code_word not in str({k: v for k, v in item.items() if k != "question"}),
            item,
        )

    sales.call(
        "POST",
        f"/documents/{shared}/permissions",
        {"grantee_type": "group", "grantee_id": groups["HR"], "permissions": ["read"]},
    )
    check("group grant is inherited", hr.call("GET", f"/documents/{shared}")["id"] == shared)
    admin.call("DELETE", f"{organization}/groups/{groups['HR']}/members/{hr_id}")
    check("leaving the group removes access", refused(lambda: hr.call("GET", f"/documents/{shared}"), 404))
    admin.call("POST", f"{organization}/groups/{groups['HR']}/members", {"user_id": hr_id})

    events = auditor.call("GET", f"{organization}/audit-events?limit=200")["items"]
    seen = {event["action"] for event in events}
    expected = {"document.upload", "permission.grant", "permission.revoke", "group.member_remove"}
    expected |= {"query.ask", "query.answer", "query.abstain"} if model else set()
    check("audit journal lists the actions", expected <= seen, expected - seen)
    check("audit journal holds no document text", code_word not in str(events) and "storage code" not in str(events))
    check(
        "ordinary members cannot read the journal",
        refused(lambda: sales.call("GET", organization + "/audit-events"), 403, 404),
    )
    code, body, _ = auditor.raw("GET", f"{organization}/audit-events.csv")
    rows = list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))
    check(
        "CSV export parses and has no formula cells",
        code == 200 and len(rows) > 1 and not any(cell[:1] in ("=", "+", "-", "@") for row in rows for cell in row),
        code,
    )

    sales.call("DELETE", f"/documents/{shared}")
    check("deleted document is gone", refused(lambda: sales.call("GET", f"/documents/{shared}"), 404))
    if model:
        check("answers quoting a deleted document are gone", code_word not in str(past()))

    # Isolation of the deployment itself.
    probe = subprocess.run(
        [
            *COMPOSE,
            "exec",
            "-T",
            "ai-service",
            "python",
            "-c",
            "import socket\ntry:\n socket.create_connection(('1.1.1.1', 443), 4)\nexcept OSError: print('blocked')",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    check("AI service container has no internet route", "blocked" in probe.stdout, probe.stdout + probe.stderr)
    ports = subprocess.run(
        [*COMPOSE, "ps", "--format", "{{.Service}} {{.Ports}}"], capture_output=True, text=True
    ).stdout
    published = [line for line in ports.splitlines() if "->" in line]
    check(
        "only the web container publishes a port, on loopback",
        len(published) == 1 and published[0].startswith("web 127.0.0.1:"),
        published,
    )

    failed = [name for name, passed in results if not passed]
    print(
        f"\n{len(results) - len(failed)} of {len(results)} checks passed in {time.monotonic() - started:.0f} s"
        + ("" if model else " (model checks not run)")
    )
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8088")
    parser.add_argument("--no-model", action="store_true")
    options = parser.parse_args()
    started = time.monotonic()
    raise SystemExit(main(options.base_url, not options.no_model))
