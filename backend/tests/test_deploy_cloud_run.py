import importlib.util
from pathlib import Path


def _load_deploy_module():
    script_path = Path(__file__).parents[2] / "scripts" / "deploy_cloud_run.py"
    spec = importlib.util.spec_from_file_location("deploy_cloud_run", script_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cloud_run_validation_rejects_template_and_local_values():
    deploy = _load_deploy_module()
    values = {
        "SECRET_KEY": "REPLACE_ME",
        "SUPABASE_URL": "https://your-project.example.invalid",
        "SUPABASE_ANON_KEY": "REPLACE_ME",
        "SUPABASE_SERVICE_KEY": "REPLACE_ME",
        "DATABASE_URL": "sqlite+aiosqlite:///./dev.db",
        "GOOGLE_API_KEY": "REPLACE_ME",
        "ALLOWED_ORIGINS": "http://localhost:5173",
        "FRONTEND_URL": "http://127.0.0.1:4173",
        "REDIS_URL": "redis://localhost:6379",
    }

    invalid = deploy.invalid_configuration_keys(values)

    assert invalid == sorted(values)


def test_cloud_run_validation_accepts_production_shaped_values():
    deploy = _load_deploy_module()
    values = {
        "SECRET_KEY": "a-production-signing-secret-value",
        "SUPABASE_URL": "https://project.supabase.co",
        "SUPABASE_ANON_KEY": "anon-value",
        "SUPABASE_SERVICE_KEY": "service-value",
        "DATABASE_URL": "postgresql+asyncpg://user:password@db.pooler.supabase.com:5432/postgres",
        "GOOGLE_API_KEY": "provider-value",
        "ALLOWED_ORIGINS": "https://app.documind.dev",
        "FRONTEND_URL": "https://app.documind.dev",
        "REDIS_URL": "rediss://cache.internal.net:6379/0",
    }

    assert deploy.invalid_configuration_keys(values) == []


def test_cloud_run_validation_rejects_database_template_host():
    deploy = _load_deploy_module()
    values = {
        "SECRET_KEY": "a-production-signing-secret-value",
        "SUPABASE_URL": "https://project.supabase.co",
        "SUPABASE_ANON_KEY": "anon-value",
        "SUPABASE_SERVICE_KEY": "service-value",
        "DATABASE_URL": "postgresql+asyncpg://user:password@host:5432/postgres",
        "GOOGLE_API_KEY": "provider-value",
        "ALLOWED_ORIGINS": "https://app.documind.dev",
        "FRONTEND_URL": "https://app.documind.dev",
        "REDIS_URL": "rediss://cache.internal.net:6379/0",
    }

    assert deploy.invalid_configuration_keys(values) == ["DATABASE_URL"]


def test_deployment_preserves_tested_models_and_disables_debug():
    deploy = _load_deploy_module()
    environment = deploy.build_environment({"LLM_MODEL": "gemini/test-model", "ENABLE_RERANKING": "false", "DEBUG": "true"})
    assert environment["LLM_MODEL"] == "gemini/test-model"
    assert environment["ENABLE_RERANKING"] == "false"
    assert environment["DEBUG"] == "false"
    assert environment["STORAGE_BACKEND"] == "supabase"


def test_deployment_rejects_local_storage_and_invalid_origins():
    deploy = _load_deploy_module()
    invalid = deploy.invalid_configuration_keys({"STORAGE_BACKEND": "local", "ALLOWED_ORIGINS": '["https://app.example.com", "http://localhost:5173"]'})
    assert "STORAGE_BACKEND" in invalid
    assert "ALLOWED_ORIGINS" in invalid


def test_production_config_rejects_unusable_hosts_and_cors_mismatch():
    deploy = _load_deploy_module()
    assert deploy.ENV_FILE.name == ".env.production"
    invalid = deploy.invalid_configuration_keys({
        "FRONTEND_URL": "https://app.documind.dev",
        "ALLOWED_ORIGINS": "https://other.documind.dev",
        "REDIS_URL": "rediss:///0",
        "DATABASE_URL": "postgresql+asyncpg://localhost/postgres",
        "SUPABASE_URL": "https://[bad",
    })
    assert {"ALLOWED_ORIGINS", "REDIS_URL", "DATABASE_URL", "SUPABASE_URL"} <= set(invalid)
    assert "FRONTEND_URL" not in invalid
