"""Local registration / login with argon2 password hashes and 'remember me' tokens."""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, func, or_, select

from brainfeeder.db.models import AuthToken, Material, User
from brainfeeder.db.session import session_scope
from brainfeeder.services import ServiceError
from brainfeeder.services.google_oauth import GoogleProfile

_hasher = PasswordHasher()

NICKNAME_RE = re.compile(r"^[\w.\-]{3,32}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LEN = 8


@dataclass(frozen=True)
class UserInfo:
    id: int
    nickname: str
    email: str
    google_linked: bool = False
    has_password: bool = False


def _info(user: User) -> UserInfo:
    return UserInfo(
        id=user.id,
        nickname=user.nickname,
        email=user.email,
        google_linked=bool(user.google_sub),
        has_password=bool(user.password_hash),
    )


def register(nickname: str, email: str, password: str) -> UserInfo:
    nickname = nickname.strip()
    email = email.strip().lower()
    if not NICKNAME_RE.match(nickname):
        raise ServiceError("invalid_nickname")
    if not EMAIL_RE.match(email):
        raise ServiceError("invalid_email")
    if len(password) < MIN_PASSWORD_LEN:
        raise ServiceError("weak_password")

    with session_scope() as s:
        if s.scalar(select(User.id).where(func.lower(User.nickname) == nickname.lower())):
            raise ServiceError("nickname_taken")
        if s.scalar(select(User.id).where(User.email == email)):
            raise ServiceError("email_taken")
        user = User(
            nickname=nickname,
            email=email,
            password_hash=_hasher.hash(password),
            auth_provider="local",
        )
        s.add(user)
        s.flush()
        return _info(user)


def login(login_name: str, password: str) -> UserInfo:
    """`login_name` may be a nickname or an email."""
    login_name = login_name.strip()
    with session_scope() as s:
        user = s.scalar(
            select(User).where(
                or_(
                    func.lower(User.nickname) == login_name.lower(),
                    User.email == login_name.lower(),
                )
            )
        )
        if user is None or not user.password_hash:
            raise ServiceError("invalid_credentials")
        try:
            _hasher.verify(user.password_hash, password)
        except (VerificationError, InvalidHashError):
            raise ServiceError("invalid_credentials") from None
        if _hasher.check_needs_rehash(user.password_hash):
            user.password_hash = _hasher.hash(password)
        return _info(user)


def _nickname_base(name: str, email: str) -> str:
    """Turn a Google display name (or the email's local part) into a valid nickname base."""
    for candidate in (name, email.split("@", 1)[0]):
        cleaned = re.sub(r"[^\w.\-]+", ".", candidate.strip()).strip(".-_")
        cleaned = re.sub(r"\.{2,}", ".", cleaned)[:28]
        if len(cleaned) >= 3:
            return cleaned
    return "user"


def _unique_nickname(s, base: str) -> str:
    taken = {
        n.lower()
        for n in s.scalars(select(User.nickname).where(func.lower(User.nickname).like(f"{base.lower()}%")))
    }
    if base.lower() not in taken:
        return base
    i = 2
    while f"{base}{i}".lower() in taken:
        i += 1
    return f"{base}{i}"


def login_google(profile: GoogleProfile) -> UserInfo:
    """Sign in with a Google profile: existing link → same email (verified) gets linked → new user."""
    with session_scope() as s:
        user = s.scalar(select(User).where(User.google_sub == profile.sub))
        if user is not None:
            return _info(user)

        if not profile.email_verified:
            raise ServiceError("google_email_unverified")

        user = s.scalar(select(User).where(User.email == profile.email.lower()))
        if user is not None:
            user.google_sub = profile.sub
            return _info(user)

        user = User(
            nickname=_unique_nickname(s, _nickname_base(profile.name, profile.email)),
            email=profile.email.lower(),
            password_hash=None,
            auth_provider="google",
            google_sub=profile.sub,
        )
        s.add(user)
        s.flush()
        return _info(user)


def link_google(user_id: int, profile: GoogleProfile) -> UserInfo:
    """Attach a Google account to the signed-in user (the Google email may differ)."""
    with session_scope() as s:
        owner = s.scalar(select(User).where(User.google_sub == profile.sub))
        if owner is not None and owner.id != user_id:
            raise ServiceError("google_already_linked")
        user = s.get(User, user_id)
        if user is None:
            raise ServiceError("not_found")
        user.google_sub = profile.sub
        s.flush()
        return _info(user)


def unlink_google(user_id: int) -> UserInfo:
    with session_scope() as s:
        user = s.get(User, user_id)
        if user is None:
            raise ServiceError("not_found")
        if not user.password_hash:
            raise ServiceError("unlink_needs_password")
        user.google_sub = None
        return _info(user)


def delete_account(user_id: int) -> list[str]:
    """Delete the user and everything they own (DB rows cascade).

    Returns the stored material file paths so the caller can remove them from disk.
    """
    with session_scope() as s:
        user = s.get(User, user_id)
        if user is None:
            raise ServiceError("not_found")
        files = list(s.scalars(select(Material.file_path).where(Material.user_id == user_id)))
        s.delete(user)
    return files


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_remember_token(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    with session_scope() as s:
        s.add(AuthToken(user_id=user_id, token_hash=_hash_token(token)))
    return token


def user_from_token(token: str) -> UserInfo | None:
    with session_scope() as s:
        user = s.scalar(
            select(User).join(AuthToken, AuthToken.user_id == User.id).where(
                AuthToken.token_hash == _hash_token(token)
            )
        )
        return _info(user) if user else None


def revoke_token(token: str) -> None:
    with session_scope() as s:
        s.execute(delete(AuthToken).where(AuthToken.token_hash == _hash_token(token)))
