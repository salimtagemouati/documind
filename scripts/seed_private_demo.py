"""Create the fictional organization used by the private demonstration. Safe to run again.

People, companies and documents are invented. Random passwords are written to
deploy/private-demo.json, which is git-ignored and readable by its owner only.
"""

import argparse
import json
import os
import secrets
import time
from pathlib import Path

from private_client import ApiError, Client, make_pdf

ROOT = Path(__file__).resolve().parents[1]
ACCOUNTS = ROOT / "deploy" / "private-demo.json"
ORGANIZATION = "Atelier Meridian"
PEOPLE = {
    "admin": ("claire.admin@meridian.example.com", "Claire Fontanel", "owner", []),
    "hr": ("hugo.hr@meridian.example.com", "Hugo Marchetti", "member", ["Everyone", "HR"]),
    "sales": ("sana.sales@meridian.example.com", "Sana Whitlock", "member", ["Everyone", "Sales"]),
    "auditor": ("aud.review@meridian.example.com", "Aude Kessler", "auditor", []),
}
# name: (uploader, groups that may query it, pages)
DOCUMENTS = {
    "norvane-supply-contract.pdf": ("sales", ["Sales"], [
        ["Supply contract NV-2026-118", "This contract is between Norvane Instruments Ltd (the Supplier) and Atelier "
         "Meridian (the Customer). It was signed on 14 January 2026.",
         "The Supplier will deliver 40 calibrated measuring benches, model NB-12, to the Customer's workshop in Lyon."],
        ["Price and payment", "The total price is EUR 86,400.00 excluding VAT. Invoices are payable within 45 days of "
         "receipt.", "Late payments carry interest at 8% per year."],
        ["Warranty", "The warranty period is 24 months from the date of delivery. It covers parts, labour and return "
         "transport.", "The warranty does not cover damage caused by unapproved modifications.",
         "Claims must be sent in writing within 15 days of discovering the defect."],
        ["Termination", "Either party may end this contract with 90 days' written notice.",
         "This contract is governed by French law."],
    ]),
    "politique-salariale-2026.pdf": ("hr", ["HR"], [
        ["Politique salariale 2026", "Document confidentiel réservé au service des ressources humaines.",
         "L'enveloppe d'augmentation pour 2026 est fixée à 3,2 % de la masse salariale."],
        ["Primes et entretiens", "La prime d'intéressement est de 1 450 € par salarié présent toute l'année.",
         "Les entretiens annuels se terminent le 27 février 2026."],
    ]),
    "remote-work-policy.pdf": ("admin", ["Everyone"], [
        ["Remote work policy", "This policy applies to every employee of Atelier Meridian from 2 February 2026.",
         "Employees may work remotely up to 2 days per week with their manager's agreement."],
        ["Equipment", "The company provides a laptop and one external screen. Employees receive EUR 25 per month "
         "towards internet costs."],
    ]),
    "reglement-atelier.pdf": ("admin", ["Everyone"], [
        ["Règlement de l'atelier", "L'atelier est ouvert de 7 h 30 à 19 h 00, du lundi au vendredi.",
         "Les visiteurs se présentent à l'accueil et portent un badge."],
        ["Sécurité", "Les lunettes de protection sont obligatoires près des machines de découpe.",
         "Tout accident est déclaré au responsable dans un délai de 24 heures."],
    ]),
}


def accounts() -> dict:
    if ACCOUNTS.exists():
        return json.loads(ACCOUNTS.read_text())
    data = {key: {"email": person[0], "password": "Dm1-" + secrets.token_urlsafe(18)} for key, person in PEOPLE.items()}
    descriptor = os.open(ACCOUNTS, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as target:
        json.dump(data, target, indent=2)
    return data


def sign_in(base: str, key: str, credentials: dict) -> Client:
    try:
        return Client.login(base, **credentials[key])
    except ApiError as error:
        if error.status != 401:
            raise
    Client(base).call("POST", "/auth/register", {**credentials[key], "full_name": PEOPLE[key][1]})
    return Client.login(base, **credentials[key])


def wait_ready(client: Client, document_id: str, limit: int = 300) -> dict:
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        document = client.call("GET", f"/documents/{document_id}")
        if document["status"] in ("ready", "failed"):
            return document
        time.sleep(1)
    raise TimeoutError("Document processing did not finish in time")


def seed(base: str) -> dict:
    credentials = accounts()
    clients = {key: sign_in(base, key, credentials) for key in PEOPLE}
    admin = clients["admin"]
    organization = next((o for o in admin.call("GET", "/organizations") if o["name"] == ORGANIZATION), None)
    organization = organization or admin.call("POST", "/organizations", {"name": ORGANIZATION})
    root = f"/organizations/{organization['id']}"
    members = {m["email"]: m["user_id"] for m in admin.call("GET", root + "/members")}
    for email, _, role, _ in PEOPLE.values():
        if email not in members:
            admin.call("POST", root + "/members", {"email": email, "role": role})
    members = {m["email"]: m["user_id"] for m in admin.call("GET", root + "/members")}
    groups = {g["name"]: g["id"] for g in admin.call("GET", root + "/groups")}
    for name in ("Everyone", "HR", "Sales"):
        if name not in groups:
            groups[name] = admin.call("POST", root + "/groups", {"name": name})["id"]
        present = {m["user_id"] for m in admin.call("GET", f"{root}/groups/{groups[name]}/members")}
        for email, _, _, wanted in PEOPLE.values():
            if name in wanted and members[email] not in present:
                admin.call("POST", f"{root}/groups/{groups[name]}/members", {"user_id": members[email]})
    documents = {}
    for name, (owner, shared_with, pages) in DOCUMENTS.items():
        client = clients[owner]
        existing = next((d for d in client.call("GET", "/documents/?page_size=100")["items"]
                         if d["original_filename"] == name), None)
        document_id = (existing or client.upload(name, make_pdf(pages), organization["id"]))["id"]
        document = wait_ready(client, document_id)
        if document["status"] != "ready":
            raise RuntimeError(f"{name}: {document.get('error_message')}")
        held = {(g["grantee_id"], g["permission"])
                for g in client.call("GET", f"/documents/{document_id}/permissions")["grants"]}
        for group in shared_with:
            if (groups[group], "query") not in held:
                client.call("POST", f"/documents/{document_id}/permissions",
                            {"grantee_type": "group", "grantee_id": groups[group], "permissions": ["query"]})
        documents[name] = document_id
    return {"organization": organization["id"], "members": members, "groups": groups, "documents": documents,
            "clients": clients}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8088")
    result = seed(parser.parse_args().base_url)
    print(f"{ORGANIZATION}: {len(result['members'])} people, {len(result['groups'])} groups, "
          f"{len(result['documents'])} documents ready. Sign-in details: {ACCOUNTS}")
