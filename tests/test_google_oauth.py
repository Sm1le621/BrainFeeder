import base64
import hashlib
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

from brainfeeder.services import ServiceError, auth, google_oauth
from brainfeeder.services.google_oauth import GoogleProfile


def _query(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}


def test_auth_url_has_pkce_and_loopback():
    verifier, challenge = google_oauth.make_pkce()
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert challenge == expected
    q = _query(google_oauth.build_auth_url("cid", "http://127.0.0.1:5555", challenge, "st"))
    assert q["client_id"] == "cid"
    assert q["redirect_uri"] == "http://127.0.0.1:5555"
    assert q["code_challenge_method"] == "S256" and q["code_challenge"] == challenge
    assert q["scope"] == "openid email profile" and q["state"] == "st"


def test_parse_callback():
    assert google_oauth.parse_callback("code=abc&state=s1", "s1") == "abc"
    assert google_oauth.parse_callback("", "s1") is None  # e.g. /favicon.ico
    with pytest.raises(ServiceError) as err:
        google_oauth.parse_callback("code=abc&state=evil", "s1")
    assert err.value.code == "google_failed"
    with pytest.raises(ServiceError) as err:
        google_oauth.parse_callback("error=access_denied&state=s1", "s1")
    assert err.value.code == "google_cancelled"


def _browser_redirecting_with(extra: str = ""):
    """Fake browser: immediately 'redirects' back to the loopback server like Google would."""

    def open_browser(url: str):
        q = _query(url)

        def hit():
            try:  # browsers often ask for a favicon first; the server must ignore it and keep waiting
                urllib.request.urlopen(f"{q['redirect_uri']}/favicon.ico", timeout=5)
            except urllib.error.HTTPError as exc:
                assert exc.code == 404
            target = f"{q['redirect_uri']}/?" + (extra or f"code=the-code&state={q['state']}")
            with urllib.request.urlopen(target, timeout=5) as resp:
                assert resp.status == 200

        threading.Thread(target=hit, daemon=True).start()

    return open_browser


def test_sign_in_full_flow():
    seen = {}

    def exchange(client_id, client_secret, code, verifier, redirect_uri):
        seen.update(code=code, verifier=verifier, redirect=redirect_uri, secret=client_secret)
        return "access-token"

    def profile(token):
        assert token == "access-token"
        return GoogleProfile("sub-1", "a@gmail.com", True, "Alice")

    result = google_oauth.sign_in(
        "cid", "secret", threading.Event(), timeout=10,
        open_browser=_browser_redirecting_with(), exchange=exchange, profile=profile,
    )
    assert result.email == "a@gmail.com"
    assert seen["code"] == "the-code" and seen["secret"] == "secret"
    assert seen["redirect"].startswith("http://127.0.0.1:")
    assert len(seen["verifier"]) >= 43


def test_sign_in_user_denied():
    with pytest.raises(ServiceError) as err:
        google_oauth.sign_in(
            "cid", "secret", threading.Event(), timeout=10,
            open_browser=_browser_redirecting_with("error=access_denied"),
        )
    assert err.value.code == "google_cancelled"


def test_sign_in_cancel_and_not_configured():
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(ServiceError) as err:
        google_oauth.sign_in("cid", "secret", cancel, open_browser=lambda url: None)
    assert err.value.code == "google_cancelled"
    with pytest.raises(ServiceError) as err:
        google_oauth.sign_in("", "", threading.Event())
    assert err.value.code == "google_not_configured"


def test_login_google_creates_then_reuses(db):
    p = GoogleProfile("sub-42", "Sasha.P@Gmail.com", True, "Sasha Polyvyaniy")
    u1 = auth.login_google(p)
    assert u1.nickname == "Sasha.Polyvyaniy" and u1.email == "sasha.p@gmail.com"
    assert auth.login_google(p).id == u1.id
    with pytest.raises(ServiceError):  # google-only account has no password
        auth.login("Sasha.Polyvyaniy", "")


def test_login_google_links_existing_email(db):
    local = auth.register("bob", "bob@gmail.com", "password123")
    linked = auth.login_google(GoogleProfile("sub-bob", "bob@gmail.com", True, "Bob"))
    assert linked.id == local.id
    assert auth.login("bob", "password123").id == local.id  # password still works


def test_login_google_unverified_email_rejected(db):
    auth.register("carl", "carl@gmail.com", "password123")
    with pytest.raises(ServiceError) as err:
        auth.login_google(GoogleProfile("sub-x", "carl@gmail.com", False, "Carl"))
    assert err.value.code == "google_email_unverified"


def test_login_google_nickname_collision_and_fallback(db):
    auth.register("Alice", "alice@example.com", "password123")
    u = auth.login_google(GoogleProfile("s1", "alice.w@gmail.com", True, "Alice"))
    assert u.nickname == "Alice2"
    v = auth.login_google(GoogleProfile("s2", "jo.smith@gmail.com", True, "Я"))  # name too short
    assert v.nickname == "jo.smith"


def test_link_google_with_different_email(db):
    me = auth.register("sm1le", "me@example.com", "password123")
    info = auth.link_google(me.id, GoogleProfile("sub-me", "other.address@gmail.com", True, "Sasha"))
    assert info.google_linked and info.has_password
    # later Google sign-in lands in the same account, not a new one
    assert auth.login_google(GoogleProfile("sub-me", "other.address@gmail.com", True, "Sasha")).id == me.id


def test_link_google_already_used_by_another_user(db):
    other = auth.login_google(GoogleProfile("sub-taken", "taken@gmail.com", True, "Taken"))
    me = auth.register("sm1le", "me@example.com", "password123")
    with pytest.raises(ServiceError) as err:
        auth.link_google(me.id, GoogleProfile("sub-taken", "taken@gmail.com", True, "Taken"))
    assert err.value.code == "google_already_linked"
    assert auth.link_google(other.id, GoogleProfile("sub-taken", "taken@gmail.com", True, "Taken")).id == other.id


def test_unlink_google(db):
    me = auth.register("sm1le", "me@example.com", "password123")
    auth.link_google(me.id, GoogleProfile("sub-me", "x@gmail.com", True, ""))
    assert not auth.unlink_google(me.id).google_linked
    google_only = auth.login_google(GoogleProfile("sub-g", "g@gmail.com", True, "Gee"))
    with pytest.raises(ServiceError) as err:
        auth.unlink_google(google_only.id)
    assert err.value.code == "unlink_needs_password"


def test_bridge_link_keeps_session(app_state, monkeypatch):
    from PySide6.QtCore import QCoreApplication

    from brainfeeder.bridge.auth_bridge import AuthBridge
    from brainfeeder.services.google_oauth import AuthCode

    # server side: Google configured, code exchange faked
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    monkeypatch.setattr(google_oauth, "exchange_code", lambda *a: "access")
    monkeypatch.setattr(google_oauth, "fetch_profile", lambda t: GoogleProfile("sub-me", "other@gmail.com", True, "S"))

    app = QCoreApplication.instance()
    auth.register("sm1le", "me@example.com", "password123")
    bridge = AuthBridge(app_state)
    bridge.login("sm1le", "password123", False)
    events = []
    bridge.userChanged.connect(lambda: events.append("user"))
    bridge.profileChanged.connect(lambda: events.append("profile"))
    bridge.googleLinked.connect(lambda: events.append("linked"))

    bridge._google_mode = "link"
    bridge._google_cancel = threading.Event()
    bridge._on_google_done(AuthCode("code", "v" * 43, "http://127.0.0.1:5000"), "", "")
    app.processEvents()
    assert events == ["profile", "linked"]  # no userChanged: chats/skills are not reloaded
    assert bridge.googleLinkedState and bridge.userId
