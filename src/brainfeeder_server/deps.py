"""Request dependencies: bearer-token authentication."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from brainfeeder.services import ServiceError, auth
from brainfeeder.services.auth import UserInfo

_bearer = HTTPBearer(auto_error=False)


def current_token(creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> str:
    if creds is None or not creds.credentials:
        raise ServiceError("unauthorized")
    return creds.credentials


def current_user(token: Annotated[str, Depends(current_token)]) -> UserInfo:
    user = auth.user_from_token(token)
    if user is None:
        raise ServiceError("unauthorized")
    return user


CurrentUser = Annotated[UserInfo, Depends(current_user)]
CurrentToken = Annotated[str, Depends(current_token)]
