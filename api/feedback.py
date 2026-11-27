"""TOOLSERA - SQLite-Backed Feedback & Support API with Unified RBAC Authentication"""

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from http.server import BaseHTTPRequestHandler
import json
import os
import secrets
import smtplib
import sys
import threading
import time
import urllib.parse

_CUR_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_CUR_DIR)
for _p in (_ROOT_DIR, _CUR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core import cms_engine, db, security

DATA_DIR = os.path.join(_ROOT_DIR, "data")
OWNER_EMAIL = "adeelahmed3376@gmail.com"
ALLOWED_STATUSES = ("New", "Reviewed", "Resolved")


def log_notification(entry, note=""):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        log_file = os.path.join(DATA_DIR, "feedback_notifications.log")
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"[{entry.get('date')}] ID:{entry.get('id')} | Rating:{entry.get('rating')} | Note: {note}\n")
    except Exception:
        pass


def _send_email_async(entry):
    smtp_host = os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("SMTP_PORT", 587))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_pass = os.environ.get("SMTP_PASS")

    if not (smtp_host and smtp_user and smtp_pass):
        log_notification(entry, "Local SQLite log recorded (SMTP not configured)")
        return

    subject = f"[TOOLSERA Feedback] ({str(entry.get('category', 'General')).upper()}) - {entry.get('subject', 'New Feedback')}"
    body = (
        f"Hello Adeel,\n\nYou received new feedback on TOOLSERA:\n"
        f"ID: {entry.get('id')} | Date: {entry.get('date')}\n"
        f"From: {entry.get('name')} ({entry.get('email')})\n"
        f"Category: {entry.get('category')} | Rating: {entry.get('rating')}/5\n"
        f"Subject: {entry.get('subject')}\n\n{entry.get('message')}\n"
    )
    try:
        msg = MIMEMultipart()
        msg["From"] = smtp_user
        msg["To"] = OWNER_EMAIL
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))
        server = smtplib.SMTP(smtp_host, smtp_port, timeout=10)
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.sendmail(smtp_user, OWNER_EMAIL, msg.as_string())
        server.quit()
    except Exception as exc:
        log_notification(entry, str(exc))


def _query_feedback_stats_and_rows(conn):
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT id, timestamp, date, name, email, subject, category, rating, message, status, user_agent "
            "FROM feedbacks ORDER BY timestamp DESC, created_at DESC"
        ).fetchall()
    ]
    stats = {
        "total": len(rows),
        "new": sum(1 for r in rows if r.get("status") == "New"),
        "reviewed": sum(1 for r in rows if r.get("status") == "Reviewed"),
        "resolved": sum(1 for r in rows if r.get("status") == "Resolved"),
    }
    return stats, rows


class handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-CSRF-Token, X-Requested-With")
        self.end_headers()

    def _auth_admin(self, conn, perm_code, require_csrf=False):
        user = security.authenticate_request(conn, self.headers, self.path)
        if not user:
            self.send_json(401, {"success": False, "message": "Unauthorized. Admin authentication required."})
            return None
        if require_csrf and not security.verify_csrf_for_session(self.headers, user):
            self.send_json(403, {"success": False, "message": "CSRF token validation failed."})
            return None
        if not security.has_permission(user, perm_code):
            self.send_json(403, {"success": False, "message": f"Permission denied: requires '{perm_code}'."})
            return None
        return user

    def do_GET(self):
        cms_engine.ensure_db()
        parsed = urllib.parse.urlparse(self.path)
        req_path = parsed.path.rstrip("/")
        if req_path.startswith("/api/admin/feedback") or req_path in ("/api/feedback", "/api/feedback.php"):
            conn = db.get_conn()
            try:
                if not self._auth_admin(conn, "cms.view", require_csrf=False):
                    return
                stats, rows = _query_feedback_stats_and_rows(conn)
                self.send_json(200, {"success": True, "stats": stats, "feedbacks": rows})
                return
            finally:
                conn.close()
        self.send_json(404, {"success": False, "message": "Endpoint not found"})

    def do_POST(self):
        cms_engine.ensure_db()
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length > 256 * 1024:
            self.send_json(413, {"success": False, "message": "Request payload too large."})
            return
        post_data = self.rfile.read(content_length) if content_length > 0 else b"{}"
        try:
            payload = json.loads(post_data.decode("utf-8"))
        except Exception:
            payload = {}

        parsed = urllib.parse.urlparse(self.path)
        req_path = parsed.path.rstrip("/")
        ip = security.get_client_ip(self.headers, self.client_address)

        conn = db.get_conn()
        try:
            # Admin mutation routes
            if req_path.startswith("/api/admin/feedback") or payload.get("action") in ("update_status", "delete"):
                action = payload.get("action")
                perm = "cms.delete" if action == "delete" else "cms.edit"
                user = self._auth_admin(conn, perm, require_csrf=True)
                if not user:
                    return

                fb_id = (payload.get("id") or "").strip()
                if not fb_id:
                    self.send_json(400, {"success": False, "message": "Feedback ID is required."})
                    return

                now = db.utc_now()
                if action == "update_status":
                    new_status = (payload.get("status") or "Reviewed").strip()
                    if new_status not in ALLOWED_STATUSES:
                        self.send_json(400, {"success": False, "message": "Invalid feedback status."})
                        return
                    cur = conn.execute("UPDATE feedbacks SET status = ?, updated_at = ? WHERE id = ?", (new_status, now, fb_id))
                    if cur.rowcount == 0:
                        self.send_json(404, {"success": False, "message": "Feedback entry not found"})
                        return
                    security.log_activity(conn, user, "feedback.update_status", "feedbacks", fb_id, {"status": new_status}, ip)
                    conn.commit()
                    self.send_json(200, {"success": True, "message": f"Status updated to {new_status}"})
                    return

                if action == "delete":
                    cur = conn.execute("DELETE FROM feedbacks WHERE id = ?", (fb_id,))
                    if cur.rowcount == 0:
                        self.send_json(404, {"success": False, "message": "Feedback entry not found"})
                        return
                    security.log_activity(conn, user, "feedback.delete", "feedbacks", fb_id, {}, ip)
                    conn.commit()
                    self.send_json(200, {"success": True, "message": "Feedback entry deleted"})
                    return

                self.send_json(400, {"success": False, "message": "Unsupported feedback action."})
                return

            # Public visitor feedback submission (rate-limited)
            if not security.check_rate_limit(f"fb_{ip}", max_hits=15, window_sec=300):
                self.send_json(429, {"success": False, "message": "Too many submissions. Please wait a few minutes."})
                return
            security.record_failed_attempt(f"fb_{ip}", window_sec=300)

            message = (payload.get("message") or "").strip()
            if len(message) < 5:
                self.send_json(400, {"success": False, "message": "Please provide your message (minimum 5 characters)."})
                return

            unique_id = f"fb_{secrets.token_hex(4)}"
            ts_int = int(time.time())
            date_str = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
            now = db.utc_now()
            name = ((payload.get("name") or "").strip() or "Anonymous Visitor")[:120]
            email = ((payload.get("email") or "").strip() or "None provided")[:160]
            subject = ((payload.get("subject") or "").strip() or "General Feedback")[:200]
            category = ((payload.get("category") or "general").strip())[:60]
            try:
                rating = min(5, max(1, int(payload.get("rating", 5))))
            except Exception:
                rating = 5
            ua = self.headers.get("User-Agent", "")[:160]

            entry = {
                "id": unique_id,
                "timestamp": ts_int,
                "date": date_str,
                "name": name,
                "email": email,
                "subject": subject,
                "category": category,
                "rating": rating,
                "message": message[:2000],
                "status": "New",
                "user_agent": ua,
            }
            conn.execute(
                "INSERT INTO feedbacks (id, timestamp, date, name, email, subject, category, rating, message, status, user_agent, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'New', ?, ?, ?)",
                (unique_id, ts_int, date_str, name, email, subject, category, rating, message[:2000], ua, now, now),
            )
            conn.commit()
        finally:
            conn.close()

        threading.Thread(target=_send_email_async, args=(entry,), daemon=True).start()
        self.send_json(200, {
            "success": True,
            "id": unique_id,
            "message": "Thank you for helping us improve TOOLSERA! Your feedback has been received.",
        })

    def do_PATCH(self):
        self.do_POST()

    def do_DELETE(self):
        cms_engine.ensure_db()
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        fb_id = (params.get("id", [""])[0] or "").strip()
        ip = security.get_client_ip(self.headers, self.client_address)

        conn = db.get_conn()
        try:
            user = self._auth_admin(conn, "cms.delete", require_csrf=True)
            if not user:
                return
            if not fb_id:
                self.send_json(400, {"success": False, "message": "Feedback ID is required."})
                return
            cur = conn.execute("DELETE FROM feedbacks WHERE id = ?", (fb_id,))
            if cur.rowcount == 0:
                self.send_json(404, {"success": False, "message": "Feedback entry not found"})
                return
            security.log_activity(conn, user, "feedback.delete", "feedbacks", fb_id, {}, ip)
            conn.commit()
            self.send_json(200, {"success": True, "message": "Feedback entry deleted"})
        finally:
            conn.close()

    def send_json(self, status_code, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-CSRF-Token, X-Requested-With")
        self.end_headers()
        self.wfile.write(body)
