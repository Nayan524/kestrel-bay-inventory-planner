import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.auth import AuthSession, AuthUser

SESSION_DURATION = timedelta(hours=8)
SALT_BYTES = 16
HASH_BYTES = 32
USERNAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9_.-]{0,63}")
DUMMY_PASSWORD_HASH = "0" * (SALT_BYTES * 2) + "$" + "0" * (HASH_BYTES * 2)


def _password_digest(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=HASH_BYTES
    )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    return f"{salt.hex()}${_password_digest(password, salt).hex()}"


def authenticate(session: Session, username: str, password: str) -> AuthUser | None:
    user = session.get(AuthUser, username.strip().lower())
    stored_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    salt, digest = stored_hash.split("$", 1)
    matched = hmac.compare_digest(_password_digest(password, bytes.fromhex(salt)), bytes.fromhex(digest))
    return user if matched else None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def find_session(session: Session, token: str | None) -> AuthSession | None:
    if not token:
        return None
    record = session.get(AuthSession, _token_hash(token))
    if record is not None and record.expires_at > datetime.now(UTC):
        return record
    return None


def revoke_session(session: Session, token: str | None) -> None:
    if token:
        session.execute(delete(AuthSession).where(AuthSession.token_hash == _token_hash(token)))


def create_session(session: Session, user: AuthUser) -> str:
    now = datetime.now(UTC)
    session.execute(delete(AuthSession).where(
        AuthSession.username == user.username, AuthSession.expires_at <= now
    ))
    token = secrets.token_urlsafe(32)
    session.add(AuthSession(
        token_hash=_token_hash(token), username=user.username, expires_at=now + SESSION_DURATION,
    ))
    return token

