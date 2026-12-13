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
