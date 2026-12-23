"""Rate limits (F9a): auth, writes and the assistant each answer 429 past their limit, with
Retry-After, and let requests through again once it has passed.

Limits are set low per test through settings; the per-minute window runs on a clock the
test moves (app/services/rate_limit.py reads time.monotonic).
"""

import uuid
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import rate_limit
from tests.assistant_recorded import recorded_assistant
from tests.conftest import requires_db, rolled_back_session
from tests.integration.api import api_client, auth, seed_films

pytestmark = [requires_db, pytest.mark.asyncio(loop_scope="module")]

FILM = 9_400_001
OTHER = 9_400_002


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    tick = Clock()
    monkeypatch.setattr(rate_limit.time, "monotonic", tick)
    return tick


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def seeded(migrated_test_db: None) -> AsyncIterator[AsyncSession]:
    async with rolled_back_session() as session:
        await seed_films(session, {FILM: [60.0] * 14, OTHER: [40.0] * 14})
        yield session


def _wait(response) -> int:  # type: ignore[no-untyped-def]
    assert response.status_code == 429, response.text
    return int(response.headers["Retry-After"])


async def test_bad_tokens_from_one_address_are_slowed(seeded: AsyncSession, clock: Clock) -> None:
    forged = auth(uuid.uuid4(), forged=True)
    async with api_client(seeded, settings={"failed_auth_per_minute_per_ip": 3}) as client:
        for _ in range(3):
            assert (await client.get("/me", headers=forged)).status_code == 401
        assert (await client.get("/me")).status_code == 429  # a missing token counts too
        # past the limit even a valid token waits: guessing stays slow
        blocked = await client.get("/me", headers=auth(uuid.uuid4()))
        assert 1 <= _wait(blocked) <= 60
        assert blocked.json() == {"detail": "Too many sign-in failures, try again later"}

        clock.now += 61
        assert (await client.get("/me", headers=auth(uuid.uuid4()))).status_code == 200


async def test_good_tokens_are_not_counted_as_failures(seeded: AsyncSession, clock: Clock) -> None:
    me = auth(uuid.uuid4())
    async with api_client(seeded, settings={"failed_auth_per_minute_per_ip": 2}) as client:
        for _ in range(5):
            assert (await client.get("/me", headers=me)).status_code == 200


async def test_writes_past_the_limit_wait(seeded: AsyncSession, clock: Clock) -> None:
    me, other = auth(uuid.uuid4()), auth(uuid.uuid4())
    async with api_client(seeded, settings={"write_requests_per_minute_per_user": 2}) as client:
        assert (
            await client.post("/ratings", json={"movie_id": FILM, "score": 8}, headers=me)
        ).status_code == 200
        assert (
            await client.post("/watchlist", json={"movie_id": OTHER}, headers=me)
        ).status_code == 200
        blocked = await client.delete(f"/ratings/{FILM}", headers=me)  # every write counts
        assert 1 <= _wait(blocked) <= 60
        assert blocked.json() == {"detail": "Too many changes, try again later"}

        assert (await client.get("/ratings", headers=me)).status_code == 200  # reads do not
        rating = {"movie_id": FILM, "score": 7}
        assert (await client.post("/ratings", json=rating, headers=other)).status_code == 200

        clock.now += 30
        assert _wait(await client.delete(f"/ratings/{FILM}", headers=me)) <= 30
        clock.now += 31
        assert (await client.delete(f"/ratings/{FILM}", headers=me)).status_code in (200, 204)


async def test_the_assistant_past_its_daily_cap_says_when_it_resets(
    seeded: AsyncSession, clock: Clock
) -> None:
    """The assistant's own limit is per UTC day, kept in the database (FR-8)."""
    me = auth(uuid.uuid4())
    assistant, _ = recorded_assistant("plain_answer")
    settings = {"assistant_daily_calls_per_user": 1}
    async with api_client(seeded, assistant=assistant, settings=settings) as client:
        first = await client.post(
            "/assistant/chat", json={"message": "Something funny"}, headers=me
        )
        assert first.status_code == 200, first.text
        second = await client.post("/assistant/chat", json={"message": "Another"}, headers=me)
    assert 1 <= _wait(second) <= 24 * 3600
    assert second.json()["limit"] == 1
    assert "resets_at" in second.json()
