"""Authentication, password hashing (scrypt), JWT verification, and SQLite user store."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.config import get_config

ROLE_VISITOR = "visiteur"
ROLE_ADMIN = "admin"
ROLE_AIRPORT = "responsable_aeroport"
ROLE_AIRLINE = "responsable_compagnie"
VALID_ROLES = {ROLE_VISITOR, ROLE_ADMIN, ROLE_AIRPORT, ROLE_AIRLINE}

_BEARER = HTTPBearer(auto_error=False)


def get_auth_connection() -> sqlite3.Connection:
    cfg = get_config()
    cfg.auth_db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(cfg.auth_db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    init_auth_db(conn)
    return conn


def init_auth_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            airport_code TEXT,
            operator_code TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


def hash_password(password: str) -> str:
    """Hash a password using Python's memory-hard scrypt KDF with random 16-byte salt."""
    if len(password) < 8:
        raise ValueError("Le mot de passe doit contenir au moins 8 caractères.")
    salt = os.urandom(16)
    n, r, p = 16384, 8, 1
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=32,
    )
    return (
        f"scrypt${n}${r}${p}$"
        f"{base64.b64encode(salt).decode('ascii')}$"
        f"{base64.b64encode(derived).decode('ascii')}"
    )


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification against a stored scrypt hash."""
    try:
        scheme, n_s, r_s, p_s, salt_b64, dk_b64 = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _get_jwt_secret() -> str:
    cfg = get_config()
    if cfg.jwt_secret:
        return cfg.jwt_secret
    secret_file = cfg.project_root / "backend" / ".jwt_secret"
    if secret_file.exists():
        secret = secret_file.read_text(encoding="utf-8").strip()
        if len(secret) >= 32:
            return secret
    generated = secrets.token_urlsafe(48)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


def create_access_token(user: dict[str, Any]) -> tuple[str, str]:
    """Create a signed JWT token with explicit expiration timestamp."""
    cfg = get_config()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=cfg.jwt_expire_minutes)
    payload = {
        "sub": str(user["id"]),
        "username": user["username"],
        "role": user["role"],
        "airport_code": user.get("airport_code"),
        "operator_code": user.get("operator_code"),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, _get_jwt_secret(), algorithm=cfg.jwt_algorithm)
    return token, exp.isoformat()


def decode_access_token(token: str) -> dict[str, Any]:
    cfg = get_config()
    try:
        return jwt.decode(token, _get_jwt_secret(), algorithms=[cfg.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expirée. Veuillez vous reconnecter.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Jeton d'authentification invalide.",
        ) from exc


def _load_active_user_by_id(user_id: int) -> dict[str, Any] | None:
    conn = get_auth_connection()
    try:
        row = conn.execute(
            """
            SELECT id, username, email, full_name, role, airport_code, operator_code,
                   is_active, created_at, updated_at
            FROM users
            WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
        if not row:
            return None
        user = dict(row)
        user["is_active"] = bool(user["is_active"])
        return user
    finally:
        conn.close()


def get_optional_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_BEARER),
) -> dict[str, Any] | None:
    if creds is None or not creds.credentials:
        return None
    payload = decode_access_token(creds.credentials)
    user = _load_active_user_by_id(int(payload["sub"]))
    if user is None or not user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Compte inexistant ou désactivé.",
        )
    return user


def get_current_user(user: dict[str, Any] | None = Depends(get_optional_user)) -> dict[str, Any]:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentification requise.",
        )
    return user


def require_roles(*allowed_roles: str):
    def _checker(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Accès refusé pour le rôle '{user['role']}'.",
            )
        return user

    return _checker
