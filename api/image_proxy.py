"""TOOLSERA - Hardened Image Proxy Endpoint (SSRF Protected & Connection Pooled)"""

from http.server import BaseHTTPRequestHandler
import os
import sys
import urllib.parse

_CUR_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_CUR_DIR)
for _p in (_ROOT_DIR, _CUR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core import http_client

MAX_IMAGE_BYTES = 15 * 1024 * 1024  # 15 MB safety cap


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        target_url = (query.get("url", [""])[0] or "").strip()
        if not target_url:
            self.send_error(400, "Missing url parameter")
            return

        ok, err_or_url = http_client.validate_cdn_url(target_url)
        if not ok:
            self.send_error(403, err_or_url)
            return

        try:
            res, err = http_client.fetch_cdn_safe(
                err_or_url,
                headers={"Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8"},
                stream=True,
                timeout=12,
            )
            if err or res is None:
                self.send_error(403 if err and "Untrusted" in err else 502, err or "Upstream error")
                return

            try:
                if res.status_code != 200:
                    self.send_error(res.status_code, "Upstream image error")
                    return

                ctype = (res.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip().lower()
                if not ctype.startswith("image/") and ctype != "application/octet-stream":
                    self.send_error(415, "Upstream response is not an image")
                    return
                if ctype == "application/octet-stream":
                    ctype = "image/jpeg"

                chunks = []
                total = 0
                for chunk in res.iter_content(chunk_size=65536):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > MAX_IMAGE_BYTES:
                        self.send_error(413, "Image exceeds size limit")
                        return
                    chunks.append(chunk)
                payload = b"".join(chunks)

                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(payload)
            finally:
                res.close()
        except Exception as e:
            try:
                self.send_error(500, f"Image proxy error: {e}")
            except Exception:
                pass
