import os
import sqlite3
from functools import wraps
from typing import Optional

from flask import jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


USER_DB_PATH = os.getenv("USER_DB_PATH", os.path.join("data", "users.sqlite3"))


def get_user_db():
    os.makedirs(os.path.dirname(USER_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(USER_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_user_db() -> None:
    with get_user_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_login TEXT
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)")


def create_user(username: str, email: str, password: str) -> Optional[str]:
    username = username.strip()
    email = email.strip()
    if len(username) < 3:
        return "用户名至少需要 3 个字符"
    if len(password) < 6:
        return "密码至少需要 6 个字符"
    if "@" not in email:
        return "请输入有效邮箱"

    try:
        with get_user_db() as conn:
            conn.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                (username, email, generate_password_hash(password)),
            )
    except sqlite3.IntegrityError:
        return "用户名已存在"
    return None


def authenticate_user(username: str, password: str):
    with get_user_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            return None
        conn.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?", (user["id"],))
        return dict(user)


def get_user_by_id(user_id: int):
    with get_user_db() as conn:
        user = conn.execute(
            "SELECT id, username, email, created_at, last_login FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return dict(user) if user else None


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("user_id"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view
