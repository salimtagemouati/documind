"""Create deploy/private.env with random secrets. Keeps an existing file untouched."""

import os
import secrets
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / "deploy" / "private.env"
SECRETS = ("SECRET_KEY", "INTERNAL_SERVICE_KEY", "POSTGRES_OWNER_PASSWORD", "POSTGRES_AI_PASSWORD",
           "POSTGRES_SYSTEM_PASSWORD", "POSTGRES_API_PASSWORD")


def main() -> int:
    if TARGET.exists():
        text = TARGET.read_text()
        missing = [name for name in SECRETS if f"{name}=" not in text]
        if missing:
            print(f"{TARGET} is missing {', '.join(missing)}. See deploy/private.env.example.", file=sys.stderr)
            return 1
        return 0
    template = (TARGET.parent / "private.env.example").read_text()
    for name in SECRETS:
        template = template.replace(f"{name}=\n", f"{name}={secrets.token_hex(32)}\n")
    descriptor = os.open(TARGET, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as target:
        target.write(template)
    print(f"Created {TARGET} with new random secrets. Back it up with the database; it is git-ignored.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
