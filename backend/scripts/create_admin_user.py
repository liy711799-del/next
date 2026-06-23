#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path


def _load_gateway_modules():
    """
    Reuse Gateway auth/user store implementation.
    This script is kept under backend/scripts for README compatibility.
    """
    repo_root = Path(__file__).resolve().parents[2]
    gateway_root = repo_root / "gateway"
    if not gateway_root.exists():
        raise RuntimeError(f"gateway_not_found: {gateway_root}")

    sys.path.insert(0, str(gateway_root))
    try:
        from app.auth import hash_password  # type: ignore
        from app.db.user_store import user_store  # type: ignore
        from app.settings import settings  # type: ignore
    except Exception as e:
        raise RuntimeError(f"import_gateway_modules_failed: {e}") from e
    return hash_password, user_store, settings


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a user in auth.db (default: admin user)."
    )
    parser.add_argument("--username", required=True, help="Username")
    parser.add_argument("--password", required=True, help="Plain text password")

    parser.set_defaults(is_admin=True, is_active=True)
    parser.add_argument(
        "--admin",
        dest="is_admin",
        action="store_true",
        help="Create as admin user (default: true)",
    )
    parser.add_argument(
        "--no-admin",
        dest="is_admin",
        action="store_false",
        help="Create as non-admin user",
    )
    parser.add_argument(
        "--inactive",
        dest="is_active",
        action="store_false",
        help="Create as inactive user",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    username = (args.username or "").strip()
    password = args.password or ""

    if not username:
        print("ERROR: username cannot be empty", file=sys.stderr)
        return 2
    if not password:
        print("ERROR: password cannot be empty", file=sys.stderr)
        return 2

    hash_password, user_store, settings = _load_gateway_modules()

    try:
        user = user_store.create_user(
            user_id=str(uuid.uuid4()),
            username=username,
            hashed_password=hash_password(password),
            is_admin=bool(args.is_admin),
            is_active=bool(args.is_active),
        )
    except ValueError as e:
        if str(e) == "username_taken":
            print(f"ERROR: username already exists: {username}", file=sys.stderr)
            return 1
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"ERROR: failed to create user: {e}", file=sys.stderr)
        return 1

    print("✅ 用户创建成功")
    print(f"username: {user.username}")
    print(f"is_admin: {user.is_admin}")
    print(f"is_active: {user.is_active}")
    print(f"auth_db: {Path(settings.atoms_data_root) / 'auth.db'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
