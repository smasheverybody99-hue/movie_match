"""The AI-free switches (TZ 1.38): with them off, the provider is never even built.

ASSISTANT_ENABLED=false and EXPLANATIONS_GENERATE=false are how the web launch runs without a
Gemini call from any request. The dependency that hands a router the provider's model is the
only door to it (app/deps.py), so these tests watch that door; the integration test
`test_no_provider_call.py` walks every endpoint through it.
"""

import pytest

from app import deps
from app.config import Settings


class Reached(AssertionError):
    pass


@pytest.fixture
def provider_trap(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replace the provider factory with one that records the call and fails."""
    calls: list[str] = []

    def trapped(settings: Settings) -> object:
        calls.append(settings.llm_provider)
        raise Reached("a request reached the AI provider")

    monkeypatch.setattr(deps, "get_provider", trapped)
    return calls


def settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, gemini_api_key="fake-key-not-used", **overrides)  # type: ignore[arg-type]


def test_the_switches_are_on_by_default() -> None:
    """The alpha runs with both on; only the launch turns them off."""
    s = Settings(_env_file=None)
    assert s.assistant_enabled is True
    assert s.explanations_generate is True


def test_assistant_off_builds_no_assistant(provider_trap: list[str]) -> None:
    assert deps.get_assistant(settings(assistant_enabled=False)) is None
    assert provider_trap == []


def test_explanations_off_builds_no_explainer(provider_trap: list[str]) -> None:
    assert deps.get_explainer(settings(explanations_generate=False)) is None
    assert provider_trap == []


def test_the_trap_springs_while_they_are_on(provider_trap: list[str]) -> None:
    """Proof that the two tests above would fail if the switch were ignored."""
    with pytest.raises(Reached):
        deps.get_assistant(settings())
    with pytest.raises(Reached):
        deps.get_explainer(settings())
    assert len(provider_trap) == 2


def test_each_switch_is_its_own(provider_trap: list[str]) -> None:
    """Turning one off leaves the other alone."""
    with pytest.raises(Reached):
        deps.get_explainer(settings(assistant_enabled=False))
    with pytest.raises(Reached):
        deps.get_assistant(settings(explanations_generate=False))
