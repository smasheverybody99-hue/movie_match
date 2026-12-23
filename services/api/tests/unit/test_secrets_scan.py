"""No secret in any tracked file (F9a security; CLAUDE.md "Do not").

Every file `git ls-files` lists is read and matched against the shapes real keys have:
Google (Gemini) API keys, Anthropic keys, GitHub tokens, private keys, Supabase JWTs and
secret keys, a TMDB key written into a variable, and a database URL with a password on a
Supabase host. Keys live in `.env` only, which is gitignored.

The whole history was scanned once with the same patterns on 2026-12-23 (273 commits,
`git log -p --all`): no match (docs/STATUS.md). This test guards the tree from here on.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[4]

# Each pattern is assembled from parts, so this file does not match itself.
PATTERNS: dict[str, re.Pattern[str]] = {
    "Google API key": re.compile("AI" + r"za[0-9A-Za-z_-]{35}"),
    "Anthropic key": re.compile("sk-" + r"ant-[A-Za-z0-9_-]{20,}"),
    "GitHub token": re.compile(
        "gh" + r"[pousr]_[A-Za-z0-9]{36}|github" + r"_pat_[A-Za-z0-9_]{30,}"
    ),
    "private key": re.compile("-----BEGIN " + r"[A-Z ]*PRIVATE KEY-----"),
    "JWT (Supabase anon or service key)": re.compile(
        "ey" + r"J[A-Za-z0-9_-]{10,}\.ey" + r"J[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    ),
    "Supabase secret key": re.compile("sb_" + r"secret_[A-Za-z0-9_-]{20,}"),
    "TMDB key in a variable": re.compile(r"TMDB_API_KEY\s*[=:]\s*['\"]?[0-9a-f]{32}"),
    "database password on a Supabase host": re.compile(
        # not the placeholders .env.example and Supabase's own docs use
        r"postgres(?:ql)?(?:\+asyncpg)?://[^:/@\s]+:(?!PASSWORD@|\[YOUR-PASSWORD\]@|<)"
        r"[^@\s'\"]{6,}@[A-Za-z0-9.-]*"
        r"(?:supabase|pooler)"
    ),
}

BINARY = {".png", ".jpg", ".jpeg", ".ico", ".woff", ".woff2", ".ttf", ".jar", ".zip", ".pdf"}


def tracked_files() -> list[Path]:
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True
    ).stdout.decode("utf-8")
    return [REPO / name for name in out.split("\0") if name]


def scan(text: str) -> list[str]:
    return [name for name, pattern in PATTERNS.items() if pattern.search(text)]


def test_no_tracked_file_holds_a_secret() -> None:
    found = []
    files = tracked_files()
    assert len(files) > 100  # the repository, not an empty checkout
    for path in files:
        if path.suffix.lower() in BINARY or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        found += [f"{path.relative_to(REPO)}: {kind}" for kind in scan(text)]
    assert found == [], "secret-shaped strings in tracked files:\n" + "\n".join(found)


@pytest.mark.parametrize(
    ("sample", "kind"),
    [
        ("GEMINI_API_KEY=" + "AI" + "za" + "S" * 35, "Google API key"),
        ("ANTHROPIC_API_KEY=" + "sk-" + "ant-" + "a1" * 15, "Anthropic key"),
        ("token " + "gh" + "p_" + "A" * 36, "GitHub token"),
        ("-----BEGIN " + "RSA PRIVATE KEY-----", "private key"),
        (
            "anon=" + "ey" + "J" + "a" * 20 + ".ey" + "J" + "b" * 20 + "." + "c" * 20,
            "JWT (Supabase anon or service key)",
        ),
        ("key=" + "sb_" + "secret_" + "x" * 30, "Supabase secret key"),
        ("TMDB_API_KEY=" + "0123456789abcdef" * 2, "TMDB key in a variable"),
        (
            "DATABASE_URL=postgresql+asyncpg://postgres.ref:"
            + "hunter22"
            + "@aws-0.pooler.supabase.com/postgres",
            "database password on a Supabase host",
        ),
    ],
)
def test_each_pattern_catches_its_kind(sample: str, kind: str) -> None:
    assert kind in scan(sample)


def test_placeholders_and_the_ci_database_pass() -> None:
    """What the repo legitimately holds: empty variables and the runner's own database."""
    assert scan("GEMINI_API_KEY=\nTMDB_API_KEY=<your key>\n") == []
    assert scan("postgresql+asyncpg://postgres:postgres@localhost:5432/postgres") == []
    assert (
        scan("postgresql+asyncpg://postgres.REF:PASSWORD@aws-0-REGION.pooler.supabase.com/postgres")
        == []
    )
    assert scan("sha256 8e7b30f73a4020692ccca9c88bafe5dcb6f8a62a4c6bc55cd9ba82bb2cd95f6c") == []
