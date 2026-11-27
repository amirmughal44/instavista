"""TOOLSERA - Dynamic XML Sitemaps Endpoint (Main, Posts & Images)"""

from http.server import BaseHTTPRequestHandler
import os
import sys
import urllib.parse

_CUR_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_CUR_DIR)
for _p in (_ROOT_DIR, _CUR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core import cms_engine, db


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        cms_engine.ensure_db()
        path = urllib.parse.urlparse(self.path).path.lower()
        conn = db.get_conn()
        try:
            if "sitemap-posts" in path:
                xml_str = cms_engine.build_posts_sitemap_xml(conn)
            elif "sitemap-images" in path:
                xml_str = cms_engine.build_images_sitemap_xml(conn)
            else:
                xml_str = cms_engine.build_sitemap_xml(conn)
        finally:
            conn.close()
        body = xml_str.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/xml; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache, must-revalidate")
        self.end_headers()
        self.wfile.write(body)
