"""TOOLSERA - Server-Side Dynamic CMS Page Renderer, Redirects & 404 Tracker"""

from http.server import BaseHTTPRequestHandler
import os
import sys
import urllib.parse

_CUR_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_CUR_DIR)
for _p in (_ROOT_DIR, _CUR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core import blog_renderer, cms_engine, db


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        cms_engine.ensure_db()
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        slug = (params.get("slug", [""])[0] or parsed.path.strip("/")).strip("/").lower()
        if slug.startswith("p/"):
            slug = slug[2:]
        if not slug or slug == "api/page":
            slug = "index"

        conn = db.get_conn()
        try:
            req_path = "/" + slug if slug != "index" else "/"
            norm_req = req_path.rstrip("/") or "/"
            rd_map = cms_engine.get_active_redirects_map()
            if norm_req in rd_map:
                rd_id, rd_code, rd_tgt = rd_map[norm_req]
                conn.execute("UPDATE redirects SET hits = hits + 1 WHERE id = ?", (rd_id,))
                conn.commit()
                self.send_response(rd_code)
                self.send_header("Location", rd_tgt)
                self.end_headers()
                return

            rendered = None
            if slug == "blog":
                s = cms_engine.get_settings_dict(conn)
                rendered = blog_renderer.build_blog_index_html(
                    conn, cms_engine.build_header_html, cms_engine.build_footer_html, s,
                    extra_head=cms_engine.build_tracking_head_html(conn),
                    extra_footer=cms_engine.build_footer_scripts_html(conn),
                )
            elif slug.startswith("blog/"):
                post_slug = slug.split("/", 1)[1].removesuffix(".html")
                post = conn.execute("SELECT * FROM blog_posts WHERE slug = ? AND status = 'published'", (post_slug,)).fetchone()
                if post:
                    s = cms_engine.get_settings_dict(conn)
                    rendered = blog_renderer.build_blog_post_html(
                        conn, post, cms_engine.build_header_html, cms_engine.build_footer_html, s,
                        extra_head=cms_engine.build_tracking_head_html(conn),
                        extra_footer=cms_engine.build_footer_scripts_html(conn),
                    )
            else:
                rendered = cms_engine.render_page_html(conn, slug, allow_draft=False)
            if not rendered:
                # Log 404 & serve CMS 404 page cleanly
                now = db.utc_now()
                ref = self.headers.get("Referer", "")[:240]
                ua = self.headers.get("User-Agent", "")[:160]
                conn.execute(
                    "INSERT INTO not_found_logs (path, referrer, user_agent, hits, last_seen_at) VALUES (?, ?, ?, 1, ?) "
                    "ON CONFLICT(path) DO UPDATE SET hits = hits + 1, referrer = excluded.referrer, last_seen_at = excluded.last_seen_at",
                    (req_path, ref, ua, now),
                )
                conn.commit()
                rendered_404 = cms_engine.render_page_html(conn, "404", allow_draft=True) or "<h1>404 - Page Not Found</h1>"
                body_404 = rendered_404.encode("utf-8")
                self.send_response(404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body_404)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body_404)
                return

            body = rendered.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.end_headers()
            self.wfile.write(body)
        finally:
            conn.close()
