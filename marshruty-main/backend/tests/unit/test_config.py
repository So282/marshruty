import pytest
from pydantic import ValidationError

from app.core.config import Settings

STRONG = "x" * 40
PG_URL = "postgresql+asyncpg://user:pass@localhost:5432/marshruty"
REDIS_URL = "redis://localhost:6379/0"


def make(**kwargs) -> Settings:
    return Settings(_env_file=None, **kwargs)


def production(**kwargs) -> Settings:
    kwargs.setdefault("environment", "production")
    kwargs.setdefault("database_url", PG_URL)
    kwargs.setdefault("redis_url", REDIS_URL)
    return make(**kwargs)


def test_dev_defaults_are_zero_infrastructure():
    s = make(environment="dev")
    assert s.is_sqlite is True
    assert s.database_url.startswith("sqlite+aiosqlite:///")
    assert s.redis_url == "memory://"
    assert s.docs_enabled is True


def test_docs_are_exposed_in_dev_and_test_only():
    assert make(environment="dev").docs_enabled is True
    assert make(environment="test").docs_enabled is True
    for env in ("staging", "production"):
        assert production(environment=env, jwt_secret=STRONG).docs_enabled is False


def test_production_rejects_default_or_short_secret():
    with pytest.raises(ValidationError):
        production(jwt_secret="dev-insecure-secret-change-me-0123456789abcdef")
    with pytest.raises(ValidationError):
        production(jwt_secret="short")


def test_production_rejects_wildcard_cors():
    with pytest.raises(ValidationError):
        production(jwt_secret=STRONG, cors_origins="*")


def test_production_rejects_weak_bootstrap_password():
    with pytest.raises(ValidationError):
        production(jwt_secret=STRONG, bootstrap_admin_password="short")


def test_production_rejects_sqlite():
    with pytest.raises(ValidationError):
        make(environment="production", jwt_secret=STRONG, redis_url=REDIS_URL)
    assert production(jwt_secret=STRONG).is_sqlite is False


def test_production_rejects_the_in_process_cache():
    with pytest.raises(ValidationError):
        make(
            environment="production",
            database_url=PG_URL,
            jwt_secret=STRONG,
            redis_url="memory://",
        )


def test_cors_origin_list_parsing():
    s = make(cors_origins=" https://a.example.com, https://b.example.com ,,")
    assert s.cors_origin_list == ["https://a.example.com", "https://b.example.com"]
    assert make().cors_origin_list == []


def test_production_accepts_strong_config():
    s = production(jwt_secret=STRONG, cors_origins="https://app.example.com")
    assert s.is_production_like
    assert s.docs_enabled is False
