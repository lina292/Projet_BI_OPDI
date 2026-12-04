"""User and role management service backed by SQLite (separate from DuckDB)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status

from backend.auth import (
    ROLE_ADMIN,
    ROLE_AIRLINE,
    ROLE_AIRPORT,
    ROLE_VISITOR,
    VALID_ROLES,
    create_access_token,
    get_auth_connection,
    hash_password,
    verify_password,
)
from backend.db import cached, query_all


def _sanitize_user(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    d.pop("password_hash", None)
    d["is_active"] = bool(d.get("is_active", 1))
    return d


def _validate_role_scope(
    role: str, airport_code: str | None, operator_code: str | None
) -> tuple[str | None, str | None]:
    if role not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Rôle invalide. Rôles autorisés : {', '.join(sorted(VALID_ROLES))}",
        )
    ap = (airport_code or "").strip().upper() or None
    op = (operator_code or "").strip().upper() or None

    if role == ROLE_AIRPORT:
        if not ap:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Un code aéroport (ex. EGLL) est obligatoire pour le rôle Responsable d'aéroport.",
            )
        op = None
    elif role == ROLE_AIRLINE:
        if not op:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Un code opérateur (ex. RYR) est obligatoire pour le rôle Responsable de compagnie aérienne.",
            )
        ap = None
    else:
        ap = None
        op = None
    return ap, op


def get_bootstrap_status() -> dict[str, Any]:
    conn = get_auth_connection()
    try:
        total = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        admins = conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = ? AND is_active = 1", (ROLE_ADMIN,)
        ).fetchone()[0]
        return {
            "needs_bootstrap": total == 0,
            "total_users": total,
            "active_admins": admins,
        }
    finally:
        conn.close()


def bootstrap_first_admin(
    username: str, email: str, full_name: str, password: str
) -> dict[str, Any]:
    """Create the initial administrator ONLY when zero users exist in auth.db."""
    conn = get_auth_connection()
    try:
        total = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if total > 0:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="L'initialisation a déjà été effectuée. Connectez-vous en tant qu'administrateur.",
            )
        clean_user = username.strip()
        clean_email = email.strip().lower()
        clean_name = full_name.strip() or clean_user
        if not clean_user or not clean_email:
            raise HTTPException(status_code=400, detail="Identifiant et email obligatoires.")
        try:
            pw_hash = hash_password(password)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        now = datetime.now(timezone.utc).isoformat()
        cur = conn.execute(
            """
            INSERT INTO users (username, email, full_name, password_hash, role, airport_code, operator_code, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, NULL, NULL, 1, ?, ?)
            """,
            (clean_user, clean_email, clean_name, pw_hash, ROLE_ADMIN, now, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        user = _sanitize_user(row)
        token, exp = create_access_token(user)
        return {"user": user, "access_token": token, "expires_at": exp, "token_type": "bearer"}
    finally:
        conn.close()


def authenticate_user(identifier: str, password: str) -> dict[str, Any]:
    """Verify username or email + password and issue a signed JWT."""
    clean_id = identifier.strip()
    if not clean_id or not password:
        raise HTTPException(status_code=400, detail="Identifiant et mot de passe requis.")

    conn = get_auth_connection()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ? OR email = ?",
            (clean_id, clean_id),
        ).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Identifiant ou mot de passe incorrect.",
            )
        if not bool(row["is_active"]):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Ce compte a été désactivé par un administrateur.",
            )
        user = _sanitize_user(row)
        token, exp = create_access_token(user)
        return {"user": user, "access_token": token, "expires_at": exp, "token_type": "bearer"}
    finally:
        conn.close()


def list_users() -> list[dict[str, Any]]:
    conn = get_auth_connection()
    try:
        rows = conn.execute(
            "SELECT id, username, email, full_name, role, airport_code, operator_code, is_active, created_at, updated_at FROM users ORDER BY id ASC"
        ).fetchall()
        return [_sanitize_user(r) for r in rows]
    finally:
        conn.close()


def create_user(
    username: str,
    email: str,
    full_name: str,
    password: str,
    role: str,
    airport_code: str | None = None,
    operator_code: str | None = None,
) -> dict[str, Any]:
    ap, op = _validate_role_scope(role, airport_code, operator_code)
    clean_user = username.strip()
    clean_email = email.strip().lower()
    clean_name = full_name.strip() or clean_user
    if not clean_user or not clean_email:
        raise HTTPException(status_code=400, detail="Identifiant et email obligatoires.")
    try:
        pw_hash = hash_password(password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    now = datetime.now(timezone.utc).isoformat()
    conn = get_auth_connection()
    try:
        cur = conn.execute(
            """
            INSERT INTO users (username, email, full_name, password_hash, role, airport_code, operator_code, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (clean_user, clean_email, clean_name, pw_hash, role, ap, op, now, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _sanitize_user(row)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cet identifiant ou cet email existe déjà.",
        ) from exc
    finally:
        conn.close()


def update_user(
    user_id: int,
    *,
    acting_admin_id: int,
    full_name: str | None = None,
    role: str | None = None,
    airport_code: str | None = None,
    operator_code: str | None = None,
    is_active: bool | None = None,
    password: str | None = None,
) -> dict[str, Any]:
    conn = get_auth_connection()
    try:
        existing = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Utilisateur introuvable.")

        next_role = role if role is not None else existing["role"]
        next_ap = airport_code if airport_code is not None else existing["airport_code"]
        next_op = operator_code if operator_code is not None else existing["operator_code"]
        next_ap, next_op = _validate_role_scope(next_role, next_ap, next_op)
        next_name = full_name.strip() if full_name is not None else existing["full_name"]
        next_active = existing["is_active"] if is_active is None else (1 if is_active else 0)

        if user_id == acting_admin_id and (next_active == 0 or next_role != ROLE_ADMIN):
            raise HTTPException(
                status_code=400,
                detail="Un administrateur ne peut pas désactiver ni rétrograder son propre compte.",
            )

        next_hash = existing["password_hash"]
        if password:
            try:
                next_hash = hash_password(password)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            UPDATE users
            SET full_name = ?, role = ?, airport_code = ?, operator_code = ?,
                is_active = ?, password_hash = ?, updated_at = ?
            WHERE id = ?
            """,
            (next_name, next_role, next_ap, next_op, next_active, next_hash, now, user_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _sanitize_user(updated)
    finally:
        conn.close()


def get_available_scopes() -> dict[str, list[dict[str, str]]]:
    """List top active airport codes and operator codes from DuckDB to help admin assign scopes."""

    def _load() -> dict[str, list[dict[str, str]]]:
        airports = query_all(
            """
            SELECT m.airport_code AS code, a.airport_name AS name, a.country
            FROM dbt_analytics_marts.mart_airport_daily_kpis m
            JOIN main.dim_airport a ON m.airport_code = a.airport_code
            GROUP BY m.airport_code, a.airport_name, a.country
            ORDER BY SUM(m.total_movements) DESC
            LIMIT 150
            """
        )
        operators = query_all(
            """
            SELECT o.operator_code AS code, COUNT(*)::BIGINT AS flights
            FROM main.fact_flights f
            JOIN main.dim_operator o ON f.operator_key = o.operator_key
            WHERE o.operator_code IS NOT NULL AND o.operator_code <> '-'
            GROUP BY o.operator_code
            ORDER BY flights DESC
            LIMIT 150
            """
        )
        return {
            "airports": [
                {"code": r["code"], "label": f"{r['code']} — {r['name']} ({r['country']})"}
                for r in airports
            ],
            "operators": [
                {"code": r["code"], "label": f"{r['code']} ({r['flights']} vols)"}
                for r in operators
            ],
            "roles": [
                {"code": ROLE_ADMIN, "label": "Administrateur"},
                {"code": ROLE_AIRPORT, "label": "Responsable d'aéroport"},
                {"code": ROLE_AIRLINE, "label": "Responsable de compagnie aérienne"},
                {"code": ROLE_VISITOR, "label": "Visiteur"},
            ],
        }

    return cached("auth_available_scopes", 600, _load)
