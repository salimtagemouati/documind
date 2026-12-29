"""Create deploy/private.env with random secrets, or add the ones an older file lacks.

Existing values are never changed. Standard library and the `openssl` command only, because this
runs before anything is installed.
"""

import os
import secrets
import subprocess
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / "deploy" / "private.env"
SECRETS = ("INTERNAL_SERVICE_KEY", "POSTGRES_OWNER_PASSWORD", "POSTGRES_AI_PASSWORD",
           "POSTGRES_SYSTEM_PASSWORD", "POSTGRES_API_PASSWORD")
KEY_PAIR = ("JWT_PRIVATE_KEY", "JWT_PUBLIC_KEY")


def _openssl(*arguments: str, given: str = "") -> str:
    try:
        return subprocess.run(["openssl", *arguments], input=given, capture_output=True, text=True, check=True).stdout
    except FileNotFoundError:
        raise SystemExit("openssl was not found. Install it, then run this again.") from None
    except subprocess.CalledProcessError:
        raise SystemExit("openssl could not create a P-256 key.") from None


def _one_line(pem: str) -> str:
    return "".join(line for line in pem.splitlines() if not line.startswith("-----"))


def key_pair() -> dict[str, str]:
    """The key passes through pipes, never through a file or the command line."""
    created = _openssl("genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256",
                       "-pkeyopt", "ec_param_enc:named_curve")  # LibreSSL on macOS needs the second option.
    private = _openssl("pkcs8", "-topk8", "-nocrypt", given=created)
    return dict(zip(KEY_PAIR, (_one_line(private), _one_line(_openssl("pkey", "-pubout", given=private)))))


def upgrade(target: Path) -> int:
    text = target.read_text()
    values = dict(line.split("=", 1) for line in text.splitlines() if "=" in line and not line.startswith("#"))
    missing = [name for name in SECRETS if not values.get(name)]
    if missing:
        # New database passwords would not match the ones in the existing volume.
        print(f"{target} is missing {', '.join(missing)}. See deploy/private.env.example.", file=sys.stderr)
        return 1
    present = [name for name in KEY_PAIR if values.get(name)]
    if len(present) == 1:
        print(f"{target} has {present[0]} without its other half. Remove it to create a new pair.", file=sys.stderr)
        return 1
    if not present:
        lines = "".join(f"{name}={value}\n" for name, value in key_pair().items())
        with target.open("a") as file:
            file.write(("" if text.endswith("\n") else "\n") + "\n# Signs user tokens. Added by an upgrade.\n" + lines)
        print(f"Added a token signing key to {target}. Everyone has to sign in again once.")
    return 0


def main(target: Path = TARGET) -> int:
    if target.exists():
        return upgrade(target)
    template = (TARGET.parent / "private.env.example").read_text()
    for name, value in {**{name: secrets.token_hex(32) for name in SECRETS}, **key_pair()}.items():
        template = template.replace(f"{name}=\n", f"{name}={value}\n")
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as file:
        file.write(template)
    print(f"Created {target} with new random secrets. Back it up with the database; it is git-ignored.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
