"""Request dependencies: authentication, the explanation generator and the assistant."""

import uuid

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlalchemy.ext.asyncio import AsyncSession

from app import auth
from app.config import Settings, get_settings
from app.db import get_session
from app.providers import get_provider
from app.providers.base import Assistant, Explainer
from app.services import rate_limit
from app.services.users import ensure_user

_bearer = HTTPBearer(auto_error=False)


def get_jwks_client(settings: Settings = Depends(get_settings)) -> PyJWKClient | None:
    """The project's cached JWKS client; None when SUPABASE_PROJECT_URL is not set.
    Tests override this with a client that serves a test key set without the network."""
    if not settings.supabase_project_url:
        return None
    return auth.jwks_client(auth.jwks_url(settings.supabase_project_url))


WRITES = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def client_address(request: Request) -> str | None:
    """The caller's address, from the CF-Connecting-IP that Cloudflare sets; None without it.

    The API's onrender.com name resolves to Cloudflare, which answers 403 (error 1000) to a
    request that brings its own CF-Connecting-IP (both checked live, 2026-12-23), so a
    client cannot choose the value. If two ever arrive, the last is the edge's: a proxy appends.

    X-Forwarded-For is not used: Cloudflare appends to what the client sent. Neither is the
    peer address: it can be a proxy's, one for many people."""
    values = request.headers.getlist("cf-connecting-ip")
    return values[-1].split(",")[-1].strip() or None if values else None


def too_many(wait: int, detail: str) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS, detail, headers={"Retry-After": str(wait)}
    )


async def current_user_id(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
    jwks: PyJWKClient | None = Depends(get_jwks_client),
) -> uuid.UUID:
    """Verify the Supabase access token and return its subject (app/auth.py, ADR 0007).

    An address that sent too many missing or invalid tokens this minute gets 429 with
    Retry-After for the next ones. A valid token always passes: a mobile operator puts many
    people behind one address, and their expired sessions must not lock out the others.
    Without a known address nothing is counted, rather than everyone together.

    A signed-in user past the per-minute write limit gets 429 on a write
    (app/services/rate_limit.py)."""
    try:
        user_id = await _verified_subject(creds, settings, jwks)
    except HTTPException as exc:
        address = client_address(request)
        if exc.status_code == status.HTTP_401_UNAUTHORIZED and address is not None:
            wait = rate_limit.take("auth", address, settings.failed_auth_per_minute_per_ip)
            if wait is not None:
                raise too_many(wait, "Too many sign-in failures, try again later") from exc
        raise
    if request.method in WRITES:
        wait = rate_limit.take("write", str(user_id), settings.write_requests_per_minute_per_user)
        if wait is not None:
            raise too_many(wait, "Too many changes, try again later")
    return user_id


async def _verified_subject(
    creds: HTTPAuthorizationCredentials | None,
    settings: Settings,
    jwks: PyJWKClient | None,
) -> uuid.UUID:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")

    if not settings.supabase_project_url and not settings.supabase_jwt_secret:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, "SUPABASE_PROJECT_URL is not configured"
        )

    try:
        payload = await auth.verify(
            creds.credentials,
            project_url=settings.supabase_project_url,
            legacy_secret=settings.supabase_jwt_secret,
            client=jwks,
        )
    except auth.AuthNotConfigured as exc:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, str(exc)) from exc
    except auth.AuthKeysUnavailable as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Sign-in keys are unavailable, try again"
        ) from exc
    except auth.InvalidToken as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token") from exc

    sub = payload.get("sub")
    if not sub:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token has no subject")

    try:
        return uuid.UUID(str(sub))
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token subject is not a user id") from exc


async def optional_user_id(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
    jwks: PyJWKClient | None = Depends(get_jwks_client),
) -> uuid.UUID | None:
    """The caller's id when a token is sent, None when none is.

    For endpoints where auth is optional (TZ §6: film detail). A token that is sent but
    does not verify is still a 401: optional means "may be absent", not "may be forged".
    """
    if creds is None:
        return None
    return await current_user_id(request, creds, settings, jwks)


async def current_user(
    user_id: uuid.UUID = Depends(current_user_id),
    session: AsyncSession = Depends(get_session),
) -> uuid.UUID:
    """The caller's id, with their local `users` row created on first sight.

    Supabase is the identity source; our table mirrors it so ratings have a user to
    belong to.
    """
    await ensure_user(session, user_id)
    return user_id


def get_assistant(settings: Settings = Depends(get_settings)) -> Assistant | None:
    """The configured provider's assistant (ADR 0009), or None without its key: the
    endpoint then answers 503. Tests override this with a recorded or fake model.

    None, without touching the provider, while ASSISTANT_ENABLED is false (TZ 1.38)."""
    if not settings.assistant_enabled:
        return None
    return get_provider(settings).assistant()


def get_explainer(settings: Settings = Depends(get_settings)) -> Explainer | None:
    """The configured provider's explanation generator, or None without its key
    (explanations then stay null). The provider keeps one client per process.

    None, without touching the provider, while EXPLANATIONS_GENERATE is false: the cache
    still answers, nothing new is generated (TZ 1.38)."""
    if not settings.explanations_generate:
        return None
    return get_provider(settings).explainer()
