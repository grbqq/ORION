"""Bearer API-key authentication dependency.

Every business route depends on ``CurrentPrincipal``. A key is bound to exactly one
workspace, so workspace scoping is derived from the credential rather than a
client-supplied header.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from orion_api.dependencies import SessionDep
from orion_core.errors import AuthenticationError
from orion_research.auth import Principal, authenticate_api_key

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="OrionApiKey",
    description="Workspace API key from `orion-bootstrap`. Send as `Authorization: Bearer orion_...`.",
)


def get_current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: SessionDep,
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("A valid API key is required.")
    if not credentials.credentials.strip():
        raise AuthenticationError("A valid API key is required.")
    return authenticate_api_key(session, credentials.credentials)


CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]
