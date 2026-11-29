"""Authentication and cryptographic security utilities for TraceLens.

Provides:
- Argon2id password hashing and constant-time verification.
- Cryptographically secure session token generation and SHA-256 token hashing.
- Ingestion key generation, prefix extraction, and SHA-256 hashing.
"""

from __future__ import annotations

import hashlib
import secrets
from typing import Tuple

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError

# Initialize Argon2id password hasher with production parameters
_ph = PasswordHasher(
    time_cost=3,
    memory_cost=65536,  # 64 MiB
    parallelism=4,
    hash_len=32,
    salt_len=16,
)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _ph.hash(password)


def verify_password(password_hash: str, candidate_password: str) -> bool:
    """Verify a candidate password against an Argon2id hash in constant time."""
    try:
        return _ph.verify(password_hash, candidate_password)
    except (VerifyMismatchError, VerificationError):
        return False
    except Exception:
        return False


def generate_session_token() -> Tuple[str, str]:
    """Generate a raw session token and its SHA-256 hash for database storage.

    Returns:
        (raw_token, token_hash)
        The raw_token is returned to the client in an HttpOnly cookie.
        Only the token_hash is persisted in the database.
    """
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token(raw_token)
    return raw_token, token_hash


def hash_token(token: str) -> str:
    """Hash an opaque token using SHA-256."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_ingestion_key() -> Tuple[str, str, str]:
    """Generate a raw ingestion key, display prefix, and storage hash.

    Format: tl_live_<32 random urlsafe chars>
    Returns:
        (raw_key, key_prefix, key_hash)
    """
    random_part = secrets.token_urlsafe(24)
    raw_key = f"tl_live_{random_part}"
    key_prefix = raw_key[:12]  # e.g., "tl_live_abc1"
    key_hash = hash_token(raw_key)
    return raw_key, key_prefix, key_hash
