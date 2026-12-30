"""scripts/private_env.py creates secrets once and upgrades older files without changing them."""
import importlib.util
import stat
from pathlib import Path

import pytest

from app.core.signing_key import public_key_text

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "private_env.py"
spec = importlib.util.spec_from_file_location("private_env", SCRIPT)
private_env = importlib.util.module_from_spec(spec)
spec.loader.exec_module(private_env)


def values(path):
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line and line[0] != "#")


@pytest.fixture
def created(tmp_path):
    target = tmp_path / "private.env"
    assert private_env.main(target) == 0
    return target


def test_new_file_has_a_matching_pair_and_is_private(created):
    found = values(created)
    assert public_key_text(found["JWT_PRIVATE_KEY"]) == found["JWT_PUBLIC_KEY"]
    assert all(len(found[name]) == 64 for name in private_env.SECRETS)
    assert stat.S_IMODE(created.stat().st_mode) == 0o600
    before = created.read_bytes()
    assert private_env.main(created) == 0 and created.read_bytes() == before


def test_an_older_file_gains_a_pair_and_keeps_every_other_byte(created, capsys):
    old = "".join(line for line in created.read_text().splitlines(True) if not line.startswith("JWT_"))
    old = "SECRET_KEY=" + "a" * 64 + "\n" + old.rstrip("\n")
    created.write_text(old)
    capsys.readouterr()
    assert private_env.main(created) == 0
    assert created.read_text().startswith(old + "\n")
    found = values(created)
    assert public_key_text(found["JWT_PRIVATE_KEY"]) == found["JWT_PUBLIC_KEY"]
    assert stat.S_IMODE(created.stat().st_mode) == 0o600
    shown = capsys.readouterr()
    assert found["JWT_PRIVATE_KEY"] not in shown.out + shown.err


@pytest.mark.parametrize("name", ["JWT_PUBLIC_KEY", "JWT_PRIVATE_KEY", "POSTGRES_AI_PASSWORD"])
def test_a_damaged_file_is_reported_and_not_touched(created, name, capsys):
    created.write_text("".join(line for line in created.read_text().splitlines(True) if not line.startswith(name)))
    before = created.read_bytes()
    assert private_env.main(created) == 1 and created.read_bytes() == before
    assert name.split("_")[0] in capsys.readouterr().err
