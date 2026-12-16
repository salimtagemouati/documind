import importlib.util
from pathlib import Path
from unittest.mock import patch


def test_demo_deploy_uses_only_public_command_line_settings():
    path = Path(__file__).parents[2] / "scripts/build_vercel_demo.py"
    spec = importlib.util.spec_from_file_location("demo_bundle", path)
    bundle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bundle)
    with patch.object(bundle.subprocess, "run") as run:
        bundle.deploy()
    assert run.call_count == 2
    for call in run.call_args_list:
        assert all("SECRET_KEY" not in arg for arg in call.args[0])
    assert "LLM_MODEL=local/excerpts" in run.call_args.args[0]
