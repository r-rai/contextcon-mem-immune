"""Bearer authentication and public demo session sandboxing for mutating /api/* endpoints."""

from __future__ import annotations

import hmac
import os
from dataclasses import dataclass

from fastapi import Header, HTTPException

from app.session_store import normalize_session_id

DEMO_VISITOR_ACTOR = "demo-visitor"
DEFAULT_ADMIN_ACTOR = "maintainer:api-admin"


def get_meko_mode() -> str:
    raw = os.getenv("MEKO_MODE", "local").strip().lower()
    return raw if raw in {"cloud", "local", "replay"} else "replay"


def _get_expected_admin_token() -> str:
    return os.getenv("API_ADMIN_TOKEN", "").strip() or os.getenv("MCP_PROXY_TOKEN", "").strip()


def _get_admin_actor() -> str:
    return os.getenv("API_ADMIN_ACTOR", "").strip() or DEFAULT_ADMIN_ACTOR


def _extract_bearer_token(authorization: str) -> str:
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return ""
    return parts[1].strip()


@dataclass(frozen=True)
class MutationPrincipal:
    """Resolved authorization context for a mutating /api/* request."""

    is_authenticated: bool
    actor: str
    demo_session_id: str | None
    mode: str

    def effective_signed_by(self, requested_signed_by: str) -> str:
        """Return server-derived attribution in live/sandbox modes, preserving offline replay tests."""
        if self.is_authenticated:
            return self.actor
        if self.mode != "replay":
            return DEMO_VISITOR_ACTOR
        return requested_signed_by


def resolve_mutation_principal(
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_demo_session: str | None = Header(default=None, alias="X-Demo-Session"),
) -> MutationPrincipal:
    """Authenticate live mutations via Bearer token or sandbox public demo calls via X-Demo-Session.

    - Valid `Authorization: Bearer <token>` (matching `API_ADMIN_TOKEN` or fallback `MCP_PROXY_TOKEN`
      using `hmac.compare_digest`) returns an authenticated principal allowed to persist to YugabyteDB
      and live Meko Cloud.
    - Invalid/malformed `Authorization` headers always fail closed with HTTP 401.
    - Without `Authorization` in `cloud` or `local` mode:
      - Missing/blank `X-Demo-Session` fails closed with HTTP 401 (protects `session_manager.default`).
      - Non-empty `X-Demo-Session` returns an unauthenticated sandbox principal (in-memory replay only).
    - In `replay` mode (offline tests), unauthenticated requests without `X-Demo-Session` remain allowed
      with `is_authenticated=False`.
    """
    mode = get_meko_mode()
    demo_session_id = normalize_session_id(x_demo_session)
    expected = _get_expected_admin_token()

    if authorization is not None:
        token = _extract_bearer_token(authorization)
        if expected and token and hmac.compare_digest(token, expected):
            return MutationPrincipal(
                is_authenticated=True,
                actor=_get_admin_actor(),
                demo_session_id=demo_session_id,
                mode=mode,
            )
        raise HTTPException(
            status_code=401,
            detail="Unauthorized: invalid or missing bearer token",
        )

    if mode == "replay":
        return MutationPrincipal(
            is_authenticated=False,
            actor=DEMO_VISITOR_ACTOR,
            demo_session_id=demo_session_id,
            mode=mode,
        )

    if demo_session_id is None:
        raise HTTPException(
            status_code=401,
            detail="Unauthorized: bearer token or X-Demo-Session header required for mutations",
        )

    return MutationPrincipal(
        is_authenticated=False,
        actor=DEMO_VISITOR_ACTOR,
        demo_session_id=demo_session_id,
        mode=mode,
    )
