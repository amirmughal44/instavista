"""TOOLSERA - Dynamic robots.txt Endpoint"""

from http.server import BaseHTTPRequestHandler
import os
import sys

_CUR_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_CUR_DIR)
for _p in (_ROOT_DIR, _CUR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core import cms_engine, db


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        cms_engine.ensure_db()
        conn = db.get_conn()
        try:
            body = cms_engine.build_robots_txt(conn).encode("utf-8")
        finally:
            conn.close()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache, must-revalidate")
        self.end_headers()
        self.wfile.write(body)
