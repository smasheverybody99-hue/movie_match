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


def _from(address: str, headers: dict[str, str] | None = None) -> dict[str, str]:
    """Headers as they reach the app when Cloudflare saw the request come from `address`."""
    return {**(headers or {}), "CF-Connecting-IP": address}


async def test_bad_tokens_from_one_address_are_slowed(seeded: AsyncSession, clock: Clock) -> None:
    forged = _from("198.51.100.1", auth(uuid.uuid4(), forged=True))
    async with api_client(seeded, settings={"failed_auth_per_minute_per_ip": 3}) as client:
        for _ in range(3):
            assert (await client.get("/me", headers=forged)).status_code == 401
        blocked = await client.get("/me", headers=_from("198.51.100.1"))  # missing counts too
        assert 1 <= _wait(blocked) <= 60
        assert blocked.json() == {"detail": "Too many sign-in failures, try again later"}

        clock.now += 61
        assert (await client.get("/me", headers=forged)).status_code == 401


async def test_a_valid_token_passes_from_a_slowed_address(
    seeded: AsyncSession, clock: Clock
) -> None:
    """People behind one operator address: expired sessions do not lock out the others."""
    async with api_client(seeded, settings={"failed_auth_per_minute_per_ip": 1}) as client:
        anonymous = _from("198.51.100.1")
        assert (await client.get("/me", headers=anonymous)).status_code == 401
        _wait(await client.get("/me", headers=anonymous))
        signed_in = _from("198.51.100.1", auth(uuid.uuid4()))
        assert (await client.get("/me", headers=signed_in)).status_code == 200


async def test_two_addresses_are_counted_apart(seeded: AsyncSession, clock: Clock) -> None:
    async with api_client(seeded, settings={"failed_auth_per_minute_per_ip": 1}) as client:
        assert (await client.get("/me", headers=_from("198.51.100.1"))).status_code == 401
        _wait(await client.get("/me", headers=_from("198.51.100.1")))
        assert (await client.get("/me", headers=_from("198.51.100.2"))).status_code == 401


async def test_a_forged_address_does_not_escape_the_limit(
    seeded: AsyncSession, clock: Clock
) -> None:
    """A new made-up address on every request, the edge's own value after it. (Live,
    Cloudflare refuses a request that brings CF-Connecting-IP, before the app sees it.)"""

    def forged(n: int) -> list[tuple[str, str]]:
        fake = f"203.0.113.{n}"
        return [
            ("CF-Connecting-IP", fake),
            ("cf_connecting_ip", fake),
            ("X-Forwarded-For", fake),
            ("True-Client-IP", fake),
            ("CF-Connecting-IP", "198.51.100.1"),
        ]

    async with api_client(seeded, settings={"failed_auth_per_minute_per_ip": 2}) as client:
        for n in range(2):
            assert (await client.get("/me", headers=forged(n))).status_code == 401
        _wait(await client.get("/me", headers=forged(2)))


async def test_without_an_address_nobody_shares_a_count(seeded: AsyncSession, clock: Clock) -> None:
    async with api_client(seeded, settings={"failed_auth_per_minute_per_ip": 1}) as client:
        for _ in range(3):
            assert (await client.get("/me")).status_code == 401


async def test_good_tokens_are_not_counted_as_failures(seeded: AsyncSession, clock: Clock) -> None:
    me = _from("198.51.100.1", auth(uuid.uuid4()))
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
