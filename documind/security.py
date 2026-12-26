"""Persistent authentication, roles, document grants, and audit events.

The first administrator is provisioned only from DOCUMIND_ADMIN_PASSWORD.
No default credentials or public self-registration are provided.
"""
import os, sqlite3, hashlib, hmac, secrets
from pathlib import Path
from datetime import datetime, timezone


def _db_path():
    root = Path(os.getenv("DOCUMIND_DATA_DIR", "data"))
    root.mkdir(parents=True, exist_ok=True)
    return root / "documind_security.sqlite3"


def _connect():
    con = sqlite3.connect(_db_path(), timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
    return salt.hex(), digest.hex()


def _audit(actor, action, target="", detail=""):
    with _connect() as con:
        con.execute("INSERT INTO audit_log(ts,actor,action,target,detail) VALUES(?,?,?,?,?)",
                    (datetime.now(timezone.utc).isoformat(), actor or "anonymous", action, str(target), str(detail)[:1000]))


def init_security():
    with _connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          username TEXT PRIMARY KEY COLLATE NOCASE,
          salt TEXT NOT NULL, password_hash TEXT NOT NULL,
          role TEXT NOT NULL CHECK(role IN ('admin','member')),
          active INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL, created_by TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS document_grants(
          document_id TEXT NOT NULL, username TEXT NOT NULL COLLATE NOCASE,
          permission TEXT NOT NULL CHECK(permission IN ('viewer','editor')),
          granted_by TEXT NOT NULL, created_at TEXT NOT NULL,
          PRIMARY KEY(document_id,username),
          FOREIGN KEY(username) REFERENCES users(username) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS audit_log(
          id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,
          actor TEXT NOT NULL, action TEXT NOT NULL, target TEXT, detail TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts);
        """)
    # Safe bootstrap: environment secret required, and only create if no admin exists.
    initial = os.getenv("DOCUMIND_ADMIN_PASSWORD", "")
    if initial:
        with _connect() as con:
            exists = con.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone()
            if not exists:
                create_user("admin", initial, "admin", "system")


def create_user(username, password, role="member", actor="admin"):
    username = (username or "").strip()
    if not (3 <= len(username) <= 40) or not username.replace("_", "").replace("-", "").isalnum():
        raise ValueError("Username must be 3–40 letters, numbers, underscores or hyphens.")
    if len(password or "") < 10:
        raise ValueError("Password must contain at least 10 characters.")
    if role not in {"admin", "member"}:
        raise ValueError("Role must be admin or member.")
    salt, digest = _hash_password(password)
    with _connect() as con:
        con.execute("INSERT INTO users(username,salt,password_hash,role,active,created_at,created_by) VALUES(?,?,?,?,1,?,?)",
                    (username, salt, digest, role, datetime.now(timezone.utc).isoformat(), actor))
    _audit(actor, "account_created", username, role)
    return {"username": username, "role": role}


def login(username, password):
    init_security()
    with _connect() as con:
        row = con.execute("SELECT * FROM users WHERE username=? COLLATE NOCASE", ((username or "").strip(),)).fetchone()
    if not row or not row["active"]:
        _audit(username or "anonymous", "login_failed", username or "", "unknown or inactive account")
        return None
    _, digest = _hash_password(password or "", bytes.fromhex(row["salt"]))
    if not hmac.compare_digest(digest, row["password_hash"]):
        _audit(row["username"], "login_failed", row["username"], "invalid password")
        return None
    user = {"username": row["username"], "role": row["role"]}
    _audit(user["username"], "login_success", user["username"])
    return user


def get_user(username):
    init_security()
    with _connect() as con:
        row = con.execute("SELECT username,role,active FROM users WHERE username=? COLLATE NOCASE", (username,)).fetchone()
    if not row or not row["active"]: return None
    return {"username": row["username"], "role": row["role"]}


def list_users(actor):
    require_admin(actor)
    with _connect() as con:
        return [dict(r) for r in con.execute("SELECT username,role,active,created_at,created_by FROM users ORDER BY username")]


def set_user_active(username, active, actor):
    require_admin(actor)
    if username.lower() == actor["username"].lower() and not active:
        raise ValueError("You cannot deactivate your own active admin account.")
    with _connect() as con:
        cur = con.execute("UPDATE users SET active=? WHERE username=? COLLATE NOCASE", (1 if active else 0, username))
        if not cur.rowcount: raise ValueError("User not found.")
    _audit(actor["username"], "account_activated" if active else "account_deactivated", username)


def require_admin(user):
    if not user or user.get("role") != "admin": raise PermissionError("Administrator access required.")


def grant_document(document_id, username, permission, actor):
    require_admin(actor)
    if permission not in {"viewer", "editor"}: raise ValueError("Permission must be viewer or editor.")
    with _connect() as con:
        target = con.execute("SELECT username,active FROM users WHERE username=? COLLATE NOCASE", (username,)).fetchone()
        if not target or not target["active"]: raise ValueError("Select an active user.")
        con.execute("INSERT INTO document_grants(document_id,username,permission,granted_by,created_at) VALUES(?,?,?,?,?) "
                    "ON CONFLICT(document_id,username) DO UPDATE SET permission=excluded.permission,granted_by=excluded.granted_by,created_at=excluded.created_at",
                    (document_id, target["username"], permission, actor["username"], datetime.now(timezone.utc).isoformat()))
    _audit(actor["username"], "document_shared", document_id, f"{target['username']}:{permission}")


def revoke_document(document_id, username, actor):
    require_admin(actor)
    with _connect() as con:
        con.execute("DELETE FROM document_grants WHERE document_id=? AND username=? COLLATE NOCASE", (document_id, username))
    _audit(actor["username"], "document_share_revoked", document_id, username)


def revoke_all_grants(document_id):
    """Internal cleanup after an already-authorised document deletion."""
    init_security()
    with _connect() as con:
        con.execute("DELETE FROM document_grants WHERE document_id=?", (document_id,))


def document_permission(document_id, user):
    if not user: return None
    if user.get("role") == "admin": return "admin"
    with _connect() as con:
        row = con.execute("SELECT permission FROM document_grants WHERE document_id=? AND username=? COLLATE NOCASE", (document_id, user["username"])).fetchone()
    return row["permission"] if row else None


def audit_event(actor, action, target="", detail=""):
    _audit(actor.get("username") if isinstance(actor, dict) else actor, action, target, detail)


def audit_events(actor, limit=200):
    require_admin(actor)
    with _connect() as con:
        return [dict(r) for r in con.execute("SELECT ts,actor,action,target,detail FROM audit_log ORDER BY id DESC LIMIT ?", (max(1,min(int(limit),1000)),))]


def current_user():
    return None  # Streamlit owns the session; app revalidates via get_user().


def logout(user=None):
    if user: _audit(user.get("username"), "logout", user.get("username"))


def can_access(doc, user):
    if not user: return False
    if user.get("role") == "admin" or doc.get("owner", "").lower() == user.get("username", "").lower(): return True
    return document_permission(doc.get("id", ""), user) is not None


def document_grants(document_id, actor):
    require_admin(actor)
    with _connect() as con:
        return [dict(r) for r in con.execute("SELECT username,permission,granted_by,created_at FROM document_grants WHERE document_id=? ORDER BY username", (document_id,))]


def reset_password(username, new_password, actor):
    require_admin(actor)
    if len(new_password or "") < 10:
        raise ValueError("Password must contain at least 10 characters.")
    salt, digest = _hash_password(new_password)
    with _connect() as con:
        cur = con.execute("UPDATE users SET salt=?,password_hash=? WHERE username=? COLLATE NOCASE", (salt,digest,username))
        if not cur.rowcount: raise ValueError("User not found.")
    _audit(actor["username"], "password_reset", username, "administrator reset")
