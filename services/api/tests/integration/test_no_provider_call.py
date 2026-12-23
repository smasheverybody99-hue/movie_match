"""The AI-free launch (TZ 1.38): with both switches off, no endpoint reaches the provider.

ASSISTANT_ENABLED=false and EXPLANATIONS_GENERATE=false. The provider factory behind
`get_assistant` / `get_explainer` (app/deps.py) is replaced by one that fails the request,
and every operation in the OpenAPI schema is called with a valid token: if any of them
reached Gemini, this test would fail. A control run with the switches on shows the trap
does spring.
"""

import uuid
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app import deps
from app.config import Settings
from tests.conftest import requires_db, rolled_back_session
from tests.integration.api import api_client, auth, seed_films
from tests.integration.test_auth import FILM, OPTIONAL, PROTECTED

pytestmark = [requires_db, pytest.mark.asyncio(loop_scope="module")]

OFF = {"assistant_enabled": False, "explanations_generate": False}

# Operations without a token at all.
PUBLIC = [("GET", "/health", None), ("GET", "/health/db", None), ("GET", "/movies", None)]
EVERY = [*PUBLIC, *((m, p, None) for m, p in OPTIONAL), *PROTECTED]


class Reached(AssertionError):
    pass


@pytest.fixture
def provider_trap(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def trapped(settings: Settings) -> object:
        calls.append(settings.llm_provider)
        raise Reached("a request reached the AI provider")

    monkeypatch.setattr(deps, "get_provider", trapped)
    return calls


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def seeded(migrated_test_db: None) -> AsyncIterator[AsyncSession]:
    async with rolled_back_session() as session:
        await seed_films(session, {FILM: [60.0] * 14})
        yield session


def test_every_operation_is_walked() -> None:
    """A new endpoint must join this walk, or the test fails."""
    from app.main import app

    schema = {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    }
    walked = {(m, p.replace(str(FILM), "{movie_id}")) for m, p, _ in EVERY}
    assert schema <= walked, schema - walked


@pytest.mark.parametrize(("method", "path", "body"), EVERY, ids=[f"{m} {p}" for m, p, _ in EVERY])
async def test_no_endpoint_reaches_the_provider(
    seeded: AsyncSession,
    provider_trap: list[str],
    method: str,
    path: str,
    body: dict | None,
) -> None:
    me = auth(uuid.uuid4())
    async with api_client(seeded, settings=OFF, provider_deps=True) as client:
        if method != "GET":  # rows for the DELETE and /watched routes to act on
            await client.post("/ratings", json={"movie_id": FILM, "score": 8}, headers=me)
            await client.post("/watchlist", json={"movie_id": FILM}, headers=me)
            await client.post("/dismissals", json={"movie_id": FILM}, headers=me)
        response = await client.request(method, path, json=body, headers=me)
    assert provider_trap == []
    assert response.status_code < 500 or path == "/assistant/chat", response.text


async def test_the_assistant_endpoint_refuses(
    seeded: AsyncSession, provider_trap: list[str]
) -> None:
    async with api_client(seeded, settings=OFF, provider_deps=True) as client:
        response = await client.post(
            "/assistant/chat", json={"message": "Something funny"}, headers=auth(uuid.uuid4())
        )
    assert response.status_code == 503
    assert response.json() == {"detail": "The assistant is turned off"}


async def test_me_says_the_assistant_is_off(seeded: AsyncSession, provider_trap: list[str]) -> None:
    async with api_client(seeded, settings=OFF, provider_deps=True) as client:
        response = await client.get("/me", headers=auth(uuid.uuid4()))
    assert response.status_code == 200
    assert response.json()["assistant_enabled"] is False


async def test_an_uncached_explanation_falls_back_to_the_template(
    seeded: AsyncSession, provider_trap: list[str]
) -> None:
    """`no_generator`: the client shows its template sentence from `named_traits`."""
    async with api_client(seeded, settings=OFF, provider_deps=True) as client:
        response = await client.get(
            f"/recommendations/{FILM}/explanation?lang=en", headers=auth(uuid.uuid4())
        )
    assert response.status_code == 200, response.text
    assert response.json()["text"] is None
    assert response.json()["reason"] == "no_generator"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", f"/recommendations/{FILM}/explanation?lang=en", None),
        ("POST", "/assistant/chat", {"message": "Something funny"}),
    ],
)
async def test_with_the_switches_on_the_trap_springs(
    seeded: AsyncSession,
    provider_trap: list[str],
    method: str,
    path: str,
    body: dict | None,
) -> None:
    """Control: the walk above would catch a request that reached the provider."""
    async with api_client(seeded, provider_deps=True) as client:
        with pytest.raises(Reached):
            await client.request(method, path, json=body, headers=auth(uuid.uuid4()))
    assert provider_trap == ["gemini"]
