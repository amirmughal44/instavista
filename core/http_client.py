"""
TOOLSERA - Shared Pooled HTTP Client & Anti-SSRF CDN Proxy Helpers
Enforces strict HTTPS + Meta/Instagram CDN allowlist, rejects private/loopback/link-local
IPs across redirects, and reuses TCP/TLS connections via urllib3 HTTPAdapter pooling.
"""

import ipaddress
import itertools
import os
import re
import socket
import threading
import urllib.parse
import requests
from requests.adapters import HTTPAdapter


def _load_local_dotenv():
    """Load root .env into os.environ (setdefault) for local runs without overriding real host/Vercel env vars."""
    env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if not os.path.isfile(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k:
                    os.environ.setdefault(k, v)
    except Exception:
        pass


_load_local_dotenv()

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

ALLOWED_MEDIA_HOST_SUFFIXES = (
    "cdninstagram.com",
    "fbcdn.net",
    "instagram.com",
    "indown.io",
)

_SESSION = requests.Session()
_ADAPTER = HTTPAdapter(pool_connections=16, pool_maxsize=32)
_SESSION.mount("https://", _ADAPTER)
_SESSION.mount("http://", _ADAPTER)
_SESSION.headers.update({"User-Agent": USER_AGENT})

_PROXY_LOCK = threading.Lock()
_PROXY_CYCLE = None
_PROXY_LIST = []


def get_proxy_pool():
    """Parse PROXY_URLS or PROXY_URL env vars into a list of proxy endpoints."""
    raw = (os.environ.get("PROXY_URLS") or os.environ.get("PROXY_URL") or "").strip()
    if not raw:
        return []
    return [p.strip() for p in re.split(r"[\s,;]+", raw) if p.strip().startswith(("http://", "https://", "socks"))]


def get_rotating_proxies():
    """Return next requests-compatible proxies dict round-robin, or None if unconfigured."""
    global _PROXY_CYCLE, _PROXY_LIST
    with _PROXY_LOCK:
        cur = get_proxy_pool()
        if cur != _PROXY_LIST:
            _PROXY_LIST = cur
            _PROXY_CYCLE = itertools.cycle(cur) if cur else None
        if not _PROXY_CYCLE:
            return None
        proxy = next(_PROXY_CYCLE)
        return {"http": proxy, "https": proxy}


def get_http_session():
    """Return shared pooled requests.Session instance."""
    return _SESSION


def _is_forbidden_ip(ip_str):
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_cdn_url(raw_url):
    """Verify URL uses HTTPS, belongs to trusted Meta/Instagram CDN domains, and resolves publicly."""
    if not raw_url or len(raw_url) > 4096:
        return False, "Missing or oversized URL"
    try:
        parsed = urllib.parse.urlparse(raw_url.strip())
    except Exception:
        return False, "Malformed URL"

    if parsed.scheme.lower() != "https":
        return False, "Only HTTPS upstream CDN URLs are permitted"

    host = (parsed.hostname or "").rstrip(".").lower()
    if not host:
        return False, "Missing upstream host"

    if not any(host == suf or host.endswith("." + suf) for suf in ALLOWED_MEDIA_HOST_SUFFIXES):
        return False, "Untrusted CDN host origin"

    try:
        infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return False, "Unable to resolve upstream CDN host"

    if not infos:
        return False, "No upstream addresses resolved"

    for info in infos:
        ip_addr = info[4][0]
        if _is_forbidden_ip(ip_addr):
            return False, "Forbidden internal or reserved IP target"

    return True, raw_url.strip()


def fetch_cdn_safe(url, headers=None, stream=False, timeout=15, max_redirects=3):
    """Fetch an allowlisted CDN URL while re-validating any HTTP redirect hops against SSRF."""
    cur_url = url
    req_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    for _ in range(max_redirects + 1):
        ok, res_or_err = validate_cdn_url(cur_url)
        if not ok:
            return None, res_or_err
        res = _SESSION.get(
            cur_url,
            headers=req_headers,
            stream=stream,
            timeout=timeout,
            allow_redirects=False,
        )
        if res.status_code in (301, 302, 303, 307, 308):
            loc = res.headers.get("Location", "").strip()
            res.close()
            if not loc:
                return None, "Invalid redirect target"
            cur_url = urllib.parse.urljoin(cur_url, loc)
            continue
        return res, None
    return None, "Too many upstream redirects"
