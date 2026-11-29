"""Test configuration.

The suite is fully offline and infrastructure-free:

* SQLite (``sqlite+aiosqlite``) is created per application via
  :func:`app.db.session.ensure_schema` (the lifespan does it automatically);
* ``REDIS_URL=memory://`` selects :class:`app.core.kv.MemoryKV`;
* the routing engine and the external OSM providers are replaced with the
  deterministic fakes from :mod:`tests.helpers`.
"""

import itertools
import os
import shutil
import tempfile
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

# --- environment must be prepared BEFORE the application is imported ---------
_SESSION_TMP = Path(tempfile.mkdtemp(prefix="marshruty-tests-"))

os.environ.update(
    {
        "ENVIRONMENT": "test",
        "CONFIGURE_LOGGING": "false",
        "DATABASE_URL": f"sqlite+aiosqlite:///{(_SESSION_TMP / 'default.db').as_posix()}",
        "REDIS_URL": "memory://",
        "JWT_SECRET": "test-secret-test-secret-test-secret-0123456789",
        "BCRYPT_ROUNDS": "4",
        # no background workers / caches unless a test opts in
        "VIEWS_FLUSH_INTERVAL_SECONDS": "0",
        "LIST_CACHE_TTL_SECONDS": "0",
        "ROUTE_CACHE_TTL_SECONDS": "3600",
        "UPLOAD_DIR": str(_SESSION_TMP / "uploads"),
        # generous defaults: individual tests opt into tighter limits
        "RATE_LIMIT_GLOBAL_PER_MINUTE": "10000",
        "RATE_LIMIT_AUTH_PER_MINUTE": "10000",
        "RATE_LIMIT_EXPENSIVE_PER_MINUTE": "10000",
        # never touch the real Nominatim/Overpass even if a stub is forgotten
        "EXTERNAL_SERVICES_ENABLED": "false",
    }
)

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402

from app.core.config import Settings, get_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.helpers import Actor, FakeExternal, FakeRouter, make_actor  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture
def case_dir() -> Iterator[Path]:
    """Per-test scratch directory (avoids pytest's shared ``tmp_path`` root)."""
    path = Path(tempfile.mkdtemp(prefix="marshruty-case-"))
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


@pytest.fixture
def settings(case_dir: Path) -> Settings:
    """Base settings for one test; the database is overridden per application."""
    return get_settings().model_copy(
        update={"upload_dir": str(case_dir / "uploads")},
    )


@pytest.fixture
def fake_router() -> FakeRouter:
    return FakeRouter()


@pytest.fixture
def fake_external() -> FakeExternal:
    return FakeExternal()


def sqlite_url(case_dir: Path, index: int) -> str:
    return f"sqlite+aiosqlite:///{(case_dir / f'app{index}.db').as_posix()}"


@pytest_asyncio.fixture
async def app_factory(
    settings: Settings, fake_router: FakeRouter, fake_external: FakeExternal, case_dir: Path
) -> AsyncIterator[Callable[..., Any]]:
    """Build an app with a live lifespan and deterministic routing/geo fakes.

    Every call gets a private SQLite database, so tests never share state.
    """
    stack = AsyncExitStack()
    counter = itertools.count()

    async def factory(**overrides: Any) -> Any:
        database_url = overrides.pop("database_url", None) or sqlite_url(case_dir, next(counter))
        app_settings = settings.model_copy(update={"database_url": database_url, **overrides})
        application = create_app(app_settings)
        await stack.enter_async_context(application.router.lifespan_context(application))
        application.state.router = fake_router
        application.state.external = fake_external
        return application

    try:
        yield factory
    finally:
        await stack.aclose()


@pytest_asyncio.fixture
async def app(app_factory) -> Any:
    return await app_factory()


def make_client(application) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=application, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest_asyncio.fixture
async def client(app) -> AsyncIterator[httpx.AsyncClient]:
    async with make_client(app) as c:
        yield c


@pytest_asyncio.fixture
async def alice(app, client) -> Actor:
    return await make_actor(app, client, "alice")


@pytest_asyncio.fixture
async def bob(app, client) -> Actor:
    return await make_actor(app, client, "bob")


@pytest_asyncio.fixture
async def manager(app, client) -> Actor:
    return await make_actor(app, client, "manny", role="manager")


@pytest_asyncio.fixture
async def admin(app, client) -> Actor:
    return await make_actor(app, client, "root", role="admin")
