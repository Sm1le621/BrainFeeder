"""Google sign-in for a desktop app: system browser + loopback redirect + PKCE.

Implements https://developers.google.com/identity/protocols/oauth2/native-app with the
standard library only. Credentials come from GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET in .env
(for "Desktop app" clients Google does not treat the secret as confidential, but we still keep
it out of git).
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer

from brainfeeder.services import ServiceError

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
SCOPES = "openid email profile"
HTTP_TIMEOUT = 20

_DONE_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>BrainFeeder</title>
<style>body{{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;
font-family:'Segoe UI',system-ui,sans-serif;background:linear-gradient(135deg,#f4f2ff,#eef7fc);color:#1e1e26}}
.card{{background:#fff;padding:40px 48px;border-radius:20px;box-shadow:0 10px 40px rgba(60,40,160,.12);text-align:center;max-width:420px}}
h1{{font-size:22px;margin:0 0 10px}}p{{color:#6e6e7c;margin:0}}</style></head>
<body><div class="card"><h1>{title}</h1><p>{text}</p></div></body></html>"""


@dataclass(frozen=True)
class AuthCode:
    """What the desktop app hands to the API server, which exchanges it (the secret stays there)."""
    code: str
    verifier: str
    redirect_uri: str


@dataclass(frozen=True)
class GoogleProfile:
    sub: str
    email: str
    email_verified: bool
    name: str


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_pkce() -> tuple[str, str]:
    verifier = _b64url(secrets.token_bytes(48))
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge


def build_auth_url(client_id: str, redirect_uri: str, challenge: str, state: str) -> str:
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPES,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
        "prompt": "select_account",
    }
    return f"{AUTH_URL}?{urllib.parse.urlencode(params)}"


def parse_callback(query: str, expected_state: str) -> str | None:
    """Return the authorization code, None for unrelated requests (favicon etc.), or raise."""
    params = urllib.parse.parse_qs(query)
    if "error" in params:
        error = params["error"][0]
        raise ServiceError("google_cancelled" if error == "access_denied" else "google_failed", error)
    if "code" not in params:
        return None
    if params.get("state", [""])[0] != expected_state:
        raise ServiceError("google_failed", "state mismatch")
    return params["code"][0]


def _request_json(req: urllib.request.Request) -> dict:
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode())
            detail = body.get("error_description") or body.get("error") or str(exc)
        except (ValueError, AttributeError):
            detail = str(exc)
        raise ServiceError("google_failed", detail) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ServiceError("connection", str(exc)) from exc


def exchange_code(client_id: str, client_secret: str, code: str, verifier: str, redirect_uri: str) -> str:
    data = urllib.parse.urlencode(
        {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        }
    ).encode()
    req = urllib.request.Request(TOKEN_URL, data=data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    token = _request_json(req).get("access_token")
    if not token:
        raise ServiceError("google_failed", "no access token")
    return token


def fetch_profile(access_token: str) -> GoogleProfile:
    req = urllib.request.Request(USERINFO_URL)
    req.add_header("Authorization", f"Bearer {access_token}")
    info = _request_json(req)
    if not info.get("sub") or not info.get("email"):
        raise ServiceError("google_failed", "profile without email")
    return GoogleProfile(
        sub=str(info["sub"]),
        email=str(info["email"]).lower(),
        email_verified=bool(info.get("email_verified")),
        name=str(info.get("name") or ""),
    )


def authorize(
    client_id: str,
    cancel: threading.Event,
    timeout: float = 180,
    open_browser: Callable[[str], object] = webbrowser.open,
) -> AuthCode:
    """Open the browser and wait for Google to redirect back with an authorization code.

    Needs only the (public) client id. Blocks until the redirect, `cancel` or timeout.
    """
    if not client_id:
        raise ServiceError("google_not_configured")

    verifier, challenge = make_pkce()
    state = secrets.token_urlsafe(24)
    result: dict[str, object] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - http.server API
            query = urllib.parse.urlsplit(self.path).query
            try:
                code = parse_callback(query, state)
            except ServiceError as exc:
                result["error"] = exc
                self._reply(200, "Вход не выполнен", "Можно закрыть вкладку и вернуться в BrainFeeder.")
                return
            if code is None:
                self.send_response(404)
                self.end_headers()
                return
            result["code"] = code
            self._reply(200, "Готово!", "Вход выполнен. Можно закрыть вкладку и вернуться в BrainFeeder.")

        def _reply(self, status: int, title: str, text: str) -> None:
            body = _DONE_PAGE.format(title=title, text=text).encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args) -> None:  # silence default stderr logging
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.timeout = 0.25
    redirect_uri = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        open_browser(build_auth_url(client_id, redirect_uri, challenge, state))
        deadline = time.monotonic() + timeout
        while "code" not in result and "error" not in result:
            if cancel.is_set():
                raise ServiceError("google_cancelled")
            if time.monotonic() > deadline:
                raise ServiceError("google_timeout")
            server.handle_request()
    finally:
        server.server_close()

    if "error" in result:
        raise result["error"]  # type: ignore[misc]
    return AuthCode(str(result["code"]), verifier, redirect_uri)


def sign_in(
    client_id: str,
    client_secret: str,
    cancel: threading.Event,
    timeout: float = 180,
    open_browser: Callable[[str], object] = webbrowser.open,
    exchange: Callable[..., str] = exchange_code,
    profile: Callable[[str], GoogleProfile] = fetch_profile,
) -> GoogleProfile:
    """Whole flow in one process (authorize + exchange). Used when no server is involved."""
    if not client_id or not client_secret:
        raise ServiceError("google_not_configured")
    auth_code = authorize(client_id, cancel, timeout, open_browser)
    access_token = exchange(client_id, client_secret, auth_code.code, auth_code.verifier, auth_code.redirect_uri)
    return profile(access_token)
