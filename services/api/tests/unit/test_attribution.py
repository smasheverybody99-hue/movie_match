"""TMDB attribution (F9a, docs/legal.md §1): the exact notice and TMDB's own logo, unmodified.

The About section is drawn by the clients, so this test reads what they ship: the English
dictionaries of the web and the Android app, the web's About component, and the logo file.
It fails if the sentence is altered by one character or the logo file is edited.
"""

import hashlib
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
WEB = REPO / "apps" / "web"

# TMDB's required notice, word for word (themoviedb.org API terms, "Attribution").
NOTICE = "This product uses the TMDB API but is not endorsed or certified by TMDB."
# TMDB's "blue short" logo (themoviedb.org/about/logos-attribution, downloaded 2026-12-23).
# TMDB names the file by its SHA-256, so the hash below is also the name it is served under:
# .../logos/v2/blue_short-8e7b30f7....svg
LOGO_PATH = "/tmdb-logo-blue-short.svg"
LOGO_SHA256 = "8e7b30f73a4020692ccca9c88bafe5dcb6f8a62a4c6bc55cd9ba82bb2cd95f6c"


def test_the_web_notice_is_word_for_word() -> None:
    en = (WEB / "src" / "i18n" / "en.ts").read_text(encoding="utf-8")
    assert f'"profile.tmdb": "{NOTICE}",' in en


def test_the_android_notice_is_word_for_word() -> None:
    messages = REPO / "apps" / "mobile" / "lib" / "i18n" / "messages.g.dart"
    assert f"'profile.tmdb': '{NOTICE}'," in messages.read_text(encoding="utf-8")


def test_the_logo_is_tmdbs_file_unmodified() -> None:
    logo = WEB / "public" / LOGO_PATH.lstrip("/")
    assert hashlib.sha256(logo.read_bytes()).hexdigest() == LOGO_SHA256


def test_the_web_about_section_shows_the_logo_and_the_notice() -> None:
    profile = (WEB / "src" / "pages" / "Profile.tsx").read_text(encoding="utf-8")
    assert f'export const TMDB_LOGO = "{LOGO_PATH}";' in profile
    about = profile[profile.index("export function About()") :]
    about = about[: about.index("\n}\n")]
    assert re.search(r"<img[^>]*src=\{TMDB_LOGO\}[^>]*alt=\"TMDB\"", about), about
    assert 't("profile.tmdb")' in about
    assert 'href="https://www.themoviedb.org/"' in about
