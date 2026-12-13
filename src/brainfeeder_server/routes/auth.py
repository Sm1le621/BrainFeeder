"""Accounts: register / login / Google / logout / me / delete / link Google."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter

from brainfeeder import config
from brainfeeder.services import ServiceError, auth, google_oauth
from brainfeeder_server.deps import CurrentToken, CurrentUser
from brainfeeder_server.schemas import (
    DeleteAccountIn,
    GoogleCodeIn,
    LoginIn,
    RegisterIn,
    ServerConfigOut,
    SessionOut,
    UserOut,
)

log = logging.getLogger("brainfeeder.server")
router = APIRouter(tags=["auth"])


def _session(user: auth.UserInfo) -> SessionOut:
    return SessionOut(token=auth.create_remember_token(user.id), user=UserOut.of(user))


def _google_profile(body: GoogleCodeIn) -> google_oauth.GoogleProfile:
    """Exchange the desktop app's authorization code; the client secret stays on the server."""
    client_id, client_secret = config.google_client()
    if not client_id or not client_secret:
        raise ServiceError("google_not_configured")
    access_token = google_oauth.exchange_code(
        client_id, client_secret, body.code, body.code_verifier, body.redirect_uri
    )
    return google_oauth.fetch_profile(access_token)


@router.get("/config", response_model=ServerConfigOut)
def server_config() -> ServerConfigOut:
    """Public: what a client needs before signing in (the OAuth client id is not a secret)."""
    client_id, client_secret = config.google_client()
    return ServerConfigOut(version=config.VERSION, google_client_id=client_id if client_id and client_secret else None)


@router.post("/auth/register", response_model=SessionOut, status_code=201)
def register(body: RegisterIn) -> SessionOut:
    return _session(auth.register(body.nickname, body.email, body.password))


@router.post("/auth/login", response_model=SessionOut)
def login(body: LoginIn) -> SessionOut:
    return _session(auth.login(body.login, body.password))


@router.post("/auth/google", response_model=SessionOut)
def login_google(body: GoogleCodeIn) -> SessionOut:
    return _session(auth.login_google(_google_profile(body)))


@router.post("/auth/logout", status_code=204)
def logout(token: CurrentToken) -> None:
    auth.revoke_token(token)


@router.get("/auth/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut.of(user)


@router.post("/auth/google/link", response_model=UserOut)
def link_google(body: GoogleCodeIn, user: CurrentUser) -> UserOut:
    return UserOut.of(auth.link_google(user.id, _google_profile(body)))


@router.post("/auth/google/unlink", response_model=UserOut)
def unlink_google(user: CurrentUser) -> UserOut:
    return UserOut.of(auth.unlink_google(user.id))


@router.post("/auth/delete-account", status_code=204)
def delete_account(body: DeleteAccountIn, user: CurrentUser) -> None:
    if body.confirm_nickname.strip() != user.nickname:
        raise ServiceError("confirmation_mismatch")
    for path in auth.delete_account(user.id):
        try:
            Path(path).unlink(missing_ok=True)
        except OSError:
            log.warning("could not delete material file %s", path)
    log.info("account %s deleted", user.id)
