"""
TOOLSERA - High-Performance Local Development Server
Serves compressed/cached static assets, normalizes clean routes, proxies media safely,
and dispatches CMS/SEO/Admin REST endpoints identically to Vercel serverless functions.
"""

from email.utils import formatdate
import gzip
import hashlib
import http.server
import mimetypes
import os
import socketserver
import time
import urllib.parse

PORT = int(os.environ.get("PORT", 8080))
DIRECTORY = os.path.dirname(os.path.abspath(__file__))

COMPRESSIBLE_PREFIXES = ("text/", "application/json", "application/javascript", "application/xml", "image/svg+xml")
STATIC_EXTS = (".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".woff2", ".json", ".map")

CLEAN_ROUTES = {
    "/": "/index.html",
    "/index.php": "/index.html",
    "/posts-viewer": "/posts-viewer.html",
    "/story-viewer": "/story-viewer.html",
    "/profile-viewer": "/profile-viewer.html",
    "/reels-downloader": "/reels-downloader.html",
    "/hashtag-generator": "/hashtag-generator.html",
    "/pricing": "/pricing.html",
    "/faq": "/faq.html",
    "/about": "/about.html",
    "/contact": "/contact.html",
    "/disclaimer": "/disclaimer.html",
    "/about.php": "/about.html",
    "/contact.php": "/contact.html",
    "/disclaimer.php": "/disclaimer.html",
    "/privacy": "/privacy.html",
    "/privacy.html": "/privacy.html",
    "/terms": "/terms.html",
    "/terms.html": "/terms.html",
    "/cookie-policy": "/cookie-policy.html",
    "/blog": "/blog.html",
    "/404": "/404.html",
    "/admin": "/admin/index.html",
    "/admin/": "/admin/index.html",
    "/admin/seo": "/admin/index.html",
    "/admin/seo.html": "/admin/index.html",
    "/admin/feedback": "/admin/feedback.html",
    "/admin/feedback.html": "/admin/feedback.html",
}


class ToolseraHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    def _dispatch_api(self, handler_cls, method):
        try:
            h = handler_cls.__new__(handler_cls)
            h.request = self.request
            h.client_address = self.client_address
            h.server = self.server
            h.rfile = self.rfile
            h.wfile = self.wfile
            h.headers = self.headers
            h.path = self.path
            h.command = method
            h.request_version = self.request_version
            h.requestline = f"{method} {self.path} {self.request_version}"
            h.close_connection = self.close_connection
            getattr(h, f"do_{method}")()
        except Exception as e:
            import json
            body = json.dumps({"success": False, "message": str(e)}).encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def _serve_optimized_file(self, abs_path, req_path):
        st = os.stat(abs_path)
        etag = f'"{int(st.st_mtime)}-{st.st_size}"'
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.end_headers()
            return

        ctype, _ = mimetypes.guess_type(abs_path)
        if abs_path.endswith(".svg"):
            ctype = "image/svg+xml"
        elif abs_path.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        elif abs_path.endswith(".js"):
            ctype = "application/javascript; charset=utf-8"
        elif abs_path.endswith(".html"):
            ctype = "text/html; charset=utf-8"
        elif not ctype:
            ctype = "application/octet-stream"

        with open(abs_path, "rb") as f:
            raw = f.read()

        accept_enc = (self.headers.get("Accept-Encoding") or "").lower()
        base_ctype = ctype.split(";")[0].strip().lower()
        use_gzip = (
            "gzip" in accept_enc
            and len(raw) >= 512
            and any(base_ctype.startswith(p) for p in COMPRESSIBLE_PREFIXES)
        )
        payload = gzip.compress(raw, compresslevel=5) if use_gzip else raw

        is_img = abs_path.endswith((".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico"))
        is_asset = req_path.startswith("/assets/") or abs_path.endswith((".css", ".js")) or is_img
        if abs_path.endswith((".html", ".css", ".js")) and "?v=" not in self.path:
            cache_hdr = "no-cache"
        elif is_asset and ("?v=" in self.path or req_path.startswith("/assets/images/")):
            cache_hdr = "public, max-age=86400"
        elif is_asset:
            cache_hdr = "public, max-age=3600"
        else:
            cache_hdr = "public, max-age=300"

        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("ETag", etag)
        self.send_header("Last-Modified", formatdate(st.st_mtime, usegmt=True))
        self.send_header("Cache-Control", cache_hdr)
        self.send_header("X-Content-Type-Options", "nosniff")
        if req_path.startswith("/admin"):
            self.send_header("X-Frame-Options", "SAMEORIGIN")
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def _serve_dynamic_html(self, html_str, status_code=200):
        raw = html_str.encode("utf-8")
        etag = f'"dyn-{hashlib.md5(raw).hexdigest()}"'
        if status_code == 200 and self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.end_headers()
            return
        accept_enc = (self.headers.get("Accept-Encoding") or "").lower()
        use_gzip = "gzip" in accept_enc and len(raw) >= 512
        payload = gzip.compress(raw, compresslevel=5) if use_gzip else raw
        self.send_response(status_code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "no-store" if status_code != 200 else "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        req_path = parsed.path

        # 1. API Endpoints
        if req_path.startswith("/api/admin/feedback") or req_path in ("/api/feedback", "/api/feedback.php"):
            from api.feedback import handler as FeedbackHandler
            return self._dispatch_api(FeedbackHandler, "GET")

        if req_path.startswith("/api/admin/") or req_path == "/api/seo":
            from api.admin_api import handler as AdminApiHandler
            return self._dispatch_api(AdminApiHandler, "GET")

        if req_path in ("/sitemap.xml", "/sitemap-posts.xml", "/sitemap-images.xml", "/api/sitemap"):
            from api.sitemap import handler as SitemapHandler
            return self._dispatch_api(SitemapHandler, "GET")

        if req_path in ("/robots.txt", "/api/robots"):
            from api.robots import handler as RobotsHandler
            return self._dispatch_api(RobotsHandler, "GET")

        if req_path.startswith("/api/page") or req_path.startswith("/p/"):
            from api.page import handler as PageHandler
            return self._dispatch_api(PageHandler, "GET")

        if req_path in ("/api/image_proxy", "/api/image_proxy.php"):
            from api.image_proxy import handler as ImageProxyHandler
            return self._dispatch_api(ImageProxyHandler, "GET")

        if req_path in ("/api/download", "/api/download.php"):
            from api.download import handler as DownloadHandler
            return self._dispatch_api(DownloadHandler, "GET")

        if req_path in ("/api/extract", "/api/extract.php"):
            from api.extract import handler as ExtractHandler
            return self._dispatch_api(ExtractHandler, "GET")

        # 2. Cached SQLite Redirects Check (Skip assets, admin, api & binary files)
        norm_req = req_path.rstrip("/") or "/"
        is_static_file = req_path.lower().endswith(STATIC_EXTS)
        if not is_static_file and not norm_req.startswith(("/admin", "/api", "/assets", "/favicon")):
            try:
                from core import cms_engine, db
                cms_engine.ensure_db()
                rd_map = cms_engine.get_active_redirects_map()
                if norm_req in rd_map:
                    rd_id, rd_code, rd_tgt = rd_map[norm_req]
                    conn = db.get_conn()
                    try:
                        conn.execute("UPDATE redirects SET hits = hits + 1 WHERE id = ?", (rd_id,))
                        conn.commit()
                    finally:
                        conn.close()
                    self.send_response(rd_code)
                    self.send_header("Location", rd_tgt)
                    self.end_headers()
                    return
            except Exception:
                pass

        # 3. Live DB-Backed CMS / Blog Rendering + Static Asset Fallback
        if req_path in CLEAN_ROUTES and req_path.startswith("/admin"):
            rel = CLEAN_ROUTES[req_path].lstrip("/")
            abs_p = os.path.join(DIRECTORY, rel)
            if os.path.isfile(abs_p):
                return self._serve_optimized_file(abs_p, req_path)

        blocked_draft_or_blog = False
        is_blog_or_page = (
            req_path == "/blog"
            or req_path == "/blog.html"
            or req_path.startswith("/blog/")
            or (not req_path.startswith(("/admin", "/api", "/assets")) and (req_path in CLEAN_ROUTES or not is_static_file or req_path.lower().endswith(".html")))
        )
        if is_blog_or_page:
            try:
                from core import blog_renderer, cms_engine, db
                cms_engine.ensure_db()
                conn = db.get_conn()
                try:
                    norm_slug = req_path.strip("/").lower()
                    if norm_slug.endswith(".html"):
                        norm_slug = norm_slug[:-5]
                    if norm_slug.startswith("p/"):
                        norm_slug = norm_slug[2:]
                    if not norm_slug or norm_slug == "index" or norm_slug == "index.php":
                        norm_slug = "index"
                    elif norm_slug in ("about.php", "contact.php", "disclaimer.php"):
                        norm_slug = norm_slug[:-4]

                    if norm_slug == "blog":
                        s = cms_engine.get_settings_dict(conn)
                        html_out = blog_renderer.build_blog_index_html(
                            conn, cms_engine.build_header_html, cms_engine.build_footer_html, s,
                            extra_head=cms_engine.build_tracking_head_html(conn),
                            extra_footer=cms_engine.build_footer_scripts_html(conn),
                        )
                        return self._serve_dynamic_html(html_out, 200)
                    if norm_slug.startswith("blog/"):
                        post_slug = norm_slug.split("/", 1)[1]
                        post = conn.execute("SELECT * FROM blog_posts WHERE slug = ? AND status = 'published'", (post_slug,)).fetchone()
                        if post:
                            s = cms_engine.get_settings_dict(conn)
                            html_out = blog_renderer.build_blog_post_html(
                                conn, post, cms_engine.build_header_html, cms_engine.build_footer_html, s,
                                extra_head=cms_engine.build_tracking_head_html(conn),
                                extra_footer=cms_engine.build_footer_scripts_html(conn),
                            )
                            return self._serve_dynamic_html(html_out, 200)
                        blocked_draft_or_blog = True
                    else:
                        page_row = conn.execute("SELECT slug FROM pages WHERE slug = ?", (norm_slug,)).fetchone()
                        if page_row:
                            rendered = cms_engine.render_page_html(conn, norm_slug, allow_draft=(norm_slug == "404"))
                            if rendered:
                                return self._serve_dynamic_html(rendered, 404 if norm_slug == "404" else 200)
                            # Page exists in DB as draft / scheduled / private: never leak stale static HTML on disk
                            blocked_draft_or_blog = True
                finally:
                    conn.close()
            except Exception:
                pass

        if not blocked_draft_or_blog:
            if req_path in CLEAN_ROUTES:
                rel = CLEAN_ROUTES[req_path].lstrip("/")
                abs_p = os.path.join(DIRECTORY, rel)
                if os.path.isfile(abs_p):
                    return self._serve_optimized_file(abs_p, req_path)

            cand_rel = req_path.lstrip("/")
            if cand_rel:
                abs_cand = os.path.abspath(os.path.join(DIRECTORY, cand_rel))
                if abs_cand.startswith(DIRECTORY) and os.path.isfile(abs_cand):
                    return self._serve_optimized_file(abs_cand, req_path)
                if "." not in cand_rel:
                    abs_html = os.path.abspath(os.path.join(DIRECTORY, cand_rel + ".html"))
                    if abs_html.startswith(DIRECTORY) and os.path.isfile(abs_html):
                        return self._serve_optimized_file(abs_html, req_path)

        # 4. 404 Tracking & Dynamic CMS 404 Page
        if not req_path.startswith("/favicon.ico"):
            try:
                from core import cms_engine, db
                cms_engine.ensure_db()
                conn = db.get_conn()
                try:
                    now = db.utc_now()
                    ref = self.headers.get("Referer", "")[:240]
                    ua = self.headers.get("User-Agent", "")[:160]
                    conn.execute(
                        "INSERT INTO not_found_logs (path, referrer, user_agent, hits, last_seen_at) VALUES (?, ?, ?, 1, ?) "
                        "ON CONFLICT(path) DO UPDATE SET hits = hits + 1, referrer = excluded.referrer, last_seen_at = excluded.last_seen_at",
                        (req_path, ref, ua, now),
                    )
                    conn.commit()
                    html_404 = cms_engine.render_page_html(conn, "404", allow_draft=True)
                    if html_404:
                        body = html_404.encode("utf-8")
                        self.send_response(404)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.send_header("Content-Length", str(len(body)))
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        if self.command != "HEAD":
                            self.wfile.write(body)
                        return
                finally:
                    conn.close()
            except Exception:
                pass

        self.send_error(404, "Not Found")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-CSRF-Token, X-Requested-With")
        self.end_headers()

    def do_POST(self):
        req_path = urllib.parse.urlparse(self.path).path.rstrip("/")
        if req_path.startswith("/api/admin/feedback") or req_path in ("/api/feedback.php", "/api/feedback"):
            from api.feedback import handler as FeedbackHandler
            return self._dispatch_api(FeedbackHandler, "POST")
        if req_path.startswith("/api/admin/") or req_path == "/api/seo":
            from api.admin_api import handler as AdminApiHandler
            return self._dispatch_api(AdminApiHandler, "POST")
        if req_path in ("/api/extract.php", "/api/extract"):
            from api.extract import handler as ExtractHandler
            return self._dispatch_api(ExtractHandler, "POST")
        self.send_response(404)
        self.end_headers()

    def do_PATCH(self):
        req_path = urllib.parse.urlparse(self.path).path.rstrip("/")
        if req_path.startswith("/api/admin/feedback"):
            from api.feedback import handler as FeedbackHandler
            return self._dispatch_api(FeedbackHandler, "PATCH")
        if req_path.startswith("/api/admin/") or req_path == "/api/seo":
            from api.admin_api import handler as AdminApiHandler
            return self._dispatch_api(AdminApiHandler, "PATCH")
        return self.do_POST()

    def do_DELETE(self):
        req_path = urllib.parse.urlparse(self.path).path.rstrip("/")
        if req_path.startswith("/api/admin/feedback"):
            from api.feedback import handler as FeedbackHandler
            return self._dispatch_api(FeedbackHandler, "DELETE")
        if req_path.startswith("/api/admin/"):
            from api.admin_api import handler as AdminApiHandler
            return self._dispatch_api(AdminApiHandler, "DELETE")
        self.send_response(404)
        self.end_headers()


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 256


if __name__ == "__main__":
    server_address = ("127.0.0.1", PORT)
    httpd = ThreadedHTTPServer(server_address, ToolseraHandler)
    print(f"Toolsera Live Server running at http://127.0.0.1:{PORT}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        httpd.server_close()
