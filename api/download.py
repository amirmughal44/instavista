"""TOOLSERA - Hardened Chunked Media Download Proxy (SSRF Protected & Connection Pooled)"""

import base64
from http.server import BaseHTTPRequestHandler
import os
import re
import sys
import urllib.parse

_CUR_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_CUR_DIR)
for _p in (_ROOT_DIR, _CUR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core import http_client


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)

        v_encoded = query.get("v", [""])[0]
        if not v_encoded:
            self.send_error(400, "Missing video token")
            return

        try:
            cdn_url = base64.b64decode(v_encoded, validate=True).decode("utf-8").strip()
        except Exception:
            self.send_error(400, "Invalid token")
            return

        ok, err_or_url = http_client.validate_cdn_url(cdn_url)
        if not ok:
            self.send_error(403, err_or_url)
            return

        req_type = (query.get("type", ["video"])[0] or "video").strip().lower()
        raw_title = re.sub(r"[^a-zA-Z0-9_\-]", "_", query.get("title", ["instagram_media"])[0] or "instagram_media")[:64]
        if req_type == "audio":
            ext = ".mp3"
            content_type = "audio/mpeg"
        elif req_type in ("photo", "image", "jpg", "jpeg"):
            ext = ".jpg"
            content_type = "image/jpeg"
        else:
            ext = ".mp4"
            content_type = "video/mp4"
        filename = f"instavista_{raw_title}{ext}"

        try:
            res, err = http_client.fetch_cdn_safe(
                err_or_url,
                headers={"Accept": "*/*"},
                stream=True,
                timeout=30,
            )
            if err or res is None:
                self.send_error(403 if err and "Untrusted" in err else 502, err or "Upstream stream error")
                return

            try:
                if res.status_code not in (200, 206):
                    self.send_error(res.status_code, "Upstream media unavailable")
                    return
                is_inline = (query.get("inline", ["0"])[0] or "0").strip() == "1"
                content_len = res.headers.get("Content-Length")
                # On Vercel Serverless (4.5MB response payload ceiling), redirect large HD videos straight to signed Meta CDN
                if os.environ.get("VERCEL") and content_len:
                    try:
                        if int(content_len) > 3_800_000:
                            res.close()
                            self.send_response(302)
                            self.send_header("Location", err_or_url)
                            self.send_header("Cache-Control", "no-store")
                            self.end_headers()
                            return
                    except ValueError:
                        pass
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                if not is_inline:
                    self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                if content_len:
                    self.send_header("Content-Length", content_len)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Headers", "*")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()

                for chunk in res.iter_content(chunk_size=65536):
                    if chunk:
                        try:
                            self.wfile.write(chunk)
                        except Exception:
                            break
            finally:
                res.close()
        except Exception as e:
            try:
                self.send_error(500, f"Streaming error: {e}")
            except Exception:
                pass
