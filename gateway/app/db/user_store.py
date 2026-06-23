from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from ..settings import settings
from .migrate import migrate


def _now_iso() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _auth_db_path() -> Path:
    root = Path(settings.atoms_data_root)
    return root / "auth.db"


@dataclass(frozen=True)
class UserRecord:
    id: str
    username: str
    hashed_password: str
    is_admin: bool
    is_active: bool
    created_at: str


class UserStore:
    def _connect(self) -> sqlite3.Connection:
        db_path = _auth_db_path()
        migrate(db_path)
        con = sqlite3.connect(str(db_path))
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON;")
        return con

    def create_user(self, *, user_id: str, username: str, hashed_password: str, is_admin: bool = False, is_active: bool = True) -> UserRecord:
        con = self._connect()
        try:
            # enforce unique username
            existing = con.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if existing is not None:
                raise ValueError("username_taken")
            created_at = _now_iso()
            con.execute(
                """
                INSERT INTO users (id, username, hashed_password, is_admin, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, username, hashed_password, int(is_admin), int(is_active), created_at),
            )
            con.commit()
            return UserRecord(
                id=user_id,
                username=username,
                hashed_password=hashed_password,
                is_admin=bool(is_admin),
                is_active=bool(is_active),
                created_at=created_at,
            )
        finally:
            con.close()

    def get_user_by_username(self, *, username: str) -> UserRecord | None:
        con = self._connect()
        try:
            row = con.execute(
                "SELECT id, username, hashed_password, is_admin, is_active, created_at FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            if row is None:
                return None
            return UserRecord(
                id=str(row["id"]),
                username=str(row["username"]),
                hashed_password=str(row["hashed_password"]),
                is_admin=bool(row["is_admin"]),
                is_active=bool(row["is_active"]),
                created_at=str(row["created_at"]),
            )
        finally:
            con.close()

    def get_user_by_id(self, *, user_id: str) -> UserRecord | None:
        con = self._connect()
        try:
            row = con.execute(
                "SELECT id, username, hashed_password, is_admin, is_active, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if row is None:
                return None
            return UserRecord(
                id=str(row["id"]),
                username=str(row["username"]),
                hashed_password=str(row["hashed_password"]),
                is_admin=bool(row["is_admin"]),
                is_active=bool(row["is_active"]),
                created_at=str(row["created_at"]),
            )
        finally:
            con.close()

    def list_users(self, *, limit: int = 200) -> list[dict[str, Any]]:
        con = self._connect()
        try:
            rows = con.execute(
                "SELECT id, username, is_admin, is_active, created_at FROM users ORDER BY created_at ASC LIMIT ?",
                (int(limit),),
            ).fetchall()
            return [
                {
                    "id": str(r["id"]),
                    "username": str(r["username"]),
                    "is_admin": bool(r["is_admin"]),
                    "is_active": bool(r["is_active"]),
                    "created_at": str(r["created_at"]),
                }
                for r in rows
            ]
        finally:
            con.close()

    def set_user_active(self, *, user_id: str, is_active: bool) -> None:
        con = self._connect()
        try:
            cur = con.execute("UPDATE users SET is_active = ? WHERE id = ?", (int(is_active), user_id))
            if cur.rowcount == 0:
                raise KeyError("user_not_found")
            con.commit()
        finally:
            con.close()

    def set_user_admin(self, *, user_id: str, is_admin: bool) -> None:
        con = self._connect()
        try:
            cur = con.execute("UPDATE users SET is_admin = ? WHERE id = ?", (int(is_admin), user_id))
            if cur.rowcount == 0:
                raise KeyError("user_not_found")
            con.commit()
        finally:
            con.close()


user_store = UserStore()
