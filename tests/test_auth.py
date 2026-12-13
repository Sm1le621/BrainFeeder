import pytest

from brainfeeder.services import ServiceError, auth, keystore


def test_register_and_login_by_nick_and_email(db):
    user = auth.register("Sasha", "Sasha@Example.com", "password123")
    assert user.email == "sasha@example.com"
    assert auth.login("sasha", "password123").id == user.id
    assert auth.login("SASHA@example.com", "password123").id == user.id


def test_wrong_password(db):
    auth.register("alice", "a@example.com", "password123")
    with pytest.raises(ServiceError) as err:
        auth.login("alice", "nope-nope")
    assert err.value.code == "invalid_credentials"


def test_password_is_hashed(db):
    from sqlalchemy import select

    from brainfeeder.db.models import User
    from brainfeeder.db.session import session_scope

    auth.register("bob", "b@example.com", "password123")
    with session_scope() as s:
        stored = s.scalar(select(User.password_hash))
    assert stored.startswith("$argon2")
    assert "password123" not in stored


@pytest.mark.parametrize(
    ("nick", "email", "pw", "code"),
    [
        ("ab", "x@example.com", "password123", "invalid_nickname"),
        ("good_nick", "not-an-email", "password123", "invalid_email"),
        ("good_nick", "x@example.com", "short", "weak_password"),
    ],
)
def test_validation(db, nick, email, pw, code):
    with pytest.raises(ServiceError) as err:
        auth.register(nick, email, pw)
    assert err.value.code == code


def test_duplicates(db):
    auth.register("carol", "c@example.com", "password123")
    with pytest.raises(ServiceError) as err:
        auth.register("CAROL", "other@example.com", "password123")
    assert err.value.code == "nickname_taken"
    with pytest.raises(ServiceError) as err:
        auth.register("carol2", "C@example.com", "password123")
    assert err.value.code == "email_taken"


def test_remember_token_roundtrip(db):
    user = auth.register("dave", "d@example.com", "password123")
    token = auth.create_remember_token(user.id)
    assert auth.user_from_token(token).id == user.id
    auth.revoke_token(token)
    assert auth.user_from_token(token) is None


def test_keystore_api_keys(memory_keyring):
    keystore.set_api_key(1, "anthropic", "  sk-test  ")
    assert keystore.get_api_key(1, "anthropic") == "sk-test"
    assert keystore.has_api_key(1, "anthropic")
    assert not keystore.has_api_key(2, "anthropic")
    keystore.delete_api_key(1, "anthropic")
    keystore.delete_api_key(1, "anthropic")  # idempotent
    assert keystore.get_api_key(1, "anthropic") is None


def test_delete_account_removes_everything(app_state, tmp_path, memory_keyring):
    from sqlalchemy import func, select

    from brainfeeder.bridge.auth_bridge import AuthBridge
    from brainfeeder.db.models import AgentSettings, Chat, Material, Message, Skill
    from brainfeeder.db.session import session_scope
    from brainfeeder.services import agent, chat, materials, skills

    me = auth.register("leaver", "leaver@example.com", "password123")
    other = auth.register("stayer", "stayer@example.com", "password123")
    src = tmp_path / "book.md"
    src.write_text("text", encoding="utf-8")
    mat = materials.add_material(me.id, src)
    skills.create_skill(me.id, "s", "", "content")
    c = chat.create_chat(me.id)
    chat.add_message(me.id, c.id, "user", "hi")
    agent.get_settings(me.id)
    keystore.set_api_key(me.id, "gemini", "k1")
    keystore.set_api_key(other.id, "gemini", "k2")
    stored_files = list((tmp_path / "materials" / str(me.id)).iterdir())

    bridge = AuthBridge(app_state)
    bridge.login("leaver", "password123", True)
    assert keystore.get_session_token()
    assert not bridge.deleteAccount("wrong-nick")  # confirmation must match
    assert bridge.deleteAccount("leaver")

    assert not bridge.loggedIn and keystore.get_session_token() is None
    assert keystore.get_api_key(me.id, "gemini") is None
    assert keystore.get_api_key(other.id, "gemini") == "k2"  # other users untouched
    assert not any(f.exists() for f in stored_files)
    with session_scope() as s:
        for model in (Chat, Message, Skill, Material, AgentSettings):
            assert s.scalar(select(func.count()).select_from(model)) == 0
    assert auth.login("stayer", "password123").id == other.id
    with pytest.raises(ServiceError):
        auth.login("leaver", "password123")
    assert mat.id


def test_recommended_models_filtering():
    from brainfeeder.api_client import ApiClient
    from brainfeeder.bridge.agent_bridge import AgentBridge
    from brainfeeder.bridge.app_bridge import AppBridge
    from brainfeeder.bridge.auth_bridge import AuthBridge

    ag = AgentBridge(AuthBridge(AppBridge(ApiClient("http://127.0.0.1:9"), load_saved=False)))
    assert [r["model"] for r in ag.recommendedFor("anthropic")] == ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
    assert ag.recommendedFor("openrouter") == []  # unverified ids need the fetched list
    ag._models["gemini"] = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
    assert [r["model"] for r in ag.recommendedFor("gemini")] == ["gemini-3.5-flash-lite"]
    ag._models["openrouter"] = ["google/gemini-3.5-flash", "x/y"]
    assert ag.recommendedFor("openrouter") == [{"model": "google/gemini-3.5-flash", "tag": "balanced"}]
