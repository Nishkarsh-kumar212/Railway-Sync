"""Password hashing (scrypt) and MySQL-backed session authentication."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Any, Optional

from fastapi import Request, Response

from app import config, queries


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1, dklen=64)
    return f"{salt}:{digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or ":" not in stored_hash:
        return False
    salt, key_hex = stored_hash.split(":", 1)
    try:
        expected = bytes.fromhex(key_hex)
    except ValueError:
        return False
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1, dklen=len(expected))
    return hmac.compare_digest(expected, derived)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def extract_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return request.cookies.get(config.SESSION_COOKIE_NAME)


def create_session(cur, user_id: int) -> tuple[str, datetime]:
    raw_token = secrets.token_hex(32)
    expires_at = datetime.now() + timedelta(hours=config.SESSION_DURATION_HOURS)
    cur.execute(queries.INSERT_SESSION, (hash_token(raw_token), user_id, expires_at))
    return raw_token, expires_at


def delete_session(cur, token: Optional[str]) -> None:
    if token:
        cur.execute(queries.DELETE_SESSION, (hash_token(token),))


def get_current_user(cur, request: Request) -> Optional[dict[str, Any]]:
    token = extract_token(request)
    if not token:
        return None
    token_hash = hash_token(token)
    cur.execute(queries.GET_SESSION_USER, (token_hash,))
    row = cur.fetchone()
    if not row:
        return None
    expires_at = row["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at <= datetime.now():
        cur.execute(queries.DELETE_SESSION, (token_hash,))
        return None
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "email": row["email"],
        "phone": row["phone"],
        "role": row["role"],
        "created_at": row["created_at"],
    }


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=config.SESSION_COOKIE_NAME,
        value=token,
        max_age=config.SESSION_DURATION_HOURS * 3600,
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=config.SESSION_COOKIE_NAME, path="/")
