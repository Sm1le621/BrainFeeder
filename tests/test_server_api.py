"""API server tests (FastAPI TestClient against the PostgreSQL test database)."""

import pytest
from fastapi.testclient import TestClient

from brainfeeder.services.google_oauth import GoogleProfile
from brainfeeder_server.app import create_app

API = "/api/v1"


@pytest.fixture
def client(db):
    with TestClient(create_app(run_migrations=False)) as c:
        yield c


def register(client, nick="alice", email=None, pw="password123"):
    r = client.post(f"{API}/auth/register", json={"nickname": nick, "email": email or f"{nick}@example.com", "password": pw})
    assert r.status_code == 201, r.text
    return r.json()["token"], {"Authorization": f"Bearer {r.json()['token']}"}


def test_health_and_config(client, monkeypatch):
    assert client.get("/health").json()["db"] == "ok"
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    cfg = client.get(f"{API}/config").json()
    assert cfg["google_client_id"] == "cid.apps.googleusercontent.com" and "secret" not in str(cfg)


def test_register_login_me_logout(client):
    token, h = register(client)
    assert client.get(f"{API}/auth/me", headers=h).json()["nickname"] == "alice"
    r = client.post(f"{API}/auth/login", json={"login": "ALICE@example.com", "password": "password123"})
    assert r.status_code == 200 and r.json()["token"] != token
    assert client.post(f"{API}/auth/login", json={"login": "alice", "password": "wrong-pass"}).json()["error"] == "invalid_credentials"
    assert client.post(f"{API}/auth/logout", headers=h).status_code == 204
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401


def test_errors_have_codes(client):
    register(client)
    r = client.post(f"{API}/auth/register", json={"nickname": "Alice", "email": "x@example.com", "password": "password123"})
    assert r.status_code == 409 and r.json()["error"] == "nickname_taken"
    r = client.post(f"{API}/auth/register", json={"nickname": "bob", "email": "bad", "password": "password123"})
    assert r.status_code == 400 and r.json()["error"] == "invalid_email"
    assert client.get(f"{API}/chats").status_code == 401
    assert client.get(f"{API}/chats", headers={"Authorization": "Bearer nope"}).json()["error"] == "unauthorized"


def test_agent_settings(client):
    _, h = register(client)
    assert client.get(f"{API}/agent", headers=h).json()["speed"] == "balanced"
    r = client.put(f"{API}/agent", headers=h, json={"provider": "gemini", "model": "gemini-3.5-flash", "rules_text": "Be kind"})
    assert r.json()["model"] == "gemini-3.5-flash"
    assert client.put(f"{API}/agent/speed", headers=h, json={"speed": "fast"}).json()["speed"] == "fast"
    assert client.put(f"{API}/agent/speed", headers=h, json={"speed": "turbo"}).status_code == 422


def test_skills_crud_and_import(client):
    _, h = register(client)
    s = client.post(f"{API}/skills", headers=h, json={"content": "---\nname: tutor\n---\nAsk questions"}).json()
    assert s["name"] == "tutor"
    imp = client.post(f"{API}/skills/import", headers=h, json={"filename": "SKILL.md", "folder": "socratic", "content": "Body"}).json()
    assert imp["name"] == "socratic"
    assert client.post(f"{API}/skills/import", headers=h, json={"filename": "x.exe", "content": "Body"}).json()["error"] == "unsupported_type"
    upd = client.put(f"{API}/skills/{s['id']}", headers=h, json={"name": "Tutor 2", "description": "d", "content": "New"}).json()
    assert upd["name"] == "Tutor 2"
    assert client.delete(f"{API}/skills/{s['id']}", headers=h).status_code == 204
    assert [x["name"] for x in client.get(f"{API}/skills", headers=h).json()] == ["socratic"]


def test_materials_upload_text_delete_and_limit(client, monkeypatch):
    _, h = register(client)
    r = client.post(f"{API}/materials", headers=h, files={"file": ("notes.md", "# Конспект\nТекст".encode(), "text/markdown")})
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["filename"] == "notes.md" and m["char_count"] > 0
    assert "Конспект" in client.get(f"{API}/materials/{m['id']}/text", headers=h).json()["text"]
    bad = client.post(f"{API}/materials", headers=h, files={"file": ("a.docx", b"xx", "application/octet-stream")})
    assert bad.json()["error"] == "unsupported_type"
    from brainfeeder_server.routes import library
    monkeypatch.setattr(library, "MAX_UPLOAD_BYTES", 10)
    big = client.post(f"{API}/materials", headers=h, files={"file": ("big.txt", b"x" * 100, "text/plain")})
    assert big.status_code == 413 and big.json()["error"] == "too_large"
    assert client.delete(f"{API}/materials/{m['id']}", headers=h).status_code == 204
    assert client.get(f"{API}/materials", headers=h).json() == []


def test_chats_messages_and_context(client):
    _, h = register(client)
    skill = client.post(f"{API}/skills", headers=h, json={"name": "tutor", "content": "Ask"}).json()
    mat = client.post(f"{API}/materials", headers=h, files={"file": ("book.txt", b"Linear algebra", "text/plain")}).json()
    c = client.post(f"{API}/chats", headers=h).json()
    client.put(f"{API}/chats/{c['id']}/skills", headers=h, json={"ids": [skill["id"]]})
    info = client.put(f"{API}/chats/{c['id']}/materials", headers=h, json={"ids": [mat["id"]]}).json()
    assert info["skill_ids"] == [skill["id"]] and info["material_ids"] == [mat["id"]]
    client.post(f"{API}/chats/{c['id']}/messages", headers=h, json={"role": "user", "content": "What is a vector?"})
    client.post(f"{API}/chats/{c['id']}/messages", headers=h,
                json={"role": "assistant", "content": "An arrow", "provider": "gemini", "model": "m", "duration_ms": 1200})
    msgs = client.get(f"{API}/chats/{c['id']}/messages", headers=h).json()
    assert [m["role"] for m in msgs] == ["user", "assistant"] and msgs[1]["duration_ms"] == 1200
    assert client.get(f"{API}/chats", headers=h).json()[0]["title"] == "What is a vector?"
    ctx = client.get(f"{API}/chats/{c['id']}/context", headers=h).json()
    assert ctx == {"skills": [{"name": "tutor", "content": "Ask"}], "materials": [{"filename": "book.txt", "text": "Linear algebra"}]}
    assert client.patch(f"{API}/chats/{c['id']}", headers=h, json={"title": "Vectors"}).json()["title"] == "Vectors"
    assert client.post(f"{API}/chats/{c['id']}/messages", headers=h, json={"role": "system", "content": "x"}).status_code == 422
    assert client.delete(f"{API}/chats/{c['id']}", headers=h).status_code == 204


def test_users_cannot_see_each_other(client):
    _, ha = register(client, "alice")
    _, hb = register(client, "bob")
    c = client.post(f"{API}/chats", headers=ha).json()
    s = client.post(f"{API}/skills", headers=ha, json={"name": "secret", "content": "x"}).json()
    m = client.post(f"{API}/materials", headers=ha, files={"file": ("a.txt", b"private", "text/plain")}).json()
    assert client.get(f"{API}/chats/{c['id']}/messages", headers=hb).status_code == 404
    assert client.post(f"{API}/chats/{c['id']}/messages", headers=hb, json={"role": "user", "content": "hi"}).status_code == 404
    assert client.get(f"{API}/materials/{m['id']}/text", headers=hb).status_code == 404
    assert client.put(f"{API}/skills/{s['id']}", headers=hb, json={"name": "x", "content": "y"}).status_code == 404
    assert client.get(f"{API}/chats", headers=hb).json() == []
    # attaching someone else's skill to your own chat is silently ignored
    own = client.post(f"{API}/chats", headers=hb).json()
    assert client.put(f"{API}/chats/{own['id']}/skills", headers=hb, json={"ids": [s["id"]]}).json()["skill_ids"] == []


def test_google_login_and_link(client, monkeypatch):
    from brainfeeder.services import google_oauth

    monkeypatch.setenv("GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    seen = {}

    def fake_exchange(cid, secret, code, verifier, redirect_uri):
        seen.update(cid=cid, secret=secret, code=code, redirect=redirect_uri)
        return "access"

    monkeypatch.setattr(google_oauth, "exchange_code", fake_exchange)
    monkeypatch.setattr(google_oauth, "fetch_profile", lambda token: GoogleProfile("sub-1", "g@gmail.com", True, "Gee User"))
    body = {"code": "abc", "code_verifier": "v" * 43, "redirect_uri": "http://127.0.0.1:53682"}
    r = client.post(f"{API}/auth/google", json=body)
    assert r.status_code == 200 and r.json()["user"]["google_linked"]
    assert seen == {"cid": "cid", "secret": "secret", "code": "abc", "redirect": "http://127.0.0.1:53682"}
    # only loopback redirects are accepted
    assert client.post(f"{API}/auth/google", json={**body, "redirect_uri": "https://evil.example"}).status_code == 422
    # linking the same Google account to another user is refused
    _, h = register(client, "carol")
    assert client.post(f"{API}/auth/google/link", headers=h, json=body).json()["error"] == "google_already_linked"


def test_delete_account(client, tmp_path):
    _, h = register(client)
    client.post(f"{API}/materials", headers=h, files={"file": ("a.txt", b"text", "text/plain")})
    files = list((tmp_path / "materials").rglob("*.txt"))
    assert files
    assert client.post(f"{API}/auth/delete-account", headers=h, json={"confirm_nickname": "wrong"}).json()["error"] == "confirmation_mismatch"
    assert client.post(f"{API}/auth/delete-account", headers=h, json={"confirm_nickname": "alice"}).status_code == 204
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401
    assert not any(f.exists() for f in files)
