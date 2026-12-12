# Password hashing and token helpers. No database or HTTP code here, so it's easy to test.
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.config import settings

ALGORITHM = "HS256"

# A real bcrypt hash of a random string. Checking against it when the email doesn't exist
# makes "unknown email" take as long as "wrong password", so timing can't reveal accounts.
_DUMMY_HASH = bcrypt.hashpw(secrets.token_bytes(16), bcrypt.gensalt())


def hash_password(password: str) -> str:
    # bcrypt is deliberately slow and salts each hash, so leaked hashes are hard to crack.
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        bcrypt.checkpw(password.encode(), _DUMMY_HASH)  # same work, always False
        return False
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:  # not a bcrypt hash (e.g. the seeded demo user's "!")
        return False


def create_access_token(user_id: int) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),  # who the token is for (JWT wants a string)
        "iat": now,  # issued at
        "exp": now + timedelta(minutes=settings.access_token_minutes),  # expires at
        "jti": str(uuid.uuid4()),  # unique id, useful for logs and future blocklists
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(token: str) -> int:
    """Return the user id, or raise jwt.PyJWTError (expired, bad signature, garbage)."""
    # Pinning algorithms stops the "alg: none" trick and algorithm-swap attacks.
    claims = jwt.decode(
        token, settings.jwt_secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]}
    )
    return int(claims["sub"])


def hash_token(raw: str) -> str:
    # SHA-256 (fast) is fine here: the token is 256 random bits, so there's nothing to guess.
    return hashlib.sha256(raw.encode()).hexdigest()


def new_refresh_token() -> tuple[str, str]:
    """Return (raw token for the cookie, hash for the database)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)
