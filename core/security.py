"""
TOOLSERA - Security, Authentication, RBAC, Rate Limiting & Activity Audit Log
"""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.parse

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS = {}  # ip -> [timestamps]
_RATE_MAX_KEYS = 2048
RATE_WINDOW_SEC = 300
RATE_MAX_ATTEMPTS = 10


def get_client_ip(headers, client_address=None):
    fwd = headers.get("X-Forwarded-For", "").split(",")[0].strip()
    if fwd:
        return fwd[:64]
    if client_address and len(client_address) >= 1:
        return str(client_address[0])[:64]
    return "127.0.0.1"


def _prune_buckets_locked(now, window_sec):
    stale = [k for k, ts_list in _RATE_BUCKETS.items() if not ts_list or now - ts_list[-1] >= window_sec]
    for k in stale:
        _RATE_BUCKETS.pop(k, None)
    while len(_RATE_BUCKETS) > _RATE_MAX_KEYS:
        _RATE_BUCKETS.pop(next(iter(_RATE_BUCKETS)), None)


def check_rate_limit(key, max_hits=RATE_MAX_ATTEMPTS, window_sec=RATE_WINDOW_SEC):
    now = time.time()
    with _RATE_LOCK:
        hist = [ts for ts in _RATE_BUCKETS.get(key, []) if now - ts < window_sec]
        if hist:
            _RATE_BUCKETS[key] = hist
        else:
            _RATE_BUCKETS.pop(key, None)
        return len(hist) < max_hits


def record_failed_attempt(key, window_sec=RATE_WINDOW_SEC):
    now = time.time()
    with _RATE_LOCK:
        hist = [ts for ts in _RATE_BUCKETS.get(key, []) if now - ts < window_sec]
        hist.append(now)
        _RATE_BUCKETS[key] = hist
        if len(_RATE_BUCKETS) > _RATE_MAX_KEYS:
            _prune_buckets_locked(now, window_sec)


def clear_attempts(key):
    with _RATE_LOCK:
        _RATE_BUCKETS.pop(key, None)


def get_session_secret(conn):
    env_sec = os.environ.get("CMS_SESSION_SECRET", "").strip()
    if env_sec:
        return env_sec
    row = conn.execute("SELECT value FROM global_settings WHERE key = 'cms_session_secret'").fetchone()
    if row and row["value"]:
        return row["value"]
    new_sec = secrets.token_hex(32)
    conn.execute(
        "INSERT OR REPLACE INTO global_settings (key, value, group_name, is_secret, updated_at) VALUES (?, ?, 'system', 1, ?)",
        ("cms_session_secret", new_sec, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
    )
    conn.commit()
    return new_sec


def _b64e(b):
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _b64d(s):
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode((s + pad).encode("ascii"))


def create_session_token(conn, user_row, ttl_sec=86400):
    secret = get_session_secret(conn).encode("utf-8")
    payload = {
        "uid": user_row["id"],
        "username": user_row["username"],
        "csrf": secrets.token_hex(12),
        "exp": int(time.time()) + ttl_sec,
    }
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64e(hmac.new(secret, body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}", payload["csrf"]


def verify_session_token(conn, token):
    try:
        if not token or "." not in token:
            return None
        body, sig = token.split(".", 1)
        secret = get_session_secret(conn).encode("utf-8")
        expected = _b64e(hmac.new(secret, body.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(_b64d(body).decode("utf-8"))
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None


def load_user_with_permissions(conn, user_id=None, username=None):
    if user_id is not None:
        row = conn.execute(
            "SELECT u.*, r.slug AS role_slug, r.name AS role_name FROM admin_users u JOIN roles r ON r.id = u.role_id WHERE u.id = ? AND u.is_active = 1",
            (user_id,),
        ).fetchone()
    elif username:
        row = conn.execute(
            "SELECT u.*, r.slug AS role_slug, r.name AS role_name FROM admin_users u JOIN roles r ON r.id = u.role_id WHERE u.username = ? AND u.is_active = 1",
            (username,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT u.*, r.slug AS role_slug, r.name AS role_name FROM admin_users u JOIN roles r ON r.id = u.role_id WHERE r.slug = 'super_admin' AND u.is_active = 1 ORDER BY u.id ASC LIMIT 1"
        ).fetchone()
    if not row:
        return None
    perms = {
        r["code"]
        for r in conn.execute(
            "SELECT p.code FROM permissions p JOIN role_permissions rp ON rp.permission_id = p.id WHERE rp.role_id = ?",
            (row["role_id"],),
        ).fetchall()
    }
    u = dict(row)
    u.pop("password_hash", None)
    u["permissions"] = sorted(list(perms))
    return u


def _extract_token(headers, path=""):
    auth = headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth.split(" ", 1)[1].strip()
    cookie_hdr = headers.get("Cookie", "")
    for part in cookie_hdr.split(";"):
        if "=" in part:
            k, v = part.strip().split("=", 1)
            if k == "toolsera_admin_session":
                return urllib.parse.unquote(v)
    return ""


def verify_csrf_for_session(headers, user):
    """Require valid X-CSRF-Token whenever a state-changing request relies solely on the session cookie."""
    if user and user.get("auth_mode") == "session":
        auth_hdr = headers.get("Authorization", "").strip()
        if not auth_hdr:
            hdr_csrf = headers.get("X-CSRF-Token", "").strip()
            expected_csrf = user.get("csrf_token", "")
            if not hdr_csrf or not expected_csrf or not secrets.compare_digest(hdr_csrf, expected_csrf):
                return False
    return True


def authenticate_request(conn, headers, path=""):
    tok = _extract_token(headers, path)
    if not tok:
        return None

    # 1. Signed HMAC Session Token
    payload = verify_session_token(conn, tok)
    if payload:
        user = load_user_with_permissions(conn, user_id=payload.get("uid"))
        if user:
            user["auth_mode"] = "session"
            user["csrf_token"] = payload.get("csrf", "")
            return user

    # 2. Admin Access Token / Env Token compatibility (authenticates as primary Super Admin if active)
    legacy_tok = os.environ.get("ADMIN_TOKEN", "toolsera_admin_2026")
    if secrets.compare_digest(tok, legacy_tok):
        user = load_user_with_permissions(conn)
        if user:
            user["auth_mode"] = "access_token"
            return user
    return None


def has_permission(user, perm_code):
    if not user:
        return False
    if user.get("role_slug") == "super_admin":
        return True
    return perm_code in set(user.get("permissions") or [])


def log_activity(conn, user, action, entity_type="", entity_id="", details=None, ip=""):
    try:
        conn.execute(
            "INSERT INTO activity_logs (user_id, username, action, entity_type, entity_id, details_json, ip_address, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user.get("id") if user else None,
                user.get("username", "system") if user else "system",
                action,
                entity_type,
                str(entity_id or ""),
                json.dumps(details or {}, ensure_ascii=False),
                ip,
                time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            ),
        )
    except Exception:
        pass


def validate_safe_upload(filename, data_bytes, max_bytes=5 * 1024 * 1024):
    if not filename or not data_bytes:
        return False, "Missing file data", None
    if len(data_bytes) > max_bytes:
        return False, f"File exceeds 5MB limit ({len(data_bytes)} bytes)", None
    base = os.path.basename(filename)
    stem, ext = os.path.splitext(base.lower())
    allowed = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
    if ext not in allowed:
        return False, f"Unsupported image type '{ext}'. Allowed: {', '.join(sorted(allowed))}", None
    clean_stem = re.sub(r"[^a-z0-9\-_]+", "-", stem).strip("-") or "upload"
    clean_name = f"{clean_stem}-{secrets.token_hex(3)}{ext}"
    if ext == ".svg":
        txt = data_bytes.decode("utf-8", errors="ignore")
        txt = re.sub(r"<\s*script[^>]*>.*?<\s*/\s*script\s*>", "", txt, flags=re.I | re.S)
        txt = re.sub(r"""\s+on[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", "", txt, flags=re.I)
        data_bytes = txt.encode("utf-8")
    return True, clean_name, data_bytes
