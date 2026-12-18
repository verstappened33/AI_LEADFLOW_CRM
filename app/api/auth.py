"""Isolated development-only actor provider for human approval endpoints.

SECURITY NOTE:
This application does not yet include an authentication/identity provider (e.g., JWT/OAuth).
In production (APP_ENV=production), this dependency rejects requests with HTTP 401 rather
than trusting client-supplied reviewer headers. In local development/testing, it provides
a clearly prefixed development actor ID (`dev:<id>`) so the approval workflow can be
demonstrated and audited without pretending it is production authentication.
"""

from __future__ import annotations

import os

from fastapi import Header, HTTPException, status


def get_current_actor(
    x_dev_actor_id: str | None = Header(default=None, alias="X-Dev-Actor-Id"),
) -> str:
    """Resolve the acting reviewer identity for approval/rejection/execution."""
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    if app_env == "production":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "error": "authentication_required",
                "message": (
                    "Authenticated reviewer identity is required in production. "
                    "Development actor headers are disabled when APP_ENV=production."
                ),
            },
        )

    raw_actor = (x_dev_actor_id or "local_reviewer").strip()
    if not raw_actor:
        raw_actor = "local_reviewer"
    return raw_actor if raw_actor.startswith("dev:") else f"dev:{raw_actor}"
