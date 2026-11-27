"""
TOOLSERA - Database-Backed Enterprise CMS & SEO Compiler Engine (v2)
Reads/writes relational state via api/db.py (SQLite), compiles static HTML pages,
sitemaps (main, posts, images), robots.txt, blog articles, cookie policy & 404,
manages revision snapshots, and supports live admin preview of drafts.
"""

import html as html_lib
import json
import os
import re
import time
import urllib.parse

_CUR_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_CUR_DIR)

import sys
for _p in (_ROOT_DIR, _CUR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core import blog_renderer, db

BASE_DIR = _ROOT_DIR
DATA_DIR = os.path.join(BASE_DIR, "data")

_DB_BOOTED = False
_REDIRECT_CACHE = None


def ensure_db():
    global _DB_BOOTED
    if not _DB_BOOTED:
        db.init_db()
        _DB_BOOTED = True


def get_active_redirects_map():
    """Return cached dict mapping normalized source_path -> (status_code, target_path, id)."""
    global _REDIRECT_CACHE
    if _REDIRECT_CACHE is not None:
        return _REDIRECT_CACHE
    conn = db.get_conn()
    try:
        rows = conn.execute("SELECT id, source_path, target_path, status_code FROM redirects WHERE is_active = 1").fetchall()
        _REDIRECT_CACHE = {
            (r["source_path"].rstrip("/") or "/"): (r["id"], int(r["status_code"] or 301), r["target_path"] or "/")
            for r in rows
        }
        return _REDIRECT_CACHE
    finally:
        conn.close()


def invalidate_redirect_cache():
    global _REDIRECT_CACHE
    _REDIRECT_CACHE = None


def esc(val):
    return html_lib.escape(str(val or ""), quote=True)


def strip_tags(raw):
    if not raw:
        return ""
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", str(raw)))).strip()


def sanitize_rich_html(raw):
    if not raw:
        return ""
    s = str(raw)
    s = re.sub(r"<\s*(script|iframe|object|embed|style|meta|link|base)[^>]*>.*?<\s*/\s*\1\s*>", "", s, flags=re.I | re.S)
    s = re.sub(r"<\s*/?\s*(script|iframe|object|embed|style|meta|link|base)[^>]*>", "", s, flags=re.I)
    s = re.sub(r"""\s+on[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", "", s, flags=re.I)
    s = re.sub(r"""(href|src)\s*=\s*(['"])\s*javascript:[^'"]*\2""", r'\1=\2#\2', s, flags=re.I)
    return s.strip()


def slug_to_filename(slug):
    clean = re.sub(r"[^a-z0-9\-]", "", (slug or "").lower().strip("/"))
    if not clean or clean == "index":
        return "index.html"
    return f"{clean}.html"


def slug_to_url_path(slug):
    clean = (slug or "").strip("/")
    if not clean or clean == "index":
        return "/"
    return f"/{clean}"


def is_valid_custom_slug(slug):
    return bool(re.match(r"^[a-z0-9][a-z0-9\-]{1,78}$", slug or "")) and slug not in {
        "admin", "api", "assets", "data", "includes", "scratch", "sitemap", "robots", "blog",
    }


def get_settings_dict(conn):
    rows = conn.execute("SELECT key, value FROM global_settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


def get_integrations_dict(conn):
    rows = conn.execute("SELECT * FROM integrations").fetchall()
    return {r["provider"]: dict(r) for r in rows}


def get_menu_items(conn, menu_key):
    row = conn.execute("SELECT id FROM navigation_menus WHERE menu_key = ?", (menu_key,)).fetchone()
    if not row:
        return []
    return [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM navigation_items WHERE menu_id = ? AND is_visible = 1 ORDER BY sort_order ASC, id ASC",
            (row["id"],),
        ).fetchall()
    ]


def publish_due_scheduled_pages(conn):
    now = db.utc_now()
    due = conn.execute(
        "SELECT id, slug FROM pages WHERE status = 'scheduled' AND scheduled_for != '' AND scheduled_for <= ?",
        (now,),
    ).fetchall()
    if due:
        for row in due:
            conn.execute(
                "UPDATE pages SET status = 'published', published_at = ?, updated_at = ? WHERE id = ?",
                (now, now, row["id"]),
            )
        conn.commit()
    return [r["slug"] for r in due]


def _prefix_url(url, prefix):
    if not prefix or not url or url.startswith(("http://", "https://", "#", "mailto:", "tel:")):
        return url
    return prefix + url.lstrip("/")


_TOOL_META = {
    "reels-downloader.html": (
        "Original 1080p MP4 reels &amp; MP3 audio.",
        '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><polygon points="23 7 16 12 23 17 23 7"></polygon><rect x="1" y="5" width="15" height="14" rx="2" ry="2"></rect></svg>',
    ),
    "story-viewer.html": (
        "Watch 24h stories silently with zero trace.",
        '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>',
    ),
    "profile-viewer.html": (
        "Inspect public profiles &amp; 1080p HD DPs.",
        '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle></svg>',
    ),
    "posts-viewer.html": (
        "Browse &amp; save uncompressed feed photos.",
        '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect><circle cx="8.5" cy="8.5" r="1.5"></circle><polyline points="21 15 16 10 5 21"></polyline></svg>',
    ),
    "hashtag-generator.html": (
        "Balanced 3-tier 30-tag Explore bundles.",
        '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="9" x2="20" y2="9"></line><line x1="4" y1="15" x2="20" y2="15"></line><line x1="10" y1="3" x2="8" y2="21"></line><line x1="16" y1="3" x2="14" y2="21"></line></svg>',
    ),
}


def build_header_html(conn, active_slug, prefix=""):
    s = get_settings_dict(conn)
    site_name = esc(s.get("site_name") or "InstaVista")
    logo_src = _prefix_url(s.get("logo_url") or "assets/images/logo.svg", prefix)
    home_href = _prefix_url("index.html", prefix)
    feedback_href = _prefix_url("index.html#feedback" if active_slug != "index" else "#feedback", prefix)
    items = get_menu_items(conn, "header_main")

    top_links = []
    tool_links = []
    drawer_tools = []
    drawer_resources = []
    active_file = slug_to_filename(active_slug)
    any_tool_active = False

    for it in items:
        raw_url = (it.get("url") or "").strip()
        if active_slug != "index" and raw_url.startswith("#"):
            raw_url = "index.html" + raw_url
        href = _prefix_url(raw_url, prefix)
        target_attr = ' target="_blank" rel="noopener"' if it.get("open_new_tab") else ""
        url_clean = raw_url.strip("/").removesuffix(".html") or "index"
        is_act = (
            (active_slug == "index" and url_clean in ("index", ""))
            or (active_slug == "blog" and url_clean == "blog")
            or (url_clean == active_slug)
        )
        cls_attr = ' class="active"' if is_act else ""
        lbl = esc(it.get("label") or "")
        key_url = raw_url.lstrip("/")

        if key_url in _TOOL_META:
            if is_act:
                any_tool_active = True
            desc, icon_svg = _TOOL_META[key_url]
            dd_cls = "nav-dd-item active" if is_act else "nav-dd-item"
            tool_links.append(
                f'<a href="{esc(href)}" class="{dd_cls}"{target_attr}>'
                f'<span class="nav-dd-icon">{icon_svg}</span>'
                f'<span class="nav-dd-copy"><span class="nav-dd-title">{lbl}</span><span class="nav-dd-sub">{desc}</span></span></a>'
            )
            drawer_tools.append(f'<a href="{esc(href)}"{cls_attr}{target_attr}>{lbl}</a>')
        else:
            if "#feedback" in raw_url:
                drawer_resources.append(f'<a href="{esc(href)}"{cls_attr}{target_attr}>{lbl}</a>')
                continue
            top_links.append(f'<li><a href="{esc(href)}"{cls_attr}{target_attr}>{lbl}</a></li>')
            drawer_resources.append(f'<a href="{esc(href)}"{cls_attr}{target_attr}>{lbl}</a>')

    if not any("about" in (it.get("url") or "") for it in items):
        drawer_resources.append(f'<a href="{esc(_prefix_url("about.html", prefix))}">About Us</a>')
    if not any("contact" in (it.get("url") or "") for it in items):
        drawer_resources.append(f'<a href="{esc(_prefix_url("contact.html", prefix))}">Contact Us</a>')

    # Insert Tools dropdown cleanly right after Home
    if tool_links:
        trig_cls = "nav-dropdown-trigger active" if any_tool_active else "nav-dropdown-trigger"
        dd_html = (
            f'<li class="nav-item-dropdown">'
            f'<button type="button" class="{trig_cls}" aria-expanded="false" aria-haspopup="true">'
            f'<span>Tools</span>'
            f'<svg class="nav-dd-chevron" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="6 9 12 15 18 9"/></svg>'
            f'</button>'
            f'<div class="nav-dropdown-panel" role="menu">' + "".join(tool_links) + '</div></li>'
        )
        insert_pos = 1 if top_links else 0
        top_links.insert(insert_pos, dd_html)

    drawer_html = ""
    if drawer_tools:
        drawer_html += '<div class="mobile-drawer-label">Instagram Tools</div>\n            ' + "\n            ".join(drawer_tools) + "\n            "
    if drawer_resources:
        drawer_html += '<div class="mobile-drawer-label">Resources &amp; Legal</div>\n            ' + "\n            ".join(drawer_resources)

    return (
        f'<div class="container header-inner">\n'
        f'            <a href="{esc(home_href)}" class="brand-link" aria-label="{site_name} Home">\n'
        f'                <img src="{esc(logo_src)}" alt="{site_name}" width="149" height="32" class="brand-logo-img">\n'
        f'            </a>\n'
        f'            <nav aria-label="Main Navigation">\n'
        f'                <ul class="nav-links">\n                    ' + "\n                    ".join(top_links) + "\n                </ul>\n"
        f'            </nav>\n'
        f'            <div class="header-action">\n'
        f'                <a href="{esc(feedback_href)}" class="header-cta-link">Feedback</a>\n'
        f'                <button type="button" class="mobile-menu-btn" id="mobileMenuBtn" aria-label="Toggle navigation menu" aria-expanded="false" aria-controls="mobileDrawer">\n'
        f'                    <svg class="icon-menu" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="4" y1="12" x2="20" y2="12"></line><line x1="4" y1="6" x2="20" y2="6"></line><line x1="4" y1="18" x2="20" y2="18"></line></svg>\n'
        f'                    <svg class="icon-close" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="18" x2="18" y2="6"></line></svg>\n'
        f'                </button>\n'
        f'            </div>\n'
        f'        </div>\n'
        f'        <div class="mobile-drawer" id="mobileDrawer">\n            {drawer_html}\n        </div>\n'
        f'        <div class="drawer-backdrop" id="drawerBackdrop"></div>'
    )


def build_footer_html(conn, prefix=""):
    s = get_settings_dict(conn)
    site_name = esc(s.get("site_name") or "InstaVista")
    logo_src = _prefix_url(s.get("logo_url") or "assets/images/logo.svg", prefix)
    home_href = _prefix_url("index.html", prefix)
    brand_txt = esc(s.get("footer_brand_text") or "")
    author = esc(s.get("author") or "Adeel Ahmad")
    email = esc(s.get("contact_email") or "adeelahmed3376@gmail.com")
    disclaimer = sanitize_rich_html(s.get("footer_disclaimer_text") or "")
    copyright_txt = esc(s.get("copyright_text") or f"© 2026 {site_name}. All rights reserved.")
    dev_credit = esc(s.get("developer_credit_text") or f"Developed with precision by {author}")

    tools_links = "\n".join(
        f'<li><a href="{esc(_prefix_url(it["url"], prefix))}">{esc(it["label"])}</a></li>'
        for it in get_menu_items(conn, "footer_tools")
    )
    legal_links = "\n".join(
        f'<li><a href="{esc(_prefix_url(it["url"], prefix))}">{esc(it["label"])}</a></li>'
        for it in get_menu_items(conn, "footer_legal")
    )

    return (
        f'<div class="container">\n'
        f'            <div class="footer-top">\n'
        f'                <div class="footer-brand">\n'
        f'                    <a href="{esc(home_href)}" class="brand-link"><img src="{esc(logo_src)}" alt="{site_name}" width="149" height="32" class="brand-logo-img"></a>\n'
        f'                    <p>{brand_txt}</p>\n'
        f'                    <div class="dev-badge-wrap"><span class="dev-badge">Developed by <strong>{author}</strong></span></div>\n'
        f'                </div>\n'
        f'                <div class="footer-col"><h4>Instagram Tools</h4><ul>{tools_links}</ul></div>\n'
        f'                <div class="footer-col"><h4>Resources &amp; Legal</h4><ul>{legal_links}</ul></div>\n'
        f'                <div class="footer-col"><h4>Direct Support</h4><p class="footer-email-text">Inquiries, questions, or feedback?</p>'
        f'<a href="mailto:{email}" class="footer-mail-link"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">'
        f'<path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"></path>'
        f'<polyline points="22,6 12,13 2,6"></polyline></svg><span>{email}</span></a></div>\n'
        f'            </div>\n'
        f'            <div class="footer-bottom">\n'
        f'                <p class="disclaimer-text"><strong>Disclaimer:</strong> {disclaimer}</p>\n'
        f'                <div class="footer-bottom-flex">\n'
        f'                    <p class="copyright-text">{copyright_txt}</p>\n'
        f'                    <p class="developer-credit-text">{dev_credit}</p>\n'
        f'                </div>\n'
        f'            </div>\n'
        f'        </div>'
    )


def get_full_page_bundle(conn, slug):
    """Load complete normalized page + SEO + schema + sections + FAQs dict."""
    row = conn.execute("SELECT * FROM pages WHERE slug = ?", (slug,)).fetchone()
    if not row:
        return None
    p = dict(row)
    pid = p["id"]
    seo_row = conn.execute("SELECT * FROM page_seo WHERE page_id = ?", (pid,)).fetchone()
    sc_row = conn.execute("SELECT * FROM schemas WHERE page_id = ?", (pid,)).fetchone()
    secs = [dict(r) for r in conn.execute("SELECT * FROM page_sections WHERE page_id = ? ORDER BY sort_order ASC, id ASC", (pid,)).fetchall()]
    faqs = [dict(r) for r in conn.execute("SELECT * FROM faqs WHERE page_id = ? ORDER BY sort_order ASC, id ASC", (pid,)).fetchall()]
    content_extra = {}
    try:
        content_extra = json.loads(p.get("content_json") or "{}")
    except Exception:
        content_extra = {}

    # Sync authoritative page columns cleanly over any legacy content_json keys
    content_extra["hero_pill"] = p.get("hero_pill") or ""
    content_extra["h1"] = p.get("h1") or ""
    content_extra["subtitle"] = p.get("subtitle") or ""
    if p.get("input_placeholder") or "input_placeholder" in content_extra or p.get("template") in ("home", "tool"):
        content_extra["input_placeholder"] = p.get("input_placeholder") or ""
    if p.get("cta_button_text") or "cta_button_text" in content_extra or p.get("template") in ("home", "tool"):
        content_extra["cta_button_text"] = p.get("cta_button_text") or ""

    p["seo"] = dict(seo_row) if seo_row else {}
    p["schema"] = dict(sc_row) if sc_row else {"schema_type": "WebPage", "auto_generate": 1, "custom_json_ld": "", "is_active": 1}
    p["sections"] = secs
    p["faqs"] = faqs
    p["content"] = content_extra
    return p


def _collect_visible_faqs(bundle):
    c = bundle.get("content", {})
    out = []
    if bundle.get("faqs"):
        for fq in bundle["faqs"]:
            if not fq.get("is_published", 1):
                continue
            q = strip_tags(fq.get("question", ""))
            a = strip_tags(fq.get("answer_html", ""))
            if q and a:
                out.append((q, a))
        return out
    for fq in c.get("faqs", []) or []:
        out.append((strip_tags(fq.get("question", "")), strip_tags(fq.get("answer_html", ""))))
    for cat in c.get("faq_categories", []) or []:
        for fq in cat.get("items", []) or []:
            out.append((strip_tags(fq.get("question", "")), strip_tags(fq.get("answer_html", ""))))
    for fq in c.get("extra_faqs", []) or []:
        out.append((strip_tags(fq.get("question", "")), strip_tags(fq.get("answer_html", ""))))
    return [(q, a) for q, a in out if q and a]


def build_tracking_head_html(conn):
    """Build verification tags, GA4, GTM, and Super Admin global <head> scripts cleanly once for pages and blog."""
    s = get_settings_dict(conn)
    integ = get_integrations_dict(conn)
    lines = []
    gsc = integ.get("gsc", {})
    if gsc.get("verification_code"):
        lines.append(f'    <meta name="google-site-verification" content="{esc(gsc["verification_code"])}">')
    bing = integ.get("bing", {})
    if bing.get("verification_code"):
        lines.append(f'    <meta name="msvalidate.01" content="{esc(bing["verification_code"])}">')
    ga4 = integ.get("ga4", {})
    ga4_id = (ga4.get("measurement_id") or "").strip()
    if ga4.get("is_enabled") and re.match(r"^G-[A-Z0-9]+$", ga4_id):
        lines.append(
            f'    <script async src="https://www.googletagmanager.com/gtag/js?id={ga4_id}"></script>\n'
            f"    <script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}"
            f"gtag('js',new Date());gtag('config','{ga4_id}');</script>"
        )
    gtm = integ.get("gtm", {})
    gtm_id = (gtm.get("measurement_id") or "").strip()
    if gtm.get("is_enabled") and re.match(r"^GTM-[A-Z0-9]+$", gtm_id):
        lines.append(
            f"    <script>(function(w,d,s,l,i){{w[l]=w[l]||[];w[l].push({{'gtm.start':new Date().getTime(),event:'gtm.js'}});"
            f"var f=d.getElementsByTagName(s)[0],j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;"
            f"j.src='https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);}})(window,document,'script','dataLayer','{gtm_id}');</script>"
        )
    if (s.get("custom_head_scripts") or "").strip():
        lines.append(f"    {s['custom_head_scripts'].strip()}")
    return "\n".join(lines)


def build_footer_scripts_html(conn):
    s = get_settings_dict(conn)
    fscript = (s.get("custom_footer_scripts") or "").strip()
    return f"\n    {fscript}\n" if fscript else ""


def build_seo_head_block(conn, slug):
    s = get_settings_dict(conn)
    bundle = get_full_page_bundle(conn, slug)
    if not bundle:
        return ""
    seo = bundle["seo"]
    sc = bundle["schema"]

    base_url = (s.get("base_url") or "https://toolsera.com").rstrip("/")
    site_name = s.get("site_name") or "InstaVista"
    author = s.get("author") or "Adeel Ahmad"
    url_path = bundle.get("url_path") or slug_to_url_path(slug)
    canonical = (seo.get("canonical_url") or "").strip() or (base_url + url_path)

    title = seo.get("title") or s.get("default_seo_title") or f"{bundle['nav_label']} - {site_name}"
    desc = seo.get("meta_description") or s.get("default_meta_description") or ""
    keywords = ", ".join([k for k in (seo.get("focus_keyword", ""), seo.get("secondary_keywords", "")) if k]).strip(", ")

    # Robots directives (supporting noarchive & nosnippet)
    r_parts = [p.strip() for p in (seo.get("robots_directive") or "index, follow").split(",") if p.strip()]
    if seo.get("robots_noarchive"):
        r_parts.append("noarchive")
    if seo.get("robots_nosnippet"):
        r_parts.append("nosnippet")
    robots = ", ".join(dict.fromkeys(r_parts))

    og_title = seo.get("og_title") or title
    og_desc = seo.get("og_description") or desc
    og_type = seo.get("og_type") or "website"
    og_img_raw = seo.get("og_image") or s.get("default_og_image") or "assets/images/instavista-og.png"
    og_img = og_img_raw if og_img_raw.startswith(("http://", "https://")) else f"{base_url}/{og_img_raw.lstrip('/')}"
    tw_card = seo.get("twitter_card") or "summary_large_image"
    tw_title = seo.get("twitter_title") or og_title
    tw_desc = seo.get("twitter_description") or og_desc
    tw_img_raw = seo.get("twitter_image") or og_img
    tw_img = tw_img_raw if tw_img_raw.startswith(("http://", "https://")) else f"{base_url}/{tw_img_raw.lstrip('/')}"

    lines = [
        f"<title>{esc(title)}</title>",
        f'    <meta name="description" content="{esc(desc)}">',
    ]
    if keywords:
        lines.append(f'    <meta name="keywords" content="{esc(keywords)}">')
    lines.extend([
        f'    <meta name="robots" content="{esc(robots)}">',
        f'    <meta name="author" content="{esc(author)}">',
        f'    <link rel="canonical" href="{esc(canonical)}">',
    ])

    # Hreflang support
    try:
        hreflangs = json.loads(seo.get("hreflang_json") or "[]")
        for hl in hreflangs:
            if hl.get("lang") and hl.get("url"):
                lines.append(f'    <link rel="alternate" hreflang="{esc(hl["lang"])}" href="{esc(hl["url"])}">')
    except Exception:
        pass

    lines.extend([
        f'    <meta property="og:site_name" content="{esc(site_name)}">',
        f'    <meta property="og:title" content="{esc(og_title)}">',
        f'    <meta property="og:description" content="{esc(og_desc)}">',
        f'    <meta property="og:type" content="{esc(og_type)}">',
        f'    <meta property="og:url" content="{esc(canonical)}">',
        f'    <meta property="og:image" content="{esc(og_img)}">',
        f'    <meta name="twitter:card" content="{esc(tw_card)}">',
        f'    <meta name="twitter:title" content="{esc(tw_title)}">',
        f'    <meta name="twitter:description" content="{esc(tw_desc)}">',
        f'    <meta name="twitter:image" content="{esc(tw_img)}">',
    ])
    if s.get("twitter_handle"):
        lines.append(f'    <meta name="twitter:site" content="{esc(s["twitter_handle"])}">')

    # Verifications, Analytics Integrations & Global Custom Head Scripts
    trk_html = build_tracking_head_html(conn)
    if trk_html:
        lines.append(trk_html)

    # JSON-LD Schemas (compliant & deduplicated)
    if sc.get("is_active", 1) and slug != "404":
        schemas = []
        if slug == "index" and s.get("org_schema_enabled", "1") == "1":
            try:
                same_as = json.loads(s.get("social_urls_json") or "[]")
            except Exception:
                same_as = []
            org = {"@context": "https://schema.org", "@type": "Organization", "name": site_name, "url": base_url + "/", "logo": og_img, "founder": {"@type": "Person", "name": author}}
            if same_as:
                org["sameAs"] = same_as
            schemas.append(org)
            schemas.append({"@context": "https://schema.org", "@type": "WebSite", "name": site_name, "url": base_url + "/", "potentialAction": {"@type": "SearchAction", "target": f"{base_url}/story-viewer?q={{search_term_string}}", "query-input": "required name=search_term_string"}})

        stype = sc.get("schema_type") or "WebPage"
        if sc.get("auto_generate", 1) and stype != "None":
            if stype in ("WebApplication", "SoftwareApplication"):
                schemas.append({"@context": "https://schema.org", "@type": stype, "name": title, "description": desc, "url": canonical, "applicationCategory": "UtilitiesApplication", "operatingSystem": "Any", "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}, "author": {"@type": "Person", "name": author}})
            elif stype != "FAQPage":
                schemas.append({"@context": "https://schema.org", "@type": stype, "name": title, "description": desc, "url": canonical, "isPartOf": {"@type": "WebSite", "name": site_name, "url": base_url + "/"}})

        if slug != "index":
            bc_label = seo.get("breadcrumb_label") or bundle["nav_label"]
            schemas.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Home", "item": base_url + "/"}, {"@type": "ListItem", "position": 2, "name": bc_label, "item": canonical}]})

        qa_pairs = _collect_visible_faqs(bundle)
        if qa_pairs and bundle.get("status") == "published":
            schemas.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qa_pairs]})

        if (sc.get("custom_json_ld") or "").strip():
            try:
                custom_obj = json.loads(sc["custom_json_ld"])
                schemas.append(custom_obj)
            except Exception:
                pass

        for obj in schemas:
            lines.append('    <script type="application/ld+json">\n' + json.dumps(obj, indent=2, ensure_ascii=False) + "\n    </script>")

    if (seo.get("custom_head_meta") or "").strip():
        lines.append(f"    {seo['custom_head_meta'].strip()}")

    return "\n".join(lines)


def _replace_marker(text, marker_name, new_inner):
    s_tag = f"<!-- CMS:{marker_name}_START -->"
    e_tag = f"<!-- CMS:{marker_name}_END -->"
    i_s = text.find(s_tag)
    i_e = text.find(e_tag)
    if i_s == -1 or i_e == -1 or i_e < i_s:
        return text
    return text[: i_s + len(s_tag)] + new_inner + text[i_e:]


_FAQ_CHEVRON = '<span class="faq-toggle-icon" aria-hidden="true"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"></polyline></svg></span>'


def _render_faq_items(items):
    out = []
    for idx, it in enumerate(items or []):
        q = esc(strip_tags(it.get("question", "")))
        a = sanitize_rich_html(it.get("answer_html", ""))
        if not q:
            continue
        if "<p" not in a.lower():
            a = f"<p>{a}</p>"
        cls = " active" if idx == 0 else ""
        out.append(f'<div class="faq-item{cls}">\n    <button type="button" class="faq-question"><span>{q}</span>{_FAQ_CHEVRON}</button>\n    <div class="faq-answer"><div class="faq-answer-inner">{a}</div></div>\n</div>')
    return "\n".join(out)


def _render_legal_or_custom_sections(sections_list):
    parts = []
    for sec in sections_list or []:
        if not sec.get("is_visible", 1):
            continue
        tag = sec.get("heading_tag", "h2").lower()
        if tag not in ("h2", "h3", "h4"):
            tag = "h2"
        h = sanitize_rich_html(sec.get("heading", ""))
        b = sanitize_rich_html(sec.get("body_html", ""))
        if h:
            parts.append(f"<{tag}>{h}</{tag}>")
        if b:
            parts.append(b)
    return "\n".join(parts)


def apply_cms_to_html(conn, html_text, slug):
    bundle = get_full_page_bundle(conn, slug)
    if not bundle:
        return html_text
    s = get_settings_dict(conn)
    c = bundle["content"]

    # Document Language & Favicon DB sync
    doc_lang = esc(s.get("language") or "en")
    html_text = re.sub(r'(<html\b[^>]*\blang=["\'])[^"\']*(["\'])', rf"\g<1>{doc_lang}\g<2>", html_text, count=1, flags=re.I)
    fav_href = esc((s.get("favicon_url") or "assets/images/favicon.svg").strip())
    html_text = re.sub(r'(<link\b[^>]*rel=["\'](?:shortcut\s+)?icon["\'][^>]*href=["\'])[^"\']*(["\'])', rf"\g<1>{fav_href}\g<2>", html_text, count=1, flags=re.I)

    # Header & Footer DB sync
    if "<!-- CMS:HEADER_START -->" in html_text:
        html_text = _replace_marker(html_text, "HEADER", "\n        " + build_header_html(conn, slug, prefix="") + "\n    ")
    if "<!-- CMS:FOOTER_START -->" in html_text:
        html_text = _replace_marker(html_text, "FOOTER", "\n        " + build_footer_html(conn, prefix="") + "\n    ")

    # Head SEO Block
    html_text = _replace_marker(html_text, "SEO_HEAD", "\n    " + build_seo_head_block(conn, slug) + "\n    ")

    # Hero / H1 / Subtitle
    html_text = _replace_marker(html_text, "HERO_PILL", esc(strip_tags(c.get("hero_pill", ""))))
    html_text = _replace_marker(html_text, "H1", sanitize_rich_html(c.get("h1", "")))
    html_text = _replace_marker(html_text, "SUBTITLE", sanitize_rich_html(c.get("subtitle", "")))

    if c.get("input_placeholder"):
        ph = esc(strip_tags(c["input_placeholder"]))
        html_text = re.sub(r'(<input[^>]*id="urlInput"[^>]*placeholder=")[^"]*(")', rf"\g<1>{ph}\g<2>", html_text, count=1, flags=re.S)
    if c.get("cta_button_text"):
        html_text = _replace_marker(html_text, "CTA_TEXT", esc(strip_tags(c["cta_button_text"])))

    # "What is..." section
    if "whatis" in c and "<!-- CMS:WHATIS_START -->" in html_text:
        wi = c["whatis"]
        if wi.get("visible", True):
            wi_html = f'\n                        <div class="what-is-badge-pill">{esc(strip_tags(wi.get("pill", "")))}</div>\n                        <h2 class="what-is-title">{sanitize_rich_html(wi.get("heading", ""))}</h2>\n                        {sanitize_rich_html(wi.get("body_html", ""))}\n                    '
            html_text = _replace_marker(html_text, "WHATIS", wi_html)
        else:
            html_text = _replace_marker(html_text, "WHATIS", "")

    # Features checklist
    if "features" in c and "<!-- CMS:FEATURES_START -->" in html_text:
        ft = c["features"]
        chk_svg = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>'
        items_html = [
            f'<div class="check-item"><div class="check-icon">{chk_svg}</div><div class="check-text"><strong>{esc(strip_tags(it.get("title", "")))}</strong> {sanitize_rich_html(it.get("text", ""))}</div></div>'
            for it in ft.get("items", [])
        ]
        ft_html = f'\n                        <h2 class="section-heading">{sanitize_rich_html(ft.get("heading", ""))}</h2>\n                        <p class="section-lead">{sanitize_rich_html(ft.get("lead", ""))}</p>\n                        <div class="features-checklist">\n                            ' + "\n                            ".join(items_html) + "\n                        </div>\n                    "
        html_text = _replace_marker(html_text, "FEATURES", ft_html)

    # Reviews Header
    if "reviews_header" in c and "<!-- CMS:REVIEWS_HDR_START -->" in html_text:
        rh = c["reviews_header"]
        rh_html = f'\n                    <div class="section-tag-pill">{esc(strip_tags(rh.get("pill", "")))}</div>\n                    <h2 class="section-heading" style="margin-top: 12px;">{sanitize_rich_html(rh.get("heading", ""))}</h2>\n                    <p class="section-subtitle">{sanitize_rich_html(rh.get("subtitle", ""))}</p>\n                '
        html_text = _replace_marker(html_text, "REVIEWS_HDR", rh_html)

    # How-To
    if "howto" in c and "<!-- CMS:HOWTO_START -->" in html_text:
        hw = c["howto"]
        steps_html = [
            f'<div class="check-item"><div class="check-icon">{idx}</div><div class="check-text"><strong>{esc(strip_tags(st.get("title", "")))}</strong> {sanitize_rich_html(st.get("text", ""))}</div></div>'
            for idx, st in enumerate(hw.get("steps", []), 1)
        ]
        hw_html = f'\n                <div class="section-header-center">\n                    <div class="section-tag-pill">{esc(strip_tags(hw.get("pill", "")))}</div>\n                    <h2 class="section-heading">{sanitize_rich_html(hw.get("heading", ""))}</h2>\n                    <p class="section-lead">{sanitize_rich_html(hw.get("subtitle", ""))}</p>\n                </div>\n                <div class="features-checklist" style="max-width: 760px; margin: 32px auto 0;">\n' + "\n".join(steps_html) + "\n                </div>\n            "
        html_text = _replace_marker(html_text, "HOWTO", hw_html)

    # Normalized sections & FAQs
    secs = bundle.get("sections", [])
    legal_secs = [r for r in secs if r["section_type"] == "legal_section"]
    custom_blks = [r for r in secs if r["section_type"] == "custom_seo_block"]

    if "<!-- CMS:SECTIONS_START -->" in html_text:
        src_secs = legal_secs or c.get("sections", [])
        html_text = _replace_marker(html_text, "SECTIONS", "\n            " + _render_legal_or_custom_sections(src_secs) + "\n        ")

    db_faqs = bundle.get("faqs", [])
    if "<!-- CMS:FAQ_SEC_START -->" in html_text:
        faqs_src = [f for f in db_faqs if f.get("is_published", 1)] if db_faqs else c.get("faqs", [])
        fh = esc(strip_tags(c.get("faq_pill") or "Frequently Asked Questions"))
        ftitle = sanitize_rich_html(c.get("faq_heading") or "Frequently Asked Questions")
        fsub = sanitize_rich_html(c.get("faq_subtitle") or "")
        hdr_cls = "section-header-center" if slug == "index" else "faq-header"
        lead_cls = "section-lead" if slug == "index" else "section-subtitle"
        faq_html = f'\n                <div class="{hdr_cls}">\n                    <div class="section-tag-pill">{fh}</div>\n                    <h2 class="section-heading" style="margin-top: 12px;">{ftitle}</h2>\n                    <p class="{lead_cls}">{fsub}</p>\n                </div>\n                <div class="faq-accordion-wrap">\n' + _render_faq_items(faqs_src) + "\n                </div>\n            "
        html_text = _replace_marker(html_text, "FAQ_SEC", faq_html)

    if slug == "faq" and "<!-- CMS:FAQ_CATS_START -->" in html_text:
        cats_map = {}
        for f in db_faqs:
            if f.get("is_published", 1):
                cats_map.setdefault(f.get("category_title") or "General", []).append(f)
        cat_cards = []
        cats_list = list(cats_map.items())
        for idx, (ctitle, items) in enumerate(cats_list):
            mb = ' style="margin-bottom: 24px;"' if idx < len(cats_list) - 1 else ""
            cat_cards.append(f'<div class="page-card"{mb}><div class="cat-group-header" style="margin-bottom: 16px;"><span class="cat-dot"></span><h2 style="font-size: 20px; font-weight: 600; color: var(--ink-primary);">{esc(ctitle)}</h2></div><div class="faq-accordion-wrap">{_render_faq_items(items)}</div></div>')
        html_text = _replace_marker(html_text, "FAQ_CATS", "\n        " + "\n        ".join(cat_cards) + "\n        ")

    if "contact" in c and "<!-- CMS:CONTACT_INFO_START -->" in html_text:
        ct = c["contact"]
        email = esc(strip_tags(ct.get("email") or s.get("contact_email") or "adeelahmed3376@gmail.com"))
        dev = esc(strip_tags(ct.get("developer") or s.get("contact_person") or "Adeel Ahmad"))
        resp = esc(strip_tags(ct.get("response_time") or s.get("contact_response_time") or "Within 24 Hours"))
        ct_html = (
            f'\n                    <h2>{sanitize_rich_html(ct.get("info_heading", "Direct Communication"))}</h2>\n'
            f'                    <p>{sanitize_rich_html(ct.get("info_text", ""))}</p>\n'
            f'                    <div class="contact-item"><div class="contact-icon"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"></path><polyline points="22,6 12,13 2,6"></polyline></svg></div><div><div class="contact-label">Official Email</div><div class="contact-val"><a href="mailto:{email}">{email}</a></div></div></div>\n'
            f'                    <div class="contact-item"><div class="contact-icon"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle></svg></div><div><div class="contact-label">Lead Developer</div><div class="contact-val">{dev}</div></div></div>\n'
            f'                    <div class="contact-item"><div class="contact-icon"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg></div><div><div class="contact-label">Response Time</div><div class="contact-val">{resp}</div></div></div>\n                '
        )
        html_text = _replace_marker(html_text, "CONTACT_INFO", ct_html)
        if "<!-- CMS:CONTACT_FORM_HDR_START -->" in html_text:
            html_text = _replace_marker(html_text, "CONTACT_FORM_HDR", sanitize_rich_html(ct.get("form_heading", "Send a Message")))

    # Custom SEO blocks & extra FAQs (for pages without dedicated FAQ section)
    if "<!-- CMS:CUSTOM_BLOCKS_START -->" in html_text:
        extra_faqs = [f for f in db_faqs if f.get("is_published", 1)] if (db_faqs and slug not in ("index", "posts-viewer", "faq")) else (c.get("extra_faqs") or [])
        cb_out = []
        vis_blks = [b for b in custom_blks if b.get("is_visible", 1)]
        if vis_blks or extra_faqs:
            cb_out.append('<section class="cms-seo-blocks-section"><div class="container">')
            for blk in vis_blks:
                pill = esc(strip_tags(blk.get("tag_pill", "")))
                tag = blk.get("heading_tag", "h2").lower()
                if tag not in ("h2", "h3"):
                    tag = "h2"
                cb_out.append('<div class="page-card" data-reveal style="margin-bottom: 24px;">')
                if pill:
                    cb_out.append(f'<div class="section-tag-pill" style="margin-bottom: 12px;">{pill}</div>')
                if blk.get("heading"):
                    cb_out.append(f'<{tag}>{sanitize_rich_html(blk["heading"])}</{tag}>')
                if blk.get("body_html"):
                    cb_out.append(sanitize_rich_html(blk["body_html"]))
                cb_out.append("</div>")
            if extra_faqs:
                cb_out.append('<div class="page-card" data-reveal style="margin-bottom: 24px;">')
                cb_out.append(f'<h2 style="margin-bottom: 18px;">{esc(strip_tags(c.get("extra_faq_heading") or "Frequently Asked Questions"))}</h2>')
                cb_out.append(f'<div class="faq-accordion-wrap">{_render_faq_items(extra_faqs)}</div></div>')
            cb_out.append("</div></section>")
        html_text = _replace_marker(html_text, "CUSTOM_BLOCKS", ("\n        " + "\n".join(cb_out) + "\n        ") if cb_out else "")

    # Optional page image replacements (`content.page_images`: {old_src: {src, alt}})
    for old_src, img_cfg in (c.get("page_images") or {}).items():
        new_src = img_cfg.get("src")
        new_alt = img_cfg.get("alt")
        if old_src and new_src:
            html_text = html_text.replace(old_src, new_src)
        if new_src and new_alt is not None:
            html_text = re.sub(
                rf'(<img\b[^>]*src=["\']{re.escape(new_src)}["\'][^>]*alt=["\'])[^"\']*(["\'])',
                rf"\g<1>{esc(new_alt)}\g<2>",
                html_text,
                flags=re.I,
            )

    if "<!-- CMS:FOOTER_SCRIPTS_START -->" in html_text:
        html_text = _replace_marker(html_text, "FOOTER_SCRIPTS", build_footer_scripts_html(conn))

    return html_text


def build_page_shell(conn, slug):
    """Build full Toolsera HTML shell for Legal, Custom, Cookie Policy, or 404 pages."""
    bundle = get_full_page_bundle(conn, slug)
    if not bundle:
        return None
    s = get_settings_dict(conn)
    c = bundle["content"]
    pill = esc(strip_tags(c.get("hero_pill", "")))
    h1_html = sanitize_rich_html(c.get("h1") or bundle["nav_label"])
    sub_html = sanitize_rich_html(c.get("subtitle") or "")
    header_inner = build_header_html(conn, slug, prefix="")
    footer_inner = build_footer_html(conn, prefix="")

    skeleton = f"""<!DOCTYPE html>
<html lang="{esc(s.get("language") or "en")}">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="referrer" content="no-referrer">
    <!-- CMS:SEO_HEAD_START -->
    <!-- CMS:SEO_HEAD_END -->
    <link rel="icon" type="image/svg+xml" href="{esc(s.get("favicon_url") or "assets/images/favicon.svg")}">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
    <link rel="preload" as="style" href="assets/css/style.css?v=20261128d">
    <link rel="stylesheet" href="assets/css/style.css?v=20261128d">
</head>
<body>
    <header class="site-header"><!-- CMS:HEADER_START -->{header_inner}<!-- CMS:HEADER_END --></header>
    <main class="page-container">
        <div class="page-header" data-reveal>
            <div class="section-tag-pill"><!-- CMS:HERO_PILL_START -->{pill}<!-- CMS:HERO_PILL_END --></div>
            <h1 class="page-title"><!-- CMS:H1_START -->{h1_html}<!-- CMS:H1_END --></h1>
            <p class="page-subtitle"><!-- CMS:SUBTITLE_START -->{sub_html}<!-- CMS:SUBTITLE_END --></p>
        </div>
        <div class="page-card" data-reveal>
            <!-- CMS:SECTIONS_START -->
            <!-- CMS:SECTIONS_END -->
        </div>
        <!-- CMS:CUSTOM_BLOCKS_START --><!-- CMS:CUSTOM_BLOCKS_END -->
    </main>
    <footer class="site-footer"><!-- CMS:FOOTER_START -->{footer_inner}<!-- CMS:FOOTER_END --></footer>
    <div id="toastContainer" class="toast-container" aria-live="polite"></div>
    <script defer src="assets/js/app.js?v=20261128c"></script>
    <!-- CMS:FOOTER_SCRIPTS_START --><!-- CMS:FOOTER_SCRIPTS_END -->
</body>
</html>"""
    return apply_cms_to_html(conn, skeleton, slug)


def render_page_html(conn, slug, allow_draft=False, preview_mode=False):
    publish_due_scheduled_pages(conn)
    bundle = get_full_page_bundle(conn, slug)
    if not bundle:
        return None
    if not allow_draft and (bundle.get("status") != "published" or bundle.get("visibility") != "public"):
        return None
    fpath = os.path.join(BASE_DIR, bundle["file_path"])
    if os.path.exists(fpath):
        with open(fpath, "r", encoding="utf-8") as f:
            raw = f.read()
        out = apply_cms_to_html(conn, raw, slug)
    else:
        out = build_page_shell(conn, slug)
    if preview_mode and out and "<base " not in out.lower():
        out = re.sub(r"(<head\b[^>]*>)", r'\1\n    <base href="/">', out, count=1, flags=re.I)
    return out


def build_sitemap_xml(conn):
    publish_due_scheduled_pages(conn)
    s = get_settings_dict(conn)
    base_url = (s.get("base_url") or "https://toolsera.com").rstrip("/")
    today = time.strftime("%Y-%m-%d", time.gmtime())
    seen = set()
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']

    rows = conn.execute(
        "SELECT p.slug, p.url_path, p.updated_at, ps.in_sitemap, ps.robots_directive, ps.sitemap_priority, ps.sitemap_changefreq "
        "FROM pages p JOIN page_seo ps ON ps.page_id = p.id "
        "WHERE p.status = 'published' AND p.visibility = 'public' AND ps.in_sitemap = 1 ORDER BY p.id ASC"
    ).fetchall()
    for r in rows:
        if "noindex" in (r["robots_directive"] or "").lower() or r["slug"] == "404":
            continue
        loc = base_url + r["url_path"]
        if loc in seen:
            continue
        seen.add(loc)
        lines.append(f"  <url><loc>{esc(loc)}</loc><lastmod>{esc((r['updated_at'] or today)[:10])}</lastmod><changefreq>{esc(r['sitemap_changefreq'])}</changefreq><priority>{esc(r['sitemap_priority'])}</priority></url>")

    posts = conn.execute("SELECT slug, updated_at, robots_directive FROM blog_posts WHERE status = 'published' ORDER BY id DESC").fetchall()
    if posts:
        blog_loc = f"{base_url}/blog"
        if blog_loc not in seen:
            seen.add(blog_loc)
            lines.append(f"  <url><loc>{esc(blog_loc)}</loc><lastmod>{today}</lastmod><changefreq>weekly</changefreq><priority>0.8</priority></url>")
        for bp in posts:
            if "noindex" in (bp["robots_directive"] or "").lower():
                continue
            loc = f"{base_url}/blog/{bp['slug']}"
            if loc not in seen:
                seen.add(loc)
                lines.append(f"  <url><loc>{esc(loc)}</loc><lastmod>{esc((bp['updated_at'] or today)[:10])}</lastmod><changefreq>monthly</changefreq><priority>0.7</priority></url>")

    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def build_posts_sitemap_xml(conn):
    s = get_settings_dict(conn)
    base_url = (s.get("base_url") or "https://toolsera.com").rstrip("/")
    today = time.strftime("%Y-%m-%d", time.gmtime())
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for bp in conn.execute("SELECT slug, updated_at, robots_directive FROM blog_posts WHERE status = 'published' ORDER BY id DESC").fetchall():
        if "noindex" in (bp["robots_directive"] or "").lower():
            continue
        lines.append(f"  <url><loc>{esc(base_url)}/blog/{esc(bp['slug'])}</loc><lastmod>{esc((bp['updated_at'] or today)[:10])}</lastmod><changefreq>monthly</changefreq><priority>0.7</priority></url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def build_images_sitemap_xml(conn):
    s = get_settings_dict(conn)
    base_url = (s.get("base_url") or "https://toolsera.com").rstrip("/")
    imgs = conn.execute("SELECT file_path, alt_text, title_text, caption FROM media ORDER BY id ASC").fetchall()
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">',
        f"  <url><loc>{esc(base_url)}/</loc>",
    ]
    for im in imgs:
        loc = f"{base_url}/{im['file_path'].lstrip('/')}"
        lines.append(f"    <image:image><image:loc>{esc(loc)}</image:loc><image:title>{esc(im['title_text'] or '')}</image:title><image:caption>{esc(im['caption'] or im['alt_text'] or '')}</image:caption></image:image>")
    lines.append("  </url>\n</urlset>")
    return "\n".join(lines) + "\n"


def build_robots_txt(conn):
    s = get_settings_dict(conn)
    raw = (s.get("robots_txt") or "").strip()
    if raw:
        return raw + "\n"
    base_url = (s.get("base_url") or "https://toolsera.com").rstrip("/")
    return f"User-agent: *\nAllow: /\nDisallow: /admin/\nDisallow: /api/\nDisallow: /data/\nSitemap: {base_url}/sitemap.xml\n"


def sync_page_to_disk(conn, slug):
    written = []
    bundle = get_full_page_bundle(conn, slug)
    if not bundle:
        return written
    rendered = render_page_html(conn, slug, allow_draft=False)
    fpath = os.path.join(BASE_DIR, bundle["file_path"])
    if rendered:
        try:
            with open(fpath, "w", encoding="utf-8") as f:
                f.write(rendered)
            written.append(bundle["file_path"])
        except OSError:
            pass
    elif bundle["status"] != "published" and not bundle["is_core"] and os.path.exists(fpath):
        # Unpublished custom page is removed from public static serving until republished
        try:
            os.remove(fpath)
        except OSError:
            pass
    written.extend(sync_infra_and_blog(conn))
    return written


def sync_infra_and_blog(conn):
    written = []
    s = get_settings_dict(conn)
    for name, body in (
        ("sitemap.xml", build_sitemap_xml(conn)),
        ("sitemap-posts.xml", build_posts_sitemap_xml(conn)),
        ("sitemap-images.xml", build_images_sitemap_xml(conn)),
        ("robots.txt", build_robots_txt(conn)),
    ):
        try:
            with open(os.path.join(BASE_DIR, name), "w", encoding="utf-8") as f:
                f.write(body)
            written.append(name)
        except OSError:
            pass

    # Compile /blog (blog.html) & /blog/<slug>.html
    try:
        trk_head = build_tracking_head_html(conn)
        ftr_scripts = build_footer_scripts_html(conn)
        blog_idx = blog_renderer.build_blog_index_html(conn, build_header_html, build_footer_html, s, extra_head=trk_head, extra_footer=ftr_scripts)
        with open(os.path.join(BASE_DIR, "blog.html"), "w", encoding="utf-8") as f:
            f.write(blog_idx)
        written.append("blog.html")

        blog_dir = os.path.join(BASE_DIR, "blog")
        os.makedirs(blog_dir, exist_ok=True)
        pub_posts = conn.execute("SELECT * FROM blog_posts WHERE status = 'published'").fetchall()
        pub_files = set()
        for post in pub_posts:
            fname = f"{post['slug']}.html"
            pub_files.add(fname)
            phtml = blog_renderer.build_blog_post_html(conn, post, build_header_html, build_footer_html, s, extra_head=trk_head, extra_footer=ftr_scripts)
            with open(os.path.join(blog_dir, fname), "w", encoding="utf-8") as f:
                f.write(phtml)
            written.append(f"blog/{fname}")
        # Clean up drafted/deleted static blog files
        for existing in os.listdir(blog_dir):
            if existing.endswith(".html") and existing not in pub_files:
                os.remove(os.path.join(blog_dir, existing))
    except OSError:
        pass
    return written


def sync_all_to_disk(conn):
    publish_due_scheduled_pages(conn)
    written = []
    for row in conn.execute("SELECT slug FROM pages ORDER BY id ASC").fetchall():
        rendered = render_page_html(conn, row["slug"], allow_draft=False)
        if rendered:
            bundle = get_full_page_bundle(conn, row["slug"])
            try:
                with open(os.path.join(BASE_DIR, bundle["file_path"]), "w", encoding="utf-8") as f:
                    f.write(rendered)
                written.append(bundle["file_path"])
            except OSError:
                pass
    written.extend(sync_infra_and_blog(conn))
    return written


def create_revision_snapshot(conn, page_id, summary, username):
    cur_max = conn.execute("SELECT COALESCE(MAX(version_num), 0) FROM page_revisions WHERE page_id = ?", (page_id,)).fetchone()[0]
    row = conn.execute("SELECT slug FROM pages WHERE id = ?", (page_id,)).fetchone()
    if not row:
        return
    bundle = get_full_page_bundle(conn, row["slug"])
    snap = json.dumps(bundle, ensure_ascii=False)
    conn.execute(
        "INSERT INTO page_revisions (page_id, version_num, summary, snapshot_json, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (page_id, cur_max + 1, summary or "Saved changes", snap, username or "admin", db.utc_now()),
    )
