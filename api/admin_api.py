"""
TOOLSERA - Enterprise CMS & SEO Unified Admin REST API
Routes:
  /api/admin/auth/login
  /api/admin/auth/logout
  /api/admin/bootstrap
  /api/admin/pages
  /api/admin/seo
  /api/admin/keywords
  /api/admin/redirects
  /api/admin/menus
  /api/admin/faqs
  /api/admin/blog
  /api/admin/media
  /api/admin/settings
  /api/admin/notfound
  /api/admin/users
  /api/admin/audit
"""

import base64
from http.server import BaseHTTPRequestHandler
import json
import os
import re
import sys
import urllib.parse

_CUR_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_CUR_DIR)
for _p in (_ROOT_DIR, _CUR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core import blog_renderer, cms_engine, db, security, seo_audit

BASE_DIR = _ROOT_DIR
UPLOADS_DIR = os.path.join(BASE_DIR, "assets", "uploads")


def _send_json(h, code, data, extra_headers=None):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    h.send_response(code)
    h.send_header("Content-Type", "application/json; charset=utf-8")
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("X-Frame-Options", "SAMEORIGIN")
    h.send_header("Access-Control-Allow-Origin", "*")
    h.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
    h.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-CSRF-Token, X-Requested-With")
    if extra_headers:
        for k, v in extra_headers:
            h.send_header(k, v)
    h.end_headers()
    h.wfile.write(body)


def _read_json_body(h):
    length = int(h.headers.get("Content-Length", 0))
    if length <= 0:
        return {}
    if length > 12 * 1024 * 1024:
        return None
    raw = h.rfile.read(length)
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return {}


def _load_feedbacks(conn):
    try:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT id, timestamp, date, name, email, subject, category, rating, message, status, user_agent "
                "FROM feedbacks ORDER BY timestamp DESC, created_at DESC"
            ).fetchall()
        ]
    except Exception:
        return []


def _slugify(val):
    return re.sub(r"[^a-z0-9]+", "-", (val or "").lower()).strip("-")


def _assemble_bootstrap_payload(conn, user):
    cms_engine.publish_due_scheduled_pages(conn)
    audit = seo_audit.run_sitewide_seo_audit(conn)

    # Batch-load normalized relational child data to avoid N+1 SQLite query storms
    seo_by_pid = {r["page_id"]: dict(r) for r in conn.execute("SELECT * FROM page_seo").fetchall()}
    schema_by_pid = {r["page_id"]: dict(r) for r in conn.execute("SELECT * FROM schemas").fetchall()}

    secs_by_pid = {}
    for r in conn.execute("SELECT * FROM page_sections ORDER BY sort_order ASC, id ASC").fetchall():
        secs_by_pid.setdefault(r["page_id"], []).append(dict(r))

    faqs_by_pid = {}
    all_faq_rows = [
        dict(r)
        for r in conn.execute(
            "SELECT f.*, p.nav_label AS page_name, p.slug AS page_slug FROM faqs f LEFT JOIN pages p ON p.id = f.page_id ORDER BY f.page_id ASC, f.sort_order ASC, f.id ASC"
        ).fetchall()
    ]
    for f in all_faq_rows:
        if f.get("page_id") is not None:
            faqs_by_pid.setdefault(f["page_id"], []).append(f)

    revs_by_pid = {}
    for r in conn.execute(
        "SELECT id, page_id, version_num, summary, created_by, created_at FROM page_revisions ORDER BY page_id ASC, version_num DESC"
    ).fetchall():
        lst = revs_by_pid.setdefault(r["page_id"], [])
        if len(lst) < 20:
            lst.append(dict(r))

    pages = []
    for row in conn.execute("SELECT * FROM pages ORDER BY is_core DESC, id ASC").fetchall():
        p = dict(row)
        pid = p["id"]
        try:
            content_extra = json.loads(p.get("content_json") or "{}")
        except Exception:
            content_extra = {}
        content_extra.setdefault("hero_pill", p.get("hero_pill") or "")
        content_extra.setdefault("h1", p.get("h1") or "")
        content_extra.setdefault("subtitle", p.get("subtitle") or "")
        if p.get("input_placeholder"):
            content_extra["input_placeholder"] = p["input_placeholder"]
        if p.get("cta_button_text"):
            content_extra["cta_button_text"] = p["cta_button_text"]
        p["seo"] = seo_by_pid.get(pid, {})
        p["schema"] = schema_by_pid.get(pid, {"schema_type": "WebPage", "auto_generate": 1, "custom_json_ld": "", "is_active": 1})
        p["sections"] = secs_by_pid.get(pid, [])
        p["faqs"] = faqs_by_pid.get(pid, [])
        p["content"] = content_extra
        p["revisions"] = revs_by_pid.get(pid, [])
        p["audit"] = audit["per_page"].get(p["slug"], {})
        pages.append(p)

    nav_items_by_mid = {}
    for it in conn.execute("SELECT * FROM navigation_items ORDER BY sort_order ASC, id ASC").fetchall():
        nav_items_by_mid.setdefault(it["menu_id"], []).append(dict(it))
    menus = []
    for m in conn.execute("SELECT * FROM navigation_menus ORDER BY id ASC").fetchall():
        md = dict(m)
        md["items"] = nav_items_by_mid.get(m["id"], [])
        menus.append(md)

    settings = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM global_settings WHERE is_secret = 0 OR key != 'cms_session_secret'").fetchall()}
    integrations = [dict(r) for r in conn.execute("SELECT * FROM integrations ORDER BY id ASC").fetchall()]
    keywords = [dict(r) for r in conn.execute("SELECT k.*, p.nav_label AS page_name, p.slug AS page_slug FROM keywords k LEFT JOIN pages p ON p.id = k.page_id ORDER BY k.id DESC").fetchall()]
    media = [dict(r) for r in conn.execute("SELECT * FROM media ORDER BY id DESC").fetchall()]
    categories = [dict(r) for r in conn.execute("SELECT * FROM categories ORDER BY name ASC").fetchall()]
    tags = [dict(r) for r in conn.execute("SELECT * FROM tags ORDER BY name ASC").fetchall()]

    post_tags_by_pid = {}
    for pt in conn.execute("SELECT post_id, tag_id FROM blog_post_tags").fetchall():
        post_tags_by_pid.setdefault(pt["post_id"], []).append(pt["tag_id"])
    posts = []
    for bp in conn.execute("SELECT b.*, c.name AS category_name FROM blog_posts b LEFT JOIN categories c ON c.id = b.category_id ORDER BY b.id DESC").fetchall():
        pd = dict(bp)
        pd["tag_ids"] = post_tags_by_pid.get(bp["id"], [])
        posts.append(pd)

    faqs = all_faq_rows
    not_found = [dict(r) for r in conn.execute("SELECT * FROM not_found_logs ORDER BY hits DESC, id DESC LIMIT 100").fetchall()]
    feedbacks = _load_feedbacks(conn)

    extra = {}
    if security.has_permission(user, "logs.view"):
        extra["activity_logs"] = [dict(r) for r in conn.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT 100").fetchall()]
        extra["all_revisions"] = [
            dict(r)
            for r in conn.execute(
                "SELECT pr.id, pr.page_id, pr.version_num, pr.summary, pr.created_by, pr.created_at, p.slug, p.nav_label "
                "FROM page_revisions pr JOIN pages p ON p.id = pr.page_id ORDER BY pr.id DESC LIMIT 60"
            ).fetchall()
        ]
    else:
        extra["activity_logs"] = []
        extra["all_revisions"] = []

    if security.has_permission(user, "users.manage"):
        users = [
            dict(u)
            for u in conn.execute(
                "SELECT u.id, u.username, u.email, u.display_name, u.role_id, u.is_active, u.last_login_at, u.created_at, r.name AS role_name, r.slug AS role_slug "
                "FROM admin_users u JOIN roles r ON r.id = u.role_id ORDER BY u.id ASC"
            ).fetchall()
        ]
        perms_by_rid = {}
        for pr in conn.execute("SELECT rp.role_id, p.code FROM permissions p JOIN role_permissions rp ON rp.permission_id = p.id").fetchall():
            perms_by_rid.setdefault(pr["role_id"], []).append(pr["code"])
        roles = []
        for r in conn.execute("SELECT * FROM roles ORDER BY id ASC").fetchall():
            rd = dict(r)
            rd["permission_codes"] = perms_by_rid.get(r["id"], [])
            roles.append(rd)
        perms = [dict(r) for r in conn.execute("SELECT * FROM permissions ORDER BY category, id").fetchall()]
        extra["admin_users"] = users
        extra["roles"] = roles
        extra["permissions"] = perms
    else:
        extra["admin_users"] = []
        extra["roles"] = []
        extra["permissions"] = []

    return {
        "success": True,
        "user": user,
        "pages": pages,
        "menus": menus,
        "settings": settings,
        "integrations": integrations,
        "keywords": keywords,
        "redirects": audit["redirects"]["redirects"],
        "redirect_issues": audit["redirects"]["issues"],
        "media": media,
        "image_audit": audit["images"],
        "blog_posts": posts,
        "categories": categories,
        "tags": tags,
        "faqs": faqs,
        "not_found_logs": not_found,
        "audit": audit,
        "feedbacks": feedbacks,
        "sitemap_xml": cms_engine.build_sitemap_xml(conn),
        "sitemap_posts_xml": cms_engine.build_posts_sitemap_xml(conn),
        "sitemap_images_xml": cms_engine.build_images_sitemap_xml(conn),
        "robots_txt": cms_engine.build_robots_txt(conn),
        "db_path": db.get_active_db_path(),
        "storage_mode": "ephemeral_tmp" if db.is_ephemeral_storage() else "persistent_sqlite",
        **extra,
    }


def _require_perm(h, user, perm_code):
    if not security.has_permission(user, perm_code):
        _send_json(h, 403, {"success": False, "message": f"Permission denied: requires '{perm_code}'."})
        return False
    return True


def _check_csrf_if_cookie(h, user):
    if not security.verify_csrf_for_session(h.headers, user):
        _send_json(h, 403, {"success": False, "message": "CSRF token validation failed."})
        return False
    return True


class handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-CSRF-Token, X-Requested-With")
        self.end_headers()

    def do_GET(self):
        cms_engine.ensure_db()
        parsed = urllib.parse.urlparse(self.path)
        req_path = parsed.path.rstrip("/")
        conn = db.get_conn()
        try:
            user = security.authenticate_request(conn, self.headers, self.path)
            if not user:
                _send_json(self, 401, {"success": False, "message": "Authentication required."})
                return

            if req_path in ("/api/admin/bootstrap", "/api/admin/seo", "/api/seo"):
                if not _require_perm(self, user, "cms.view"):
                    return
                _send_json(self, 200, _assemble_bootstrap_payload(conn, user))
                return

            if req_path == "/api/admin/pages/preview":
                if not _require_perm(self, user, "cms.view"):
                    return
                slug = urllib.parse.parse_qs(parsed.query).get("slug", ["index"])[0]
                html_out = cms_engine.render_page_html(conn, slug, allow_draft=True, preview_mode=True)
                if not html_out:
                    _send_json(self, 404, {"success": False, "message": "Page not found."})
                    return
                body = html_out.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                return

            _send_json(self, 404, {"success": False, "message": f"Unknown GET endpoint: {req_path}"})
        finally:
            conn.close()

    def do_PATCH(self):
        return self.do_POST()

    def do_DELETE(self):
        cms_engine.ensure_db()
        parsed = urllib.parse.urlparse(self.path)
        req_path = parsed.path.rstrip("/")
        params = urllib.parse.parse_qs(parsed.query)
        ip = security.get_client_ip(self.headers, self.client_address)
        body_payload = _read_json_body(self) or {}

        conn = db.get_conn()
        try:
            user = security.authenticate_request(conn, self.headers, self.path)
            if not user:
                _send_json(self, 401, {"success": False, "message": "Authentication required."})
                return
            if not _check_csrf_if_cookie(self, user):
                return

            item_id = body_payload.get("id") or (params.get("id", [None])[0])
            if item_id is not None and str(item_id).isdigit():
                item_id = int(item_id)

            if req_path == "/api/admin/pages":
                slug = body_payload.get("slug") or (params.get("slug", [""])[0])
                return self._handle_pages(conn, user, {"action": "delete_page", "slug": slug}, ip)
            if req_path == "/api/admin/redirects":
                return self._handle_redirects(conn, user, {"action": "delete", "id": item_id}, ip)
            if req_path == "/api/admin/keywords":
                return self._handle_keywords(conn, user, {"action": "delete", "id": item_id}, ip)
            if req_path == "/api/admin/faqs":
                return self._handle_faqs(conn, user, {"action": "delete", "id": item_id}, ip)
            if req_path == "/api/admin/blog":
                return self._handle_blog(conn, user, {"action": "delete_post", "id": item_id}, ip)
            if req_path == "/api/admin/media":
                return self._handle_media(conn, user, {"action": "delete", "id": item_id}, ip)
            if req_path == "/api/admin/users":
                return self._handle_users(conn, user, {"action": "delete_user", "id": item_id}, ip)

            _send_json(self, 404, {"success": False, "message": f"Unknown DELETE endpoint: {req_path}"})
        finally:
            conn.close()

    def do_POST(self):
        cms_engine.ensure_db()
        parsed = urllib.parse.urlparse(self.path)
        req_path = parsed.path.rstrip("/")
        ip = security.get_client_ip(self.headers, self.client_address)
        payload = _read_json_body(self)
        if payload is None:
            _send_json(self, 413, {"success": False, "message": "Request payload exceeds 12MB limit."})
            return

        conn = db.get_conn()
        try:
            # 1. Login Route (Rate-Limited)
            if req_path == "/api/admin/auth/login":
                if not security.check_rate_limit(ip):
                    _send_json(self, 429, {"success": False, "message": "Too many failed attempts. Please wait 5 minutes."})
                    return

                username = (payload.get("username") or "").strip()
                password = payload.get("password") or ""
                token_input = (payload.get("token") or "").strip()
                user_row = None

                if token_input:
                    legacy_tok = os.environ.get("ADMIN_TOKEN", "toolsera_admin_2026")
                    if token_input == legacy_tok:
                        user_row = conn.execute("SELECT u.*, r.slug AS role_slug FROM admin_users u JOIN roles r ON r.id = u.role_id WHERE r.slug = 'super_admin' AND u.is_active = 1 ORDER BY u.id ASC LIMIT 1").fetchone()
                    else:
                        for cand in conn.execute("SELECT u.*, r.slug AS role_slug FROM admin_users u JOIN roles r ON r.id = u.role_id WHERE u.is_active = 1").fetchall():
                            if db.verify_password(token_input, cand["password_hash"]):
                                user_row = cand
                                break
                elif username and password:
                    cand = conn.execute("SELECT u.*, r.slug AS role_slug FROM admin_users u JOIN roles r ON r.id = u.role_id WHERE (u.username = ? OR u.email = ?) AND u.is_active = 1", (username, username)).fetchone()
                    if cand and db.verify_password(password, cand["password_hash"]):
                        user_row = cand

                if not user_row:
                    security.record_failed_attempt(ip)
                    security.log_activity(conn, {"username": username or "token"}, "auth.login_failed", "auth", "", {"ip": ip}, ip)
                    conn.commit()
                    _send_json(self, 401, {"success": False, "message": "Invalid credentials or admin token."})
                    return

                security.clear_attempts(ip)
                now = db.utc_now()
                conn.execute("UPDATE admin_users SET last_login_at = ? WHERE id = ?", (now, user_row["id"]))
                sess_tok, csrf = security.create_session_token(conn, user_row)
                user_profile = security.load_user_with_permissions(conn, user_id=user_row["id"])
                security.log_activity(conn, user_profile, "auth.login", "admin_users", user_row["id"], {}, ip)
                conn.commit()
                _send_json(
                    self,
                    200,
                    {"success": True, "token": sess_tok, "csrf_token": csrf, "user": user_profile},
                    extra_headers=[("Set-Cookie", f"toolsera_admin_session={urllib.parse.quote(sess_tok)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400")],
                )
                return

            if req_path == "/api/admin/auth/logout":
                user = security.authenticate_request(conn, self.headers, self.path)
                if user:
                    security.log_activity(conn, user, "auth.logout", "admin_users", user["id"], {}, ip)
                    conn.commit()
                _send_json(self, 200, {"success": True}, extra_headers=[("Set-Cookie", "toolsera_admin_session=; Path=/; HttpOnly; Max-Age=0")])
                return

            # All remaining routes require authentication
            user = security.authenticate_request(conn, self.headers, self.path)
            if not user:
                _send_json(self, 401, {"success": False, "message": "Authentication required."})
                return
            if not _check_csrf_if_cookie(self, user):
                return

            # Dispatch to focused route handlers
            if req_path == "/api/admin/pages":
                return self._handle_pages(conn, user, payload, ip)
            if req_path in ("/api/admin/seo", "/api/seo"):
                return self._handle_seo(conn, user, payload, ip)
            if req_path == "/api/admin/keywords":
                return self._handle_keywords(conn, user, payload, ip)
            if req_path == "/api/admin/redirects":
                return self._handle_redirects(conn, user, payload, ip)
            if req_path == "/api/admin/menus":
                return self._handle_menus(conn, user, payload, ip)
            if req_path == "/api/admin/faqs":
                return self._handle_faqs(conn, user, payload, ip)
            if req_path == "/api/admin/blog":
                return self._handle_blog(conn, user, payload, ip)
            if req_path == "/api/admin/media":
                return self._handle_media(conn, user, payload, ip)
            if req_path == "/api/admin/settings":
                return self._handle_settings(conn, user, payload, ip)
            if req_path == "/api/admin/notfound":
                return self._handle_notfound(conn, user, payload, ip)
            if req_path == "/api/admin/users":
                return self._handle_users(conn, user, payload, ip)
            if req_path == "/api/admin/audit":
                if not _require_perm(self, user, "cms.view"):
                    return
                audit = seo_audit.run_sitewide_seo_audit(conn)
                _send_json(self, 200, {"success": True, "audit": audit})
                return

            _send_json(self, 404, {"success": False, "message": f"Unknown endpoint: {req_path}"})
        finally:
            conn.close()

    def _handle_pages(self, conn, user, payload, ip):
        action = payload.get("action")
        now = db.utc_now()

        if action == "rebuild_all":
            if not _require_perm(self, user, "cms.edit"):
                return
            cms_engine.invalidate_redirect_cache()
            synced = cms_engine.sync_all_to_disk(conn)
            audit = seo_audit.run_sitewide_seo_audit(conn)
            security.log_activity(conn, user, "pages.rebuild_all", "pages", "all", {"count": len(synced)}, ip)
            conn.commit()
            _send_json(self, 200, {"success": True, "message": f"Rebuilt {len(synced)} files from database.", "synced": synced, "audit": audit})
            return

        if action == "create_page":
            if not _require_perm(self, user, "cms.edit"):
                return
            raw_slug = (payload.get("slug") or "").strip().lower().strip("/")
            if raw_slug.endswith(".html"):
                raw_slug = raw_slug[:-5]
            if not cms_engine.is_valid_custom_slug(raw_slug):
                _send_json(self, 400, {"success": False, "message": "Invalid URL slug (use lowercase letters, numbers, hyphens)."})
                return
            if conn.execute("SELECT id FROM pages WHERE slug = ?", (raw_slug,)).fetchone():
                _send_json(self, 400, {"success": False, "message": f"Page '/{raw_slug}' already exists."})
                return

            status = payload.get("status", "draft")
            if status == "published" and not security.has_permission(user, "cms.publish"):
                status = "draft"
            nav_label = (payload.get("nav_label") or raw_slug.replace("-", " ").title()).strip()
            is_legal = 1 if payload.get("is_legal") else 0
            file_path = cms_engine.slug_to_filename(raw_slug)
            url_path = f"/{raw_slug}"
            desc = (payload.get("description") or f"{nav_label} — Toolsera free Instagram utility resource.").strip()
            h1 = payload.get("h1") or nav_label
            sections = payload.get("sections") or [{"heading_tag": "h2", "heading": f"About {nav_label}", "body_html": f"<p>{cms_engine.esc(desc)}</p>"}]

            cur = conn.execute(
                "INSERT INTO pages (slug, file_path, url_path, template, nav_label, status, visibility, published_at, is_core, is_legal, hero_pill, h1, subtitle, content_json, updated_by, created_at, updated_at) "
                "VALUES (?, ?, ?, 'custom', ?, ?, 'public', ?, 0, ?, ?, ?, ?, ?, ?, ?, ?)",
                (raw_slug, file_path, url_path, nav_label, status, now if status == "published" else "", is_legal, payload.get("hero_pill", "Toolsera Guide"), h1, desc, "{}", user["username"], now, now),
            )
            pid = cur.lastrowid
            for idx, sec in enumerate(sections):
                conn.execute(
                    "INSERT INTO page_sections (page_id, section_key, section_type, heading_tag, heading, body_html, sort_order, is_visible, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
                    (pid, f"sec_{idx}", "legal_section", sec.get("heading_tag", "h2"), sec.get("heading", ""), sec.get("body_html", ""), idx, now),
                )
            title = payload.get("title") or f"{nav_label} - Toolsera"
            conn.execute(
                "INSERT INTO page_seo (page_id, title, meta_description, focus_keyword, secondary_keywords, robots_directive, og_title, og_description, in_sitemap, sitemap_priority, sitemap_changefreq, updated_at) "
                "VALUES (?, ?, ?, ?, ?, 'index, follow', ?, ?, 1, '0.8', 'weekly', ?)",
                (pid, title, desc, payload.get("focus_keyword", ""), payload.get("keywords", ""), title, desc, now),
            )
            conn.execute("INSERT INTO schemas (page_id, schema_type, auto_generate, is_active, updated_at) VALUES (?, ?, 1, 1, ?)", (pid, payload.get("schema_type", "WebPage"), now))
            cms_engine.create_revision_snapshot(conn, pid, "Created new page", user["username"])
            security.log_activity(conn, user, "pages.create", "pages", raw_slug, {"status": status}, ip)
            conn.commit()
            if status == "published":
                cms_engine.sync_page_to_disk(conn, raw_slug)
            audit = seo_audit.run_sitewide_seo_audit(conn)
            _send_json(self, 200, {"success": True, "message": f"Created '/{raw_slug}' ({status}).", "slug": raw_slug, "audit": audit})
            return

        slug = (payload.get("slug") or "").strip()
        row = conn.execute("SELECT * FROM pages WHERE slug = ?", (slug,)).fetchone()
        if not row:
            _send_json(self, 404, {"success": False, "message": f"Page '{slug}' not found."})
            return
        pid = row["id"]

        if action == "duplicate_page":
            if not _require_perm(self, user, "cms.edit"):
                return
            if slug in ("404",):
                _send_json(self, 400, {"success": False, "message": "Cannot duplicate system 404 page."})
                return
            new_slug = f"{slug}-copy"
            n = 2
            while conn.execute("SELECT id FROM pages WHERE slug = ?", (new_slug,)).fetchone():
                new_slug = f"{slug}-copy-{n}"
                n += 1
            bundle = cms_engine.get_full_page_bundle(conn, slug)
            c_json = json.dumps({k: v for k, v in bundle["content"].items() if k not in ("hero_pill", "h1", "subtitle", "input_placeholder", "cta_button_text")}, ensure_ascii=False)
            cur = conn.execute(
                "INSERT INTO pages (slug, file_path, url_path, template, nav_label, status, visibility, is_core, is_legal, hero_pill, h1, subtitle, input_placeholder, cta_button_text, content_json, updated_by, created_at, updated_at) "
                "VALUES (?, ?, ?, 'custom', ?, 'draft', 'public', 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (new_slug, f"{new_slug}.html", f"/{new_slug}", f"{bundle['nav_label']} (Copy)", bundle["is_legal"], bundle["hero_pill"], bundle["h1"], bundle["subtitle"], bundle.get("input_placeholder", ""), bundle.get("cta_button_text", ""), c_json, user["username"], now, now),
            )
            npid = cur.lastrowid
            for sec in bundle["sections"]:
                conn.execute(
                    "INSERT INTO page_sections (page_id, section_key, section_type, tag_pill, heading_tag, heading, body_html, config_json, sort_order, is_visible, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (npid, sec["section_key"], sec["section_type"], sec["tag_pill"], sec["heading_tag"], sec["heading"], sec["body_html"], sec["config_json"], sec["sort_order"], sec["is_visible"], now),
                )
            s_row = bundle["seo"]
            conn.execute(
                "INSERT INTO page_seo (page_id, title, meta_description, focus_keyword, secondary_keywords, robots_directive, og_title, og_description, in_sitemap, sitemap_priority, sitemap_changefreq, updated_at) "
                "VALUES (?, ?, ?, ?, ?, 'index, follow', ?, ?, 1, '0.7', 'weekly', ?)",
                (npid, f"{s_row.get('title', '')} (Copy)", s_row.get("meta_description", ""), s_row.get("focus_keyword", ""), s_row.get("secondary_keywords", ""), s_row.get("og_title", ""), s_row.get("og_description", ""), now),
            )
            conn.execute("INSERT INTO schemas (page_id, schema_type, auto_generate, is_active, updated_at) VALUES (?, ?, 1, 1, ?)", (npid, bundle["schema"].get("schema_type", "WebPage"), now))
            cms_engine.create_revision_snapshot(conn, npid, f"Duplicated from /{slug}", user["username"])
            security.log_activity(conn, user, "pages.duplicate", "pages", new_slug, {"from": slug}, ip)
            conn.commit()
            _send_json(self, 200, {"success": True, "message": f"Duplicated as draft '/{new_slug}'.", "slug": new_slug})
            return

        if action == "delete_page":
            if not _require_perm(self, user, "cms.delete"):
                return
            if row["is_core"]:
                _send_json(self, 400, {"success": False, "message": "Core website pages cannot be deleted."})
                return
            fpath = os.path.join(BASE_DIR, row["file_path"])
            conn.execute("DELETE FROM pages WHERE id = ?", (pid,))
            security.log_activity(conn, user, "pages.delete", "pages", slug, {}, ip)
            conn.commit()
            if os.path.exists(fpath):
                try:
                    os.remove(fpath)
                except OSError:
                    pass
            cms_engine.sync_infra_and_blog(conn)
            audit = seo_audit.run_sitewide_seo_audit(conn)
            _send_json(self, 200, {"success": True, "message": f"Deleted '/{slug}'.", "audit": audit})
            return

        if action == "restore_revision":
            if not _require_perm(self, user, "cms.edit"):
                return
            rev_id = payload.get("revision_id")
            rev = conn.execute("SELECT * FROM page_revisions WHERE id = ? AND page_id = ?", (rev_id, pid)).fetchone()
            if not rev:
                _send_json(self, 404, {"success": False, "message": "Revision not found."})
                return
            snap = json.loads(rev["snapshot_json"])
            pb = snap.get("page") or snap
            c = pb.get("content", {})
            c_extra = {k: v for k, v in c.items() if k not in ("hero_pill", "h1", "subtitle", "input_placeholder", "cta_button_text", "sections", "custom_blocks")}
            conn.execute(
                "UPDATE pages SET nav_label=?, hero_pill=?, h1=?, subtitle=?, input_placeholder=?, cta_button_text=?, content_json=?, updated_by=?, updated_at=? WHERE id=?",
                (pb.get("nav_label", row["nav_label"]), pb.get("hero_pill", c.get("hero_pill", "")), pb.get("h1", c.get("h1", "")), pb.get("subtitle", c.get("subtitle", "")), pb.get("input_placeholder", c.get("input_placeholder", "")), pb.get("cta_button_text", c.get("cta_button_text", "")), json.dumps(c_extra, ensure_ascii=False), user["username"], now, pid),
            )
            secs_to_restore = pb.get("sections")
            if secs_to_restore is None:
                secs_to_restore = []
                for idx_s, s_item in enumerate(c.get("sections") or []):
                    secs_to_restore.append({"section_key": f"sec_{idx_s}", "section_type": "legal_section", "heading_tag": s_item.get("heading_tag", "h2"), "heading": s_item.get("heading", ""), "body_html": s_item.get("body_html", ""), "is_visible": 1})
                for idx_b, b_item in enumerate(c.get("custom_blocks") or []):
                    secs_to_restore.append({"section_key": f"blk_{idx_b}", "section_type": "custom_seo_block", "tag_pill": b_item.get("tag_pill", ""), "heading_tag": b_item.get("heading_tag", "h2"), "heading": b_item.get("heading", ""), "body_html": b_item.get("body_html", ""), "is_visible": 1})
            conn.execute("DELETE FROM page_sections WHERE page_id = ?", (pid,))
            for idx, sec in enumerate(secs_to_restore):
                conn.execute(
                    "INSERT INTO page_sections (page_id, section_key, section_type, tag_pill, heading_tag, heading, body_html, config_json, sort_order, is_visible, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (pid, sec.get("section_key", f"sec_{idx}"), sec.get("section_type", "legal_section"), sec.get("tag_pill", ""), sec.get("heading_tag", "h2"), sec.get("heading", ""), sec.get("body_html", ""), sec.get("config_json", "{}"), idx, sec.get("is_visible", 1), now),
                )
            cms_engine.create_revision_snapshot(conn, pid, f"Restored revision v{rev['version_num']}", user["username"])
            security.log_activity(conn, user, "pages.restore_revision", "pages", slug, {"version": rev["version_num"]}, ip)
            conn.commit()
            if row["status"] == "published":
                cms_engine.sync_page_to_disk(conn, slug)
            audit = seo_audit.run_sitewide_seo_audit(conn)
            _send_json(self, 200, {"success": True, "message": f"Restored '/{slug}' to v{rev['version_num']}.", "audit": audit})
            return

        if action == "save_page":
            if not _require_perm(self, user, "cms.edit"):
                return
            new_status = payload.get("status", row["status"])
            if new_status != row["status"] and new_status in ("published", "scheduled", "draft"):
                if not security.has_permission(user, "cms.publish"):
                    new_status = row["status"]

            # Optional slug rename for custom pages + automatic redirect suggestion notice
            old_url_path = row["url_path"]
            new_slug = slug
            suggested_redirect = None
            req_slug = (payload.get("new_slug") or "").strip().lower().strip("/")
            if req_slug and req_slug != slug and not row["is_core"] and cms_engine.is_valid_custom_slug(req_slug):
                if not conn.execute("SELECT id FROM pages WHERE slug = ?", (req_slug,)).fetchone():
                    old_fpath = os.path.join(BASE_DIR, row["file_path"])
                    if os.path.exists(old_fpath):
                        try:
                            os.remove(old_fpath)
                        except OSError:
                            pass
                    new_slug = req_slug
                    new_file = cms_engine.slug_to_filename(req_slug)
                    new_url = f"/{req_slug}"
                    conn.execute("UPDATE pages SET slug=?, file_path=?, url_path=? WHERE id=?", (new_slug, new_file, new_url, pid))
                    if payload.get("auto_redirect"):
                        conn.execute(
                            "INSERT OR REPLACE INTO redirects (source_path, target_path, status_code, is_active, notes, created_at, updated_at) VALUES (?, ?, 301, 1, 'Auto slug rename redirect', ?, ?)",
                            (old_url_path, new_url, now, now),
                        )
                        cms_engine.invalidate_redirect_cache()
                    else:
                        suggested_redirect = {"from": old_url_path, "to": new_url}

            content = payload.get("content") or {}
            extra_c = {}
            try:
                extra_c = json.loads(row["content_json"] or "{}")
            except Exception:
                pass
            for k in ("whatis", "features", "reviews_header", "howto", "pricing_intro", "contact", "faq_pill", "faq_heading", "faq_subtitle", "extra_faq_heading", "page_images"):
                if k in content:
                    extra_c[k] = content[k]
            for dup_k in ("hero_pill", "h1", "subtitle", "input_placeholder", "cta_button_text"):
                extra_c.pop(dup_k, None)

            pub_at = row["published_at"]
            if new_status == "published" and not pub_at:
                pub_at = now

            sec_words = sum(len(cms_engine.strip_tags((s.get("heading") or "") + " " + (s.get("body_html") or "")).split()) for s in (payload.get("sections") or []))
            hero_words = len(cms_engine.strip_tags(f"{content.get('h1', row['h1'])} {content.get('subtitle', row['subtitle'])}").split())

            conn.execute(
                "UPDATE pages SET nav_label=?, status=?, visibility=?, scheduled_for=?, published_at=?, hero_pill=?, h1=?, subtitle=?, input_placeholder=?, cta_button_text=?, content_json=?, word_count=?, updated_by=?, updated_at=? WHERE id=?",
                (
                    payload.get("nav_label", row["nav_label"]),
                    new_status,
                    payload.get("visibility", row["visibility"]),
                    payload.get("scheduled_for", row["scheduled_for"]),
                    pub_at,
                    content.get("hero_pill", row["hero_pill"]),
                    content.get("h1", row["h1"]),
                    content.get("subtitle", row["subtitle"]),
                    content.get("input_placeholder", row["input_placeholder"]),
                    content.get("cta_button_text", row["cta_button_text"]),
                    json.dumps(extra_c, ensure_ascii=False),
                    hero_words + sec_words,
                    user["username"],
                    now,
                    pid,
                ),
            )

            # Sync sections cleanly
            if "sections" in payload and isinstance(payload["sections"], list):
                conn.execute("DELETE FROM page_sections WHERE page_id = ?", (pid,))
                for idx, sec in enumerate(payload["sections"]):
                    conn.execute(
                        "INSERT INTO page_sections (page_id, section_key, section_type, tag_pill, heading_tag, heading, body_html, config_json, sort_order, is_visible, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            pid,
                            sec.get("section_key") or f"sec_{idx}",
                            sec.get("section_type") or "legal_section",
                            sec.get("tag_pill", ""),
                            sec.get("heading_tag", "h2"),
                            sec.get("heading", ""),
                            sec.get("body_html", ""),
                            sec.get("config_json") or "{}",
                            idx,
                            1 if sec.get("is_visible", 1) else 0,
                            now,
                        ),
                    )

            # Sync page FAQs if sent
            if "faqs" in payload and isinstance(payload["faqs"], list):
                conn.execute("DELETE FROM faqs WHERE page_id = ?", (pid,))
                for idx, fq in enumerate(payload["faqs"]):
                    conn.execute(
                        "INSERT INTO faqs (page_id, category_title, question, answer_html, sort_order, is_published, created_at, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (pid, fq.get("category_title") or "General", fq.get("question", ""), fq.get("answer_html", ""), idx, 1 if fq.get("is_published", 1) else 0, now, now),
                    )

            # Optional inline SEO patch
            if isinstance(payload.get("seo"), dict) and security.has_permission(user, "seo.edit"):
                self._save_page_seo_rows(conn, pid, payload["seo"], payload.get("schema"), now, user=user)

            cms_engine.create_revision_snapshot(conn, pid, payload.get("revision_summary") or f"Updated page ({new_status})", user["username"])
            security.log_activity(conn, user, "pages.save", "pages", new_slug, {"status": new_status}, ip)
            conn.commit()

            synced = []
            eff_vis = payload.get("visibility", row["visibility"])
            if new_status == "published" and eff_vis == "public":
                synced = cms_engine.sync_page_to_disk(conn, new_slug)
            else:
                synced = cms_engine.sync_page_to_disk(conn, new_slug)
                if not synced:
                    synced = cms_engine.sync_infra_and_blog(conn)

            audit = seo_audit.run_sitewide_seo_audit(conn)
            _send_json(
                self,
                200,
                {
                    "success": True,
                    "message": f"Saved '/{new_slug}' ({new_status}).",
                    "slug": new_slug,
                    "synced_files": synced,
                    "suggested_redirect": suggested_redirect,
                    "audit": audit,
                },
            )
            return

        _send_json(self, 400, {"success": False, "message": f"Unknown pages action: {action}"})

    def _save_page_seo_rows(self, conn, pid, seo_p, sc_p, now, user=None):
        cur = conn.execute("SELECT * FROM page_seo WHERE page_id = ?", (pid,)).fetchone()
        if cur:
            can_scripts = bool(user and security.has_permission(user, "seo.scripts"))
            custom_head = seo_p.get("custom_head_meta", cur["custom_head_meta"]) if can_scripts else cur["custom_head_meta"]
            conn.execute(
                "UPDATE page_seo SET title=?, meta_description=?, focus_keyword=?, secondary_keywords=?, search_intent=?, "
                "canonical_url=?, robots_directive=?, robots_noarchive=?, robots_nosnippet=?, og_title=?, og_description=?, og_image=?, og_type=?, "
                "twitter_card=?, twitter_title=?, twitter_description=?, twitter_image=?, breadcrumb_label=?, hreflang_json=?, custom_head_meta=?, "
                "in_sitemap=?, sitemap_priority=?, sitemap_changefreq=?, updated_at=? WHERE page_id=?",
                (
                    seo_p.get("title", cur["title"]),
                    seo_p.get("meta_description", cur["meta_description"]),
                    seo_p.get("focus_keyword", cur["focus_keyword"]),
                    seo_p.get("secondary_keywords", cur["secondary_keywords"]),
                    seo_p.get("search_intent", cur["search_intent"]),
                    seo_p.get("canonical_url", cur["canonical_url"]),
                    seo_p.get("robots_directive", cur["robots_directive"]),
                    1 if seo_p.get("robots_noarchive", cur["robots_noarchive"]) else 0,
                    1 if seo_p.get("robots_nosnippet", cur["robots_nosnippet"]) else 0,
                    seo_p.get("og_title", cur["og_title"]),
                    seo_p.get("og_description", cur["og_description"]),
                    seo_p.get("og_image", cur["og_image"]),
                    seo_p.get("og_type", cur["og_type"]),
                    seo_p.get("twitter_card", cur["twitter_card"]),
                    seo_p.get("twitter_title", cur["twitter_title"]),
                    seo_p.get("twitter_description", cur["twitter_description"]),
                    seo_p.get("twitter_image", cur["twitter_image"]),
                    seo_p.get("breadcrumb_label", cur["breadcrumb_label"]),
                    seo_p.get("hreflang_json", cur["hreflang_json"]),
                    custom_head,
                    1 if seo_p.get("in_sitemap", cur["in_sitemap"]) else 0,
                    str(seo_p.get("sitemap_priority", cur["sitemap_priority"])),
                    seo_p.get("sitemap_changefreq", cur["sitemap_changefreq"]),
                    now,
                    pid,
                ),
            )
        if isinstance(sc_p, dict):
            c_sc = conn.execute("SELECT * FROM schemas WHERE page_id = ?", (pid,)).fetchone()
            custom_ld = (sc_p.get("custom_json_ld") or "").strip()
            if custom_ld:
                json.loads(custom_ld)  # Validate JSON syntax
            if c_sc:
                conn.execute(
                    "UPDATE schemas SET schema_type=?, auto_generate=?, custom_json_ld=?, is_active=?, updated_at=? WHERE page_id=?",
                    (sc_p.get("schema_type", c_sc["schema_type"]), 1 if sc_p.get("auto_generate", c_sc["auto_generate"]) else 0, custom_ld, 1 if sc_p.get("is_active", c_sc["is_active"]) else 0, now, pid),
                )

    def _handle_seo(self, conn, user, payload, ip):
        if not _require_perm(self, user, "seo.edit"):
            return
        slug = (payload.get("slug") or "").strip()
        row = conn.execute("SELECT * FROM pages WHERE slug = ?", (slug,)).fetchone()
        if not row:
            _send_json(self, 404, {"success": False, "message": "Page not found."})
            return
        seo_p = payload.get("seo") or {}
        if seo_p.get("custom_head_meta") is not None and not security.has_permission(user, "seo.scripts"):
            seo_p.pop("custom_head_meta", None)
        try:
            self._save_page_seo_rows(conn, row["id"], seo_p, payload.get("schema") or {}, db.utc_now(), user=user)
        except json.JSONDecodeError:
            _send_json(self, 400, {"success": False, "message": "Custom JSON-LD schema has invalid JSON syntax."})
            return
        cms_engine.create_revision_snapshot(conn, row["id"], "Updated SEO & Schema metadata", user["username"])
        security.log_activity(conn, user, "seo.save", "page_seo", slug, {}, ip)
        conn.commit()
        synced = cms_engine.sync_page_to_disk(conn, slug) if row["status"] == "published" else []
        audit = seo_audit.run_sitewide_seo_audit(conn)
        _send_json(self, 200, {"success": True, "message": f"SEO & Schema saved for '/{slug}'.", "synced_files": synced, "audit": audit})

    def _handle_keywords(self, conn, user, payload, ip):
        if not _require_perm(self, user, "seo.edit"):
            return
        act = payload.get("action")
        now = db.utc_now()
        if act in ("create", "update"):
            kw = (payload.get("keyword") or "").strip()
            if not kw:
                _send_json(self, 400, {"success": False, "message": "Keyword text is required."})
                return
            vals = (
                kw,
                payload.get("page_id") or None,
                payload.get("keyword_type", "secondary"),
                payload.get("search_intent", "informational"),
                payload.get("target_url", ""),
                payload.get("search_volume") if payload.get("search_volume") not in ("", None) else None,
                payload.get("keyword_difficulty") if payload.get("keyword_difficulty") not in ("", None) else None,
                payload.get("current_ranking") if payload.get("current_ranking") not in ("", None) else None,
                payload.get("target_ranking") if payload.get("target_ranking") not in ("", None) else None,
                payload.get("competition", ""),
                payload.get("country", "US"),
                payload.get("language", "en"),
                payload.get("status", "tracking"),
                payload.get("notes", ""),
                now,
            )
            if act == "create":
                conn.execute(
                    "INSERT INTO keywords (keyword, page_id, keyword_type, search_intent, target_url, search_volume, keyword_difficulty, current_ranking, target_ranking, competition, country, language, status, notes, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    vals,
                )
            else:
                conn.execute(
                    "UPDATE keywords SET keyword=?, page_id=?, keyword_type=?, search_intent=?, target_url=?, search_volume=?, keyword_difficulty=?, current_ranking=?, target_ranking=?, competition=?, country=?, language=?, status=?, notes=?, updated_at=? WHERE id=?",
                    vals + (payload.get("id"),),
                )
            security.log_activity(conn, user, f"keywords.{act}", "keywords", kw, {}, ip)
            conn.commit()
            rows = [dict(r) for r in conn.execute("SELECT k.*, p.nav_label AS page_name, p.slug AS page_slug FROM keywords k LEFT JOIN pages p ON p.id = k.page_id ORDER BY k.id DESC").fetchall()]
            _send_json(self, 200, {"success": True, "message": f"Keyword '{kw}' saved.", "keywords": rows})
            return
        if act == "delete":
            conn.execute("DELETE FROM keywords WHERE id = ?", (payload.get("id"),))
            security.log_activity(conn, user, "keywords.delete", "keywords", payload.get("id"), {}, ip)
            conn.commit()
            rows = [dict(r) for r in conn.execute("SELECT k.*, p.nav_label AS page_name, p.slug AS page_slug FROM keywords k LEFT JOIN pages p ON p.id = k.page_id ORDER BY k.id DESC").fetchall()]
            _send_json(self, 200, {"success": True, "message": "Keyword deleted.", "keywords": rows})
            return
        _send_json(self, 400, {"success": False, "message": "Invalid keywords action."})

    def _handle_redirects(self, conn, user, payload, ip):
        if not _require_perm(self, user, "seo.technical"):
            return
        act = payload.get("action")
        now = db.utc_now()
        if act in ("create", "update"):
            src = "/" + (payload.get("source_path") or "").strip().lstrip("/")
            tgt = (payload.get("target_path") or "/").strip()
            if src == tgt:
                _send_json(self, 400, {"success": False, "message": "Source and target cannot be identical (redirect loop)."})
                return
            code = 302 if int(payload.get("status_code") or 301) == 302 else 301
            if act == "create":
                try:
                    conn.execute(
                        "INSERT INTO redirects (source_path, target_path, status_code, is_active, notes, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (src, tgt, code, 1 if payload.get("is_active", True) else 0, payload.get("notes", ""), now, now),
                    )
                except Exception:
                    _send_json(self, 400, {"success": False, "message": f"Redirect for '{src}' already exists."})
                    return
            else:
                conn.execute(
                    "UPDATE redirects SET source_path=?, target_path=?, status_code=?, is_active=?, notes=?, updated_at=? WHERE id=?",
                    (src, tgt, code, 1 if payload.get("is_active", True) else 0, payload.get("notes", ""), now, payload.get("id")),
                )
            security.log_activity(conn, user, f"redirects.{act}", "redirects", src, {"to": tgt, "code": code}, ip)
            conn.commit()
        elif act == "delete":
            conn.execute("DELETE FROM redirects WHERE id = ?", (payload.get("id"),))
            security.log_activity(conn, user, "redirects.delete", "redirects", payload.get("id"), {}, ip)
            conn.commit()
        cms_engine.invalidate_redirect_cache()
        rd = seo_audit.analyze_redirects(conn)
        _send_json(self, 200, {"success": True, "message": "Redirects updated.", "redirects": rd["redirects"], "redirect_issues": rd["issues"]})

    def _handle_menus(self, conn, user, payload, ip):
        if not _require_perm(self, user, "settings.manage"):
            return
        menu_id = payload.get("menu_id")
        items = payload.get("items") or []
        if not menu_id:
            _send_json(self, 400, {"success": False, "message": "Missing menu_id."})
            return
        conn.execute("DELETE FROM navigation_items WHERE menu_id = ?", (menu_id,))
        for idx, it in enumerate(items):
            if not (it.get("label") or "").strip():
                continue
            conn.execute(
                "INSERT INTO navigation_items (menu_id, label, url, sort_order, open_new_tab, is_visible) VALUES (?, ?, ?, ?, ?, ?)",
                (menu_id, it["label"].strip(), (it.get("url") or "#").strip(), idx, 1 if it.get("open_new_tab") else 0, 1 if it.get("is_visible", 1) else 0),
            )
        conn.execute("UPDATE navigation_menus SET updated_at = ? WHERE id = ?", (db.utc_now(), menu_id))
        security.log_activity(conn, user, "menus.save", "navigation_menus", menu_id, {}, ip)
        conn.commit()
        synced = cms_engine.sync_all_to_disk(conn)
        menus = []
        for m in conn.execute("SELECT * FROM navigation_menus ORDER BY id ASC").fetchall():
            md = dict(m)
            md["items"] = [dict(it) for it in conn.execute("SELECT * FROM navigation_items WHERE menu_id = ? ORDER BY sort_order ASC, id ASC", (m["id"],)).fetchall()]
            menus.append(md)
        _send_json(self, 200, {"success": True, "message": f"Navigation menu saved & synced across {len(synced)} files.", "menus": menus})

    def _handle_faqs(self, conn, user, payload, ip):
        if not _require_perm(self, user, "cms.edit"):
            return
        act = payload.get("action")
        now = db.utc_now()
        affected_slugs = set()
        if act in ("create", "update"):
            pid = payload.get("page_id")
            if act == "update":
                old_row = conn.execute("SELECT page_id FROM faqs WHERE id = ?", (payload.get("id"),)).fetchone()
                if old_row and old_row["page_id"]:
                    r_old = conn.execute("SELECT slug FROM pages WHERE id = ?", (old_row["page_id"],)).fetchone()
                    if r_old:
                        affected_slugs.add(r_old["slug"])
            if act == "create":
                conn.execute(
                    "INSERT INTO faqs (page_id, category_title, question, answer_html, sort_order, is_published, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (pid, payload.get("category_title", "General"), payload.get("question", ""), payload.get("answer_html", ""), int(payload.get("sort_order") or 0), 1 if payload.get("is_published", 1) else 0, now, now),
                )
            else:
                conn.execute(
                    "UPDATE faqs SET page_id=?, category_title=?, question=?, answer_html=?, sort_order=?, is_published=?, updated_at=? WHERE id=?",
                    (pid, payload.get("category_title", "General"), payload.get("question", ""), payload.get("answer_html", ""), int(payload.get("sort_order") or 0), 1 if payload.get("is_published", 1) else 0, now, payload.get("id")),
                )
            if pid:
                r = conn.execute("SELECT slug FROM pages WHERE id = ?", (pid,)).fetchone()
                if r:
                    affected_slugs.add(r["slug"])
        elif act == "delete":
            f_row = conn.execute("SELECT page_id FROM faqs WHERE id = ?", (payload.get("id"),)).fetchone()
            conn.execute("DELETE FROM faqs WHERE id = ?", (payload.get("id"),))
            if f_row and f_row["page_id"]:
                r = conn.execute("SELECT slug FROM pages WHERE id = ?", (f_row["page_id"],)).fetchone()
                if r:
                    affected_slugs.add(r["slug"])
        security.log_activity(conn, user, f"faqs.{act}", "faqs", payload.get("id") or ",".join(sorted(affected_slugs)) or "", {}, ip)
        conn.commit()
        for a_slug in affected_slugs:
            cms_engine.sync_page_to_disk(conn, a_slug)
        if not affected_slugs:
            cms_engine.sync_infra_and_blog(conn)
        faqs = [dict(r) for r in conn.execute("SELECT f.*, p.nav_label AS page_name, p.slug AS page_slug FROM faqs f LEFT JOIN pages p ON p.id = f.page_id ORDER BY f.page_id ASC, f.sort_order ASC, f.id ASC").fetchall()]
        _send_json(self, 200, {"success": True, "message": "FAQs updated & FAQPage schema synced.", "faqs": faqs})

    def _handle_blog(self, conn, user, payload, ip):
        if not _require_perm(self, user, "blog.manage"):
            return
        act = payload.get("action")
        now = db.utc_now()
        if act in ("save_post", "create_post"):
            pid = payload.get("id")
            title = (payload.get("title") or "").strip()
            slug = _slugify(payload.get("slug") or title)
            if not title or not slug:
                _send_json(self, 400, {"success": False, "message": "Post title and slug are required."})
                return
            status = payload.get("status", "draft")
            if status == "published" and not security.has_permission(user, "cms.publish"):
                status = "draft"
            content_html = payload.get("content_html") or ""
            rtime = blog_renderer.estimate_reading_time(content_html)
            if pid:
                existing = conn.execute("SELECT published_at FROM blog_posts WHERE id = ?", (pid,)).fetchone()
                pub_at = existing["published_at"] if existing and existing["published_at"] else (now if status == "published" else "")
                conn.execute(
                    "UPDATE blog_posts SET slug=?, title=?, excerpt=?, content_html=?, featured_image_url=?, author_name=?, category_id=?, status=?, show_toc=?, reading_time_min=?, seo_title=?, seo_description=?, focus_keyword=?, canonical_url=?, robots_directive=?, og_image=?, published_at=?, updated_at=? WHERE id=?",
                    (slug, title, payload.get("excerpt", ""), content_html, payload.get("featured_image_url", ""), payload.get("author_name", user["display_name"]), payload.get("category_id") or None, status, 1 if payload.get("show_toc", 1) else 0, rtime, payload.get("seo_title", ""), payload.get("seo_description", ""), payload.get("focus_keyword", ""), payload.get("canonical_url", ""), payload.get("robots_directive", "index, follow"), payload.get("og_image", ""), pub_at, now, pid),
                )
            else:
                cur = conn.execute(
                    "INSERT INTO blog_posts (slug, title, excerpt, content_html, featured_image_url, author_name, category_id, status, show_toc, reading_time_min, seo_title, seo_description, focus_keyword, canonical_url, robots_directive, og_image, published_at, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (slug, title, payload.get("excerpt", ""), content_html, payload.get("featured_image_url", ""), payload.get("author_name", user["display_name"]), payload.get("category_id") or None, status, 1 if payload.get("show_toc", 1) else 0, rtime, payload.get("seo_title", ""), payload.get("seo_description", ""), payload.get("focus_keyword", ""), payload.get("canonical_url", ""), payload.get("robots_directive", "index, follow"), payload.get("og_image", ""), now if status == "published" else "", now, now),
                )
                pid = cur.lastrowid
            conn.execute("DELETE FROM blog_post_tags WHERE post_id = ?", (pid,))
            for tid in payload.get("tag_ids") or []:
                conn.execute("INSERT OR IGNORE INTO blog_post_tags (post_id, tag_id) VALUES (?, ?)", (pid, tid))
            security.log_activity(conn, user, "blog.save_post", "blog_posts", slug, {"status": status}, ip)
            conn.commit()
            cms_engine.sync_infra_and_blog(conn)
        elif act == "delete_post":
            if not _require_perm(self, user, "cms.delete"):
                return
            conn.execute("DELETE FROM blog_posts WHERE id = ?", (payload.get("id"),))
            security.log_activity(conn, user, "blog.delete_post", "blog_posts", payload.get("id"), {}, ip)
            conn.commit()
            cms_engine.sync_infra_and_blog(conn)
        elif act == "save_category":
            name = (payload.get("name") or "").strip()
            cslug = _slugify(payload.get("slug") or name)
            if name and cslug:
                conn.execute("INSERT OR IGNORE INTO categories (name, slug, description, created_at) VALUES (?, ?, ?, ?)", (name, cslug, payload.get("description", ""), now))
                conn.commit()
        elif act == "delete_category":
            conn.execute("DELETE FROM categories WHERE id = ?", (payload.get("id"),))
            conn.commit()
        elif act == "save_tag":
            name = (payload.get("name") or "").strip()
            tslug = _slugify(payload.get("slug") or name)
            if name and tslug:
                conn.execute("INSERT OR IGNORE INTO tags (name, slug, created_at) VALUES (?, ?, ?)", (name, tslug, now))
                conn.commit()
        elif act == "delete_tag":
            conn.execute("DELETE FROM tags WHERE id = ?", (payload.get("id"),))
            conn.commit()

        posts = []
        for bp in conn.execute("SELECT b.*, c.name AS category_name FROM blog_posts b LEFT JOIN categories c ON c.id = b.category_id ORDER BY b.id DESC").fetchall():
            pd = dict(bp)
            pd["tag_ids"] = [r["tag_id"] for r in conn.execute("SELECT tag_id FROM blog_post_tags WHERE post_id = ?", (bp["id"],)).fetchall()]
            posts.append(pd)
        cats = [dict(r) for r in conn.execute("SELECT * FROM categories ORDER BY name ASC").fetchall()]
        tags = [dict(r) for r in conn.execute("SELECT * FROM tags ORDER BY name ASC").fetchall()]
        _send_json(self, 200, {"success": True, "message": "Blog updated & compiled.", "blog_posts": posts, "categories": cats, "tags": tags, "sitemap_posts_xml": cms_engine.build_posts_sitemap_xml(conn)})

    def _handle_media(self, conn, user, payload, ip):
        if not _require_perm(self, user, "media.manage"):
            return
        act = payload.get("action")
        now = db.utc_now()
        if act == "upload":
            b64 = payload.get("data_base64") or ""
            if "," in b64:
                b64 = b64.split(",", 1)[1]
            try:
                raw_bytes = base64.b64decode(b64)
            except Exception:
                _send_json(self, 400, {"success": False, "message": "Invalid base64 image payload."})
                return
            ok, safe_name, clean_bytes = security.validate_safe_upload(payload.get("filename"), raw_bytes)
            if not ok:
                _send_json(self, 400, {"success": False, "message": safe_name})
                return
            os.makedirs(UPLOADS_DIR, exist_ok=True)
            rel_path = f"assets/uploads/{safe_name}"
            with open(os.path.join(BASE_DIR, rel_path), "wb") as f:
                f.write(clean_bytes)
            ext = os.path.splitext(safe_name)[1].lower()
            mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif", ".svg": "image/svg+xml"}.get(ext, "image/png")
            conn.execute(
                "INSERT INTO media (filename, file_path, mime_type, file_size, width, height, alt_text, title_text, caption, description, lazy_load, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
                (safe_name, rel_path, mime, len(clean_bytes), payload.get("width") or None, payload.get("height") or None, payload.get("alt_text") or safe_name, payload.get("title_text") or safe_name, payload.get("caption", ""), payload.get("description", ""), now, now),
            )
            security.log_activity(conn, user, "media.upload", "media", rel_path, {"size": len(clean_bytes)}, ip)
            conn.commit()
        elif act == "replace":
            mid = payload.get("id")
            row = conn.execute("SELECT * FROM media WHERE id = ?", (mid,)).fetchone()
            if not row:
                _send_json(self, 404, {"success": False, "message": "Media item not found."})
                return
            b64 = payload.get("data_base64") or ""
            if "," in b64:
                b64 = b64.split(",", 1)[1]
            raw_bytes = base64.b64decode(b64)
            ok, _, clean_bytes = security.validate_safe_upload(payload.get("filename") or row["filename"], raw_bytes)
            if not ok:
                _send_json(self, 400, {"success": False, "message": "Invalid replacement file."})
                return
            target_abs = os.path.join(BASE_DIR, row["file_path"])
            os.makedirs(os.path.dirname(target_abs), exist_ok=True)
            with open(target_abs, "wb") as f:
                f.write(clean_bytes)
            conn.execute("UPDATE media SET file_size=?, updated_at=? WHERE id=?", (len(clean_bytes), now, mid))
            security.log_activity(conn, user, "media.replace", "media", row["file_path"], {}, ip)
            conn.commit()
        elif act == "update_meta":
            conn.execute(
                "UPDATE media SET alt_text=?, title_text=?, caption=?, description=?, lazy_load=?, updated_at=? WHERE id=?",
                (payload.get("alt_text", ""), payload.get("title_text", ""), payload.get("caption", ""), payload.get("description", ""), 1 if payload.get("lazy_load", 1) else 0, now, payload.get("id")),
            )
            conn.commit()
        elif act == "delete":
            if not _require_perm(self, user, "cms.delete"):
                return
            row = conn.execute("SELECT * FROM media WHERE id = ?", (payload.get("id"),)).fetchone()
            if row:
                conn.execute("DELETE FROM media WHERE id = ?", (row["id"],))
                if row["file_path"].startswith("assets/uploads/") and os.path.exists(os.path.join(BASE_DIR, row["file_path"])):
                    os.remove(os.path.join(BASE_DIR, row["file_path"]))
                security.log_activity(conn, user, "media.delete", "media", row["file_path"], {}, ip)
                conn.commit()
        cms_engine.sync_infra_and_blog(conn)
        media = [dict(r) for r in conn.execute("SELECT * FROM media ORDER BY id DESC").fetchall()]
        _send_json(self, 200, {"success": True, "message": "Media library updated.", "media": media})

    def _handle_settings(self, conn, user, payload, ip):
        act = payload.get("action", "save_settings")
        now = db.utc_now()
        if act == "save_settings":
            settings_patch = payload.get("settings") or {}
            # Custom scripts require elevated seo.scripts permission
            if any(k in settings_patch for k in ("custom_head_scripts", "custom_footer_scripts")):
                if not _require_perm(self, user, "seo.scripts"):
                    return
            elif "robots_txt" in settings_patch and len(settings_patch) == 1:
                if not _require_perm(self, user, "seo.technical"):
                    return
            else:
                if not _require_perm(self, user, "settings.manage"):
                    return

            prev_settings = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM global_settings WHERE key IN ('base_url', 'robots_txt', 'default_og_image')").fetchall()}
            old_base = (prev_settings.get("base_url") or "https://toolsera.com").rstrip("/")

            for k, v in settings_patch.items():
                if k == "cms_session_secret":
                    continue
                conn.execute("INSERT OR REPLACE INTO global_settings (key, value, group_name, is_secret, updated_at) VALUES (?, ?, COALESCE((SELECT group_name FROM global_settings WHERE key=?), 'general'), 0, ?)", (k, str(v or ""), k, now))

            # Harmonize base_url across robots.txt Sitemap directive & default_og_image unless explicitly overridden
            if "base_url" in settings_patch and "robots_txt" not in settings_patch:
                new_base = str(settings_patch["base_url"] or "").strip().rstrip("/")
                if new_base and old_base and new_base != old_base:
                    cur_rb = prev_settings.get("robots_txt") or ""
                    if old_base in cur_rb:
                        conn.execute("UPDATE global_settings SET value=?, updated_at=? WHERE key='robots_txt'", (cur_rb.replace(old_base, new_base), now))
                    if "default_og_image" not in settings_patch:
                        cur_og = prev_settings.get("default_og_image") or ""
                        if old_base in cur_og:
                            conn.execute("UPDATE global_settings SET value=?, updated_at=? WHERE key='default_og_image'", (cur_og.replace(old_base, new_base), now))

            # Harmonize contact settings with /contact page block so both Footer & Contact page update live
            if any(k in settings_patch for k in ("contact_email", "contact_person", "contact_response_time")):
                c_row = conn.execute("SELECT id, content_json FROM pages WHERE slug = 'contact'").fetchone()
                if c_row:
                    try:
                        c_obj = json.loads(c_row["content_json"] or "{}")
                    except Exception:
                        c_obj = {}
                    ct_block = dict(c_obj.get("contact") or {})
                    if "contact_email" in settings_patch:
                        ct_block["email"] = str(settings_patch["contact_email"] or "").strip()
                    if "contact_person" in settings_patch:
                        ct_block["developer"] = str(settings_patch["contact_person"] or "").strip()
                    if "contact_response_time" in settings_patch:
                        ct_block["response_time"] = str(settings_patch["contact_response_time"] or "").strip()
                    c_obj["contact"] = ct_block
                    conn.execute("UPDATE pages SET content_json=?, updated_at=? WHERE id=?", (json.dumps(c_obj, ensure_ascii=False), now, c_row["id"]))

            security.log_activity(conn, user, "settings.save", "global_settings", ",".join(list(settings_patch.keys())[:6]), {}, ip)
            conn.commit()
            synced = cms_engine.sync_all_to_disk(conn)
            audit = seo_audit.run_sitewide_seo_audit(conn)
            settings = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM global_settings WHERE key != 'cms_session_secret'").fetchall()}
            _send_json(self, 200, {"success": True, "message": f"Settings saved & synced across {len(synced)} files.", "settings": settings, "robots_txt": cms_engine.build_robots_txt(conn), "audit": audit})
            return

        if act == "save_integrations":
            if not _require_perm(self, user, "settings.manage"):
                return
            for item in payload.get("integrations") or []:
                prov = item.get("provider")
                if not prov:
                    continue
                vcode = (item.get("verification_code") or "").strip()
                mid = (item.get("measurement_id") or "").strip()
                cfg_json = item.get("config_json") or "{}"
                conn.execute(
                    "UPDATE integrations SET is_enabled=?, measurement_id=?, verification_code=?, credentials_configured=?, config_json=?, updated_at=? WHERE provider=?",
                    (1 if item.get("is_enabled") else 0, mid, vcode, 1 if (mid or vcode) else 0, cfg_json, now, prov),
                )
            security.log_activity(conn, user, "integrations.save", "integrations", "all", {}, ip)
            conn.commit()
            cms_engine.sync_all_to_disk(conn)
            integs = [dict(r) for r in conn.execute("SELECT * FROM integrations ORDER BY id ASC").fetchall()]
            _send_json(self, 200, {"success": True, "message": "Integrations saved & synced cleanly.", "integrations": integs})
            return

    def _handle_notfound(self, conn, user, payload, ip):
        if not _require_perm(self, user, "seo.technical"):
            return
        act = payload.get("action")
        if act == "resolve_redirect":
            src = payload.get("path", "")
            tgt = payload.get("target_path", "/")
            now = db.utc_now()
            conn.execute("INSERT OR REPLACE INTO redirects (source_path, target_path, status_code, is_active, notes, created_at, updated_at) VALUES (?, ?, 301, 1, 'Resolved from 404 log', ?, ?)", (src, tgt, now, now))
            conn.execute("UPDATE not_found_logs SET resolved_to = ? WHERE path = ?", (tgt, src))
            conn.commit()
            cms_engine.invalidate_redirect_cache()
        elif act == "clear":
            conn.execute("DELETE FROM not_found_logs")
            conn.commit()
        logs = [dict(r) for r in conn.execute("SELECT * FROM not_found_logs ORDER BY hits DESC, id DESC LIMIT 100").fetchall()]
        rd = seo_audit.analyze_redirects(conn)
        _send_json(self, 200, {"success": True, "not_found_logs": logs, "redirects": rd["redirects"]})

    def _handle_users(self, conn, user, payload, ip):
        if not _require_perm(self, user, "users.manage"):
            return
        act = payload.get("action")
        now = db.utc_now()
        if act == "create_user":
            uname = (payload.get("username") or "").strip().lower()
            email = (payload.get("email") or "").strip().lower()
            pw = payload.get("password") or ""
            role_id = payload.get("role_id")
            if not uname or not email or len(pw) < 6 or not role_id:
                _send_json(self, 400, {"success": False, "message": "Username, email, role, and password (min 6 chars) are required."})
                return
            try:
                conn.execute(
                    "INSERT INTO admin_users (username, email, display_name, password_hash, role_id, is_active, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
                    (uname, email, payload.get("display_name") or uname, db.hash_password(pw), role_id, now),
                )
            except Exception:
                _send_json(self, 400, {"success": False, "message": "Username or email already exists."})
                return
            security.log_activity(conn, user, "users.create", "admin_users", uname, {}, ip)
            conn.commit()
        elif act == "update_user":
            uid = payload.get("id")
            if uid == user["id"] and not payload.get("is_active", 1):
                _send_json(self, 400, {"success": False, "message": "Cannot deactivate your own active session user."})
                return
            conn.execute("UPDATE admin_users SET display_name=?, role_id=?, is_active=? WHERE id=?", (payload.get("display_name", ""), payload.get("role_id"), 1 if payload.get("is_active", 1) else 0, uid))
            if (payload.get("password") or "").strip():
                conn.execute("UPDATE admin_users SET password_hash=? WHERE id=?", (db.hash_password(payload["password"].strip()), uid))
            security.log_activity(conn, user, "users.update", "admin_users", uid, {}, ip)
            conn.commit()
        elif act == "delete_user":
            uid = payload.get("id")
            if uid == user["id"]:
                _send_json(self, 400, {"success": False, "message": "Cannot delete your own active admin account."})
                return
            conn.execute("DELETE FROM admin_users WHERE id = ?", (uid,))
            security.log_activity(conn, user, "users.delete", "admin_users", uid, {}, ip)
            conn.commit()
        elif act == "update_role_permissions":
            rid = payload.get("role_id")
            p_codes = payload.get("permission_codes") or []
            r_row = conn.execute("SELECT slug FROM roles WHERE id = ?", (rid,)).fetchone()
            if r_row and r_row["slug"] == "super_admin":
                _send_json(self, 400, {"success": False, "message": "Super Admin role always retains full permissions."})
                return
            conn.execute("DELETE FROM role_permissions WHERE role_id = ?", (rid,))
            pmap = {r["code"]: r["id"] for r in conn.execute("SELECT id, code FROM permissions").fetchall()}
            for c in p_codes:
                if c in pmap:
                    conn.execute("INSERT OR IGNORE INTO role_permissions (role_id, permission_id) VALUES (?, ?)", (rid, pmap[c]))
            security.log_activity(conn, user, "roles.update_permissions", "roles", rid, {"perms": p_codes}, ip)
            conn.commit()

        users = [dict(u) for u in conn.execute("SELECT u.id, u.username, u.email, u.display_name, u.role_id, u.is_active, u.last_login_at, u.created_at, r.name AS role_name, r.slug AS role_slug FROM admin_users u JOIN roles r ON r.id = u.role_id ORDER BY u.id ASC").fetchall()]
        roles = []
        for r in conn.execute("SELECT * FROM roles ORDER BY id ASC").fetchall():
            rd = dict(r)
            rd["permission_codes"] = [pr["code"] for pr in conn.execute("SELECT p.code FROM permissions p JOIN role_permissions rp ON rp.permission_id = p.id WHERE rp.role_id = ?", (r["id"],)).fetchall()]
            roles.append(rd)
        _send_json(self, 200, {"success": True, "message": "Users & permissions updated.", "admin_users": users, "roles": roles})
