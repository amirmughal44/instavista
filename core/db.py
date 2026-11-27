"""
TOOLSERA - Enterprise CMS & SEO Relational Database Layer (SQLite)
Normalized schema across 23+ tables with automatic migrations, indexes,
idempotent seeding from existing pages/JSON/media, RBAC roles/permissions,
and safe read-only serverless fallback (/tmp).
"""

import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "toolsera_cms.db")
TMP_DB_PATH = "/tmp/toolsera_cms.db"
LEGACY_JSON_PATH = os.path.join(DATA_DIR, "seo_cms.json")
LEGACY_FEEDBACK_PATH = os.path.join(DATA_DIR, "feedbacks.json")

_DB_PATH_LOCK = threading.Lock()
_CACHED_DB_PATH = None
_IS_EPHEMERAL_TMP = False
_WAL_CONFIGURED_FOR = set()


def utc_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password, stored_hash):
    try:
        alg, salt, expected = stored_hash.split("$", 2)
        if alg != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
        return secrets.compare_digest(dk, expected)
    except Exception:
        return False


def get_active_db_path():
    """Probe writable data/toolsera_cms.db once per process; fall back cleanly to /tmp on Vercel."""
    global _CACHED_DB_PATH, _IS_EPHEMERAL_TMP
    if _CACHED_DB_PATH:
        return _CACHED_DB_PATH
    with _DB_PATH_LOCK:
        if _CACHED_DB_PATH:
            return _CACHED_DB_PATH
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            probe = os.path.join(DATA_DIR, ".db_probe")
            with open(probe, "w", encoding="utf-8") as f:
                f.write("1")
            os.remove(probe)
            _CACHED_DB_PATH = DB_PATH
            _IS_EPHEMERAL_TMP = False
        except OSError:
            if not os.path.exists(TMP_DB_PATH) and os.path.exists(DB_PATH):
                try:
                    shutil.copy2(DB_PATH, TMP_DB_PATH)
                except OSError:
                    pass
            _CACHED_DB_PATH = TMP_DB_PATH
            _IS_EPHEMERAL_TMP = True
        return _CACHED_DB_PATH


def is_ephemeral_storage():
    get_active_db_path()
    return _IS_EPHEMERAL_TMP


def get_conn():
    db_file = get_active_db_path()
    conn = sqlite3.connect(db_file, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    if db_file not in _WAL_CONFIGURED_FOR:
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
        except sqlite3.Error:
            pass
        _WAL_CONFIGURED_FOR.add(db_file)
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS permissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    label TEXT NOT NULL,
    category TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS role_permissions (
    role_id INTEGER NOT NULL,
    permission_id INTEGER NOT NULL,
    PRIMARY KEY (role_id, permission_id),
    FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE,
    FOREIGN KEY (permission_id) REFERENCES permissions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS admin_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role_id INTEGER NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    last_login_at TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (role_id) REFERENCES roles(id)
);

CREATE TABLE IF NOT EXISTS pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    file_path TEXT NOT NULL,
    url_path TEXT NOT NULL,
    template TEXT NOT NULL DEFAULT 'custom',
    nav_label TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'published',
    visibility TEXT NOT NULL DEFAULT 'public',
    scheduled_for TEXT DEFAULT '',
    published_at TEXT DEFAULT '',
    is_core INTEGER NOT NULL DEFAULT 0,
    is_legal INTEGER NOT NULL DEFAULT 0,
    hero_pill TEXT DEFAULT '',
    h1 TEXT DEFAULT '',
    subtitle TEXT DEFAULT '',
    input_placeholder TEXT DEFAULT '',
    cta_button_text TEXT DEFAULT '',
    content_json TEXT NOT NULL DEFAULT '{}',
    word_count INTEGER NOT NULL DEFAULT 0,
    updated_by TEXT DEFAULT 'system',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pages_slug ON pages(slug);
CREATE INDEX IF NOT EXISTS idx_pages_status ON pages(status);

CREATE TABLE IF NOT EXISTS page_sections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL,
    section_key TEXT NOT NULL,
    section_type TEXT NOT NULL DEFAULT 'rich_section',
    tag_pill TEXT DEFAULT '',
    heading_tag TEXT NOT NULL DEFAULT 'h2',
    heading TEXT DEFAULT '',
    body_html TEXT DEFAULT '',
    config_json TEXT DEFAULT '{}',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_visible INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_page_sections_page ON page_sections(page_id, sort_order);

CREATE TABLE IF NOT EXISTS page_revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL,
    version_num INTEGER NOT NULL,
    summary TEXT DEFAULT '',
    snapshot_json TEXT NOT NULL,
    created_by TEXT DEFAULT 'admin',
    created_at TEXT NOT NULL,
    FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_revisions_page ON page_revisions(page_id, version_num DESC);

CREATE TABLE IF NOT EXISTS page_seo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL UNIQUE,
    title TEXT DEFAULT '',
    meta_description TEXT DEFAULT '',
    focus_keyword TEXT DEFAULT '',
    secondary_keywords TEXT DEFAULT '',
    search_intent TEXT DEFAULT 'informational',
    canonical_url TEXT DEFAULT '',
    robots_directive TEXT NOT NULL DEFAULT 'index, follow',
    robots_noarchive INTEGER NOT NULL DEFAULT 0,
    robots_nosnippet INTEGER NOT NULL DEFAULT 0,
    og_title TEXT DEFAULT '',
    og_description TEXT DEFAULT '',
    og_image TEXT DEFAULT '',
    og_type TEXT NOT NULL DEFAULT 'website',
    twitter_card TEXT NOT NULL DEFAULT 'summary_large_image',
    twitter_title TEXT DEFAULT '',
    twitter_description TEXT DEFAULT '',
    twitter_image TEXT DEFAULT '',
    breadcrumb_label TEXT DEFAULT '',
    hreflang_json TEXT DEFAULT '[]',
    custom_head_meta TEXT DEFAULT '',
    in_sitemap INTEGER NOT NULL DEFAULT 1,
    sitemap_priority TEXT NOT NULL DEFAULT '0.8',
    sitemap_changefreq TEXT NOT NULL DEFAULT 'weekly',
    updated_at TEXT NOT NULL,
    FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS schemas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL UNIQUE,
    schema_type TEXT NOT NULL DEFAULT 'WebPage',
    auto_generate INTEGER NOT NULL DEFAULT 1,
    custom_json_ld TEXT DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS keywords (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword TEXT NOT NULL,
    page_id INTEGER,
    keyword_type TEXT NOT NULL DEFAULT 'secondary',
    search_intent TEXT NOT NULL DEFAULT 'informational',
    target_url TEXT DEFAULT '',
    search_volume INTEGER,
    keyword_difficulty INTEGER,
    current_ranking INTEGER,
    target_ranking INTEGER,
    competition TEXT DEFAULT '',
    country TEXT DEFAULT 'US',
    language TEXT DEFAULT 'en',
    status TEXT NOT NULL DEFAULT 'tracking',
    notes TEXT DEFAULT '',
    updated_at TEXT NOT NULL,
    FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_keywords_page ON keywords(page_id);

CREATE TABLE IF NOT EXISTS redirects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_path TEXT NOT NULL UNIQUE,
    target_path TEXT NOT NULL,
    status_code INTEGER NOT NULL DEFAULT 301,
    hits INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS media (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    file_path TEXT NOT NULL UNIQUE,
    mime_type TEXT DEFAULT 'image/png',
    file_size INTEGER NOT NULL DEFAULT 0,
    width INTEGER,
    height INTEGER,
    alt_text TEXT DEFAULT '',
    title_text TEXT DEFAULT '',
    caption TEXT DEFAULT '',
    description TEXT DEFAULT '',
    lazy_load INTEGER NOT NULL DEFAULT 1,
    used_on_json TEXT DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS blog_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    excerpt TEXT DEFAULT '',
    content_html TEXT NOT NULL DEFAULT '',
    featured_image_id INTEGER,
    featured_image_url TEXT DEFAULT '',
    author_name TEXT NOT NULL DEFAULT 'Adeel Ahmad',
    category_id INTEGER,
    status TEXT NOT NULL DEFAULT 'draft',
    show_toc INTEGER NOT NULL DEFAULT 1,
    reading_time_min INTEGER NOT NULL DEFAULT 1,
    seo_title TEXT DEFAULT '',
    seo_description TEXT DEFAULT '',
    focus_keyword TEXT DEFAULT '',
    canonical_url TEXT DEFAULT '',
    robots_directive TEXT NOT NULL DEFAULT 'index, follow',
    og_image TEXT DEFAULT '',
    published_at TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (featured_image_id) REFERENCES media(id) ON DELETE SET NULL,
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_blog_slug ON blog_posts(slug);
CREATE INDEX IF NOT EXISTS idx_blog_status ON blog_posts(status);

CREATE TABLE IF NOT EXISTS blog_post_tags (
    post_id INTEGER NOT NULL,
    tag_id INTEGER NOT NULL,
    PRIMARY KEY (post_id, tag_id),
    FOREIGN KEY (post_id) REFERENCES blog_posts(id) ON DELETE CASCADE,
    FOREIGN KEY (tag_id) REFERENCES tags(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS faqs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER,
    category_title TEXT DEFAULT 'General',
    question TEXT NOT NULL,
    answer_html TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_published INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_faqs_page ON faqs(page_id, sort_order);

CREATE TABLE IF NOT EXISTS navigation_menus (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    menu_key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS navigation_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    menu_id INTEGER NOT NULL,
    label TEXT NOT NULL,
    url TEXT NOT NULL,
    parent_id INTEGER,
    sort_order INTEGER NOT NULL DEFAULT 0,
    open_new_tab INTEGER NOT NULL DEFAULT 0,
    is_visible INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (menu_id) REFERENCES navigation_menus(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS global_settings (
    key TEXT PRIMARY KEY,
    value TEXT DEFAULT '',
    group_name TEXT NOT NULL DEFAULT 'general',
    is_secret INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS integrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    is_enabled INTEGER NOT NULL DEFAULT 0,
    measurement_id TEXT DEFAULT '',
    verification_code TEXT DEFAULT '',
    credentials_configured INTEGER NOT NULL DEFAULT 0,
    config_json TEXT DEFAULT '{}',
    last_synced_at TEXT DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS seo_audit_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL,
    score INTEGER NOT NULL DEFAULT 0,
    critical_count INTEGER NOT NULL DEFAULT 0,
    high_count INTEGER NOT NULL DEFAULT 0,
    medium_count INTEGER NOT NULL DEFAULT 0,
    low_count INTEGER NOT NULL DEFAULT 0,
    issues_json TEXT NOT NULL DEFAULT '[]',
    audited_at TEXT NOT NULL,
    FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS not_found_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL UNIQUE,
    referrer TEXT DEFAULT '',
    user_agent TEXT DEFAULT '',
    hits INTEGER NOT NULL DEFAULT 1,
    last_seen_at TEXT NOT NULL,
    resolved_to TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT DEFAULT 'system',
    action TEXT NOT NULL,
    entity_type TEXT DEFAULT '',
    entity_id TEXT DEFAULT '',
    details_json TEXT DEFAULT '{}',
    ip_address TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_activity_created ON activity_logs(created_at DESC);

CREATE TABLE IF NOT EXISTS feedbacks (
    id TEXT PRIMARY KEY,
    timestamp INTEGER NOT NULL,
    date TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT 'Anonymous Visitor',
    email TEXT NOT NULL DEFAULT 'None provided',
    subject TEXT NOT NULL DEFAULT 'General Feedback',
    category TEXT NOT NULL DEFAULT 'general',
    rating INTEGER NOT NULL DEFAULT 5,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'New',
    user_agent TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedbacks_status_ts ON feedbacks(status, timestamp DESC);
"""


DEFAULT_PERMISSIONS = [
    ("cms.view", "View Admin Dashboard & Pages", "content"),
    ("cms.edit", "Edit Page Content, Legal Pages & FAQs", "content"),
    ("cms.publish", "Publish / Unpublish / Schedule Pages", "content"),
    ("cms.delete", "Delete Custom Pages, Posts & Media", "content"),
    ("seo.edit", "Manage Meta Tags, Canonicals, Keywords & Schema", "seo"),
    ("seo.technical", "Manage Sitemap, Robots.txt & Redirects", "seo"),
    ("seo.scripts", "Edit Global Custom Head & Footer Scripts", "security"),
    ("blog.manage", "Create, Edit & Publish Blog Posts", "content"),
    ("media.manage", "Upload, Edit & Replace Media Library Assets", "media"),
    ("settings.manage", "Edit Site Identity, Header, Footer & Integrations", "settings"),
    ("users.manage", "Manage Admin Users & Roles", "system"),
    ("logs.view", "View Activity Logs, 404 Logs & Revisions", "system"),
]

DEFAULT_ROLES = {
    "super_admin": (
        "Super Admin",
        "Full system control including users, roles, global settings, and custom head/footer scripts.",
        [p[0] for p in DEFAULT_PERMISSIONS],
    ),
    "seo_manager": (
        "SEO Manager",
        "Manage all on-page SEO, keywords, schemas, sitemaps, robots.txt, redirects, blog, and content.",
        ["cms.view", "cms.edit", "cms.publish", "seo.edit", "seo.technical", "blog.manage", "media.manage", "logs.view"],
    ),
    "content_editor": (
        "Content Editor",
        "Create and edit page copy, FAQs, legal drafts, blog articles, and media without script or system access.",
        ["cms.view", "cms.edit", "blog.manage", "media.manage"],
    ),
    "viewer": (
        "Viewer",
        "Read-only access to dashboards, audits, keywords, and reports.",
        ["cms.view", "logs.view"],
    ),
}

DEFAULT_MENUS = {
    "header_main": (
        "Header Main Navigation",
        [
            ("Home", "index.html"),
            ("Story Viewer", "story-viewer.html"),
            ("Profile Viewer", "profile-viewer.html"),
            ("Posts", "posts-viewer.html"),
            ("Reels Downloader", "reels-downloader.html"),
            ("Hashtags", "hashtag-generator.html"),
            ("Pricing", "pricing.html"),
            ("Feedback", "index.html#feedback"),
            ("FAQ", "faq.html"),
            ("Blog", "blog.html"),
        ],
    ),
    "footer_tools": (
        "Footer Instagram Tools",
        [
            ("Reels Downloader", "reels-downloader.html"),
            ("Posts & Photos Viewer", "posts-viewer.html"),
            ("Anonymous Story Viewer", "story-viewer.html"),
            ("Profile Inspector & DP", "profile-viewer.html"),
            ("Hashtag Generator", "hashtag-generator.html"),
            ("Full HD DP Zoomer", "index.html#downloader"),
        ],
    ),
    "footer_legal": (
        "Footer Resources & Legal",
        [
            ("Pricing ($0 Free)", "pricing.html"),
            ("FAQ & Help", "faq.html"),
            ("Blog & SEO Guides", "blog.html"),
            ("Submit Feedback", "index.html#feedback"),
            ("Privacy Policy", "privacy.html"),
            ("Terms of Service", "terms.html"),
            ("Cookie Policy", "cookie-policy.html"),
            ("About Toolsera", "about.html"),
            ("Contact Support", "contact.html"),
            ("Legal Disclaimer", "disclaimer.html"),
        ],
    ),
}


def init_db():
    """Initialize SQLite schema, run idempotent migrations, and seed initial CMS data once."""
    conn = get_conn()
    now = utc_now()
    try:
        conn.executescript(SCHEMA_SQL)
        applied = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}

        if 1 not in applied:
            _migration_1_seed_rbac(conn, now)
            _migration_2_seed_settings_menus_integrations(conn, now)
            _migration_3_seed_pages_from_legacy_json(conn, now)
            _migration_4_seed_special_pages(conn, now)
            _migration_5_seed_media_and_blog(conn, now)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (1, "initial_enterprise_cms_v1", now),
            )
            conn.commit()

        if 2 not in applied:
            _migration_6_feedbacks_svg_and_prune(conn, now)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (2, "feedbacks_sqlite_svg_logo_and_prune_v2", now),
            )
            conn.commit()

        if 3 not in applied:
            _migration_7_instavista_rebrand(conn, now)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (3, "instavista_brand_identity_v3", now),
            )
            conn.commit()
    finally:
        conn.close()


def _migration_1_seed_rbac(conn, now):
    for code, label, cat in DEFAULT_PERMISSIONS:
        conn.execute(
            "INSERT OR IGNORE INTO permissions (code, label, category) VALUES (?, ?, ?)",
            (code, label, cat),
        )
    perm_map = {r["code"]: r["id"] for r in conn.execute("SELECT id, code FROM permissions").fetchall()}

    for slug, (name, desc, p_codes) in DEFAULT_ROLES.items():
        conn.execute(
            "INSERT OR IGNORE INTO roles (name, slug, description, created_at) VALUES (?, ?, ?, ?)",
            (name, slug, desc, now),
        )
        role_id = conn.execute("SELECT id FROM roles WHERE slug = ?", (slug,)).fetchone()["id"]
        for c in p_codes:
            if c in perm_map:
                conn.execute(
                    "INSERT OR IGNORE INTO role_permissions (role_id, permission_id) VALUES (?, ?)",
                    (role_id, perm_map[c]),
                )

    super_id = conn.execute("SELECT id FROM roles WHERE slug = 'super_admin'").fetchone()["id"]
    default_pw = os.environ.get("ADMIN_PASSWORD") or os.environ.get("ADMIN_TOKEN") or "toolsera_admin_2026"
    existing_user = conn.execute("SELECT id FROM admin_users WHERE username = 'admin'").fetchone()
    if not existing_user:
        conn.execute(
            "INSERT INTO admin_users (username, email, display_name, password_hash, role_id, is_active, created_at) "
            "VALUES (?, ?, ?, ?, ?, 1, ?)",
            ("admin", "adeelahmed3376@gmail.com", "Adeel Ahmad (Super Admin)", hash_password(default_pw), super_id, now),
        )


def _migration_2_seed_settings_menus_integrations(conn, now):
    legacy = {}
    if os.path.exists(LEGACY_JSON_PATH):
        try:
            with open(LEGACY_JSON_PATH, "r", encoding="utf-8") as f:
                legacy = json.load(f)
        except Exception:
            legacy = {}

    g = legacy.get("global", {})
    settings_rows = [
        ("site_name", g.get("site_name", "Toolsera"), "identity", 0),
        ("base_url", g.get("base_url", "https://toolsera.com"), "general", 0),
        ("default_seo_title", "Toolsera - Download Instagram Reels, Stories & Photos in 1080p HD", "general", 0),
        ("default_meta_description", "Free, anonymous Instagram Reels downloader, Story viewer, Profile DP zoomer, and AI Hashtag generator with 1080p quality.", "general", 0),
        ("logo_url", "assets/images/logo.png", "identity", 0),
        ("favicon_url", g.get("favicon", "assets/images/favicon.svg"), "identity", 0),
        ("default_og_image", g.get("default_og_image", "https://toolsera.com/assets/images/toolsera-logo.jpg"), "identity", 0),
        ("language", g.get("language", "en"), "general", 0),
        ("timezone", "Asia/Karachi", "general", 0),
        ("author", g.get("author", "Adeel Ahmad"), "identity", 0),
        ("twitter_handle", g.get("twitter_handle", ""), "social", 0),
        ("social_urls_json", json.dumps(g.get("org_same_as", [])), "social", 0),
        ("org_schema_enabled", "1" if g.get("org_schema_enabled", True) else "0", "identity", 0),
        ("contact_email", "adeelahmed3376@gmail.com", "contact", 0),
        ("contact_person", "Adeel Ahmad", "contact", 0),
        ("contact_response_time", "Within 24 Hours", "contact", 0),
        ("footer_brand_text", "Toolsera is a fast, watermark-free digital media utility engineered for high-quality, seamless asset downloads and anonymous Instagram viewing.", "footer", 0),
        ("footer_disclaimer_text", "Toolsera is an independent utility and is not affiliated with, endorsed by, or sponsored by Instagram or Meta Platforms, Inc. All trademarks and media belong to their respective creators.", "footer", 0),
        ("copyright_text", "© 2026 Toolsera. All rights reserved.", "footer", 0),
        ("developer_credit_text", "Developed with precision by Adeel Ahmad", "footer", 0),
        ("robots_txt", g.get("robots_txt", "User-agent: *\nAllow: /\nDisallow: /admin/\nDisallow: /api/\nDisallow: /data/\nSitemap: https://toolsera.com/sitemap.xml\n"), "technical", 0),
        ("custom_head_scripts", g.get("custom_head_html", ""), "scripts", 0),
        ("custom_footer_scripts", g.get("custom_footer_html", ""), "scripts", 0),
    ]
    for k, v, grp, sec in settings_rows:
        conn.execute(
            "INSERT OR IGNORE INTO global_settings (key, value, group_name, is_secret, updated_at) VALUES (?, ?, ?, ?, ?)",
            (k, str(v or ""), grp, sec, now),
        )

    for menu_key, (name, items) in DEFAULT_MENUS.items():
        conn.execute(
            "INSERT OR IGNORE INTO navigation_menus (menu_key, name, updated_at) VALUES (?, ?, ?)",
            (menu_key, name, now),
        )
        mid = conn.execute("SELECT id FROM navigation_menus WHERE menu_key = ?", (menu_key,)).fetchone()["id"]
        if conn.execute("SELECT COUNT(*) FROM navigation_items WHERE menu_id = ?", (mid,)).fetchone()[0] == 0:
            for idx, (lbl, url) in enumerate(items):
                conn.execute(
                    "INSERT INTO navigation_items (menu_id, label, url, sort_order, open_new_tab, is_visible) VALUES (?, ?, ?, ?, 0, 1)",
                    (mid, lbl, url, idx),
                )

    integrations_seed = [
        ("gsc", "Google Search Console", 1 if g.get("google_verification") else 0, "", g.get("google_verification", ""), 0, json.dumps({"property_url": g.get("base_url", "https://toolsera.com"), "service_account_note": "Add GSC OAuth/Service Account credentials on server to sync Search Analytics."})),
        ("ga4", "Google Analytics 4", 1 if g.get("ga4_id") else 0, g.get("ga4_id", ""), "", 1 if g.get("ga4_id") else 0, json.dumps({"property_id": "", "note": "Enter GA4 Measurement ID (G-XXXXXXXXXX) to enable gtag.js tracking."})),
        ("gtm", "Google Tag Manager", 1 if g.get("gtm_id") else 0, g.get("gtm_id", ""), "", 1 if g.get("gtm_id") else 0, json.dumps({"note": "Enter GTM Container ID (GTM-XXXXXXX)."})),
        ("bing", "Bing Webmaster Tools", 1 if g.get("bing_verification") else 0, "", g.get("bing_verification", ""), 1 if g.get("bing_verification") else 0, json.dumps({"note": "Verification meta tag (msvalidate.01) + IndexNow API support."})),
    ]
    for prov, dname, en, mid_val, vcode, cfgd, cfg_json in integrations_seed:
        conn.execute(
            "INSERT OR IGNORE INTO integrations (provider, display_name, is_enabled, measurement_id, verification_code, credentials_configured, config_json, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (prov, dname, en, mid_val, vcode, cfgd, cfg_json, now),
        )

    for rd in g.get("redirects", []) or []:
        src = (rd.get("from") or "").strip()
        dst = (rd.get("to") or "").strip()
        if src and dst:
            conn.execute(
                "INSERT OR IGNORE INTO redirects (source_path, target_path, status_code, is_active, created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?)",
                (src, dst, int(rd.get("code") or 301), now, now),
            )


def _migration_3_seed_pages_from_legacy_json(conn, now):
    if not os.path.exists(LEGACY_JSON_PATH):
        return
    try:
        with open(LEGACY_JSON_PATH, "r", encoding="utf-8") as f:
            legacy = json.load(f)
    except Exception:
        return

    legal_slugs = {"privacy", "terms", "disclaimer", "about", "contact", "cookie-policy"}
    core_slugs = {
        "index", "story-viewer", "profile-viewer", "posts-viewer", "reels-downloader",
        "hashtag-generator", "pricing", "faq", "privacy", "terms", "disclaimer", "about", "contact",
    }

    for slug, p in (legacy.get("pages") or {}).items():
        c = p.get("content", {})
        seo = p.get("seo", {})
        is_core = 1 if slug in core_slugs else 0
        is_legal = 1 if slug in legal_slugs else 0
        file_path = p.get("file") or ("index.html" if slug == "index" else f"{slug}.html")
        url_path = p.get("url_path") or ("/" if slug == "index" else f"/{slug}")
        content_extra = {k: v for k, v in c.items() if k not in ("hero_pill", "h1", "subtitle", "input_placeholder", "cta_button_text")}

        cur = conn.execute(
            "INSERT OR IGNORE INTO pages (slug, file_path, url_path, template, nav_label, status, visibility, published_at, "
            "is_core, is_legal, hero_pill, h1, subtitle, input_placeholder, cta_button_text, content_json, updated_by, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 'published', 'public', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'migration', ?, ?)",
            (
                slug, file_path, url_path, p.get("template", "custom"), p.get("nav_label", slug), now,
                is_core, is_legal, c.get("hero_pill", ""), c.get("h1", ""), c.get("subtitle", ""),
                c.get("input_placeholder", ""), c.get("cta_button_text", ""),
                json.dumps(content_extra, ensure_ascii=False), now, p.get("updated_at") or now,
            ),
        )
        if cur.rowcount == 0:
            continue
        page_id = cur.lastrowid

        # Populate normalized sections
        sort_idx = 0
        for sec in c.get("sections", []) or []:
            conn.execute(
                "INSERT INTO page_sections (page_id, section_key, section_type, heading_tag, heading, body_html, sort_order, is_visible, updated_at) "
                "VALUES (?, ?, 'legal_section', ?, ?, ?, ?, 1, ?)",
                (page_id, f"sec_{sort_idx}", sec.get("heading_tag", "h2"), sec.get("heading", ""), sec.get("body_html", ""), sort_idx, now),
            )
            sort_idx += 1

        for blk in c.get("custom_blocks", []) or []:
            conn.execute(
                "INSERT INTO page_sections (page_id, section_key, section_type, tag_pill, heading_tag, heading, body_html, sort_order, is_visible, updated_at) "
                "VALUES (?, ?, 'custom_seo_block', ?, ?, ?, ?, ?, 1, ?)",
                (page_id, f"blk_{sort_idx}", blk.get("tag_pill", ""), blk.get("heading_tag", "h2"), blk.get("heading", ""), blk.get("body_html", ""), sort_idx, now),
            )
            sort_idx += 1

        # Populate FAQs table
        f_order = 0
        for fq in c.get("faqs", []) or []:
            conn.execute(
                "INSERT INTO faqs (page_id, category_title, question, answer_html, sort_order, is_published, created_at, updated_at) VALUES (?, 'Main FAQ', ?, ?, ?, 1, ?, ?)",
                (page_id, fq.get("question", ""), fq.get("answer_html", ""), f_order, now, now),
            )
            f_order += 1
        for cat in c.get("faq_categories", []) or []:
            ctitle = cat.get("title", "General")
            for fq in cat.get("items", []) or []:
                conn.execute(
                    "INSERT INTO faqs (page_id, category_title, question, answer_html, sort_order, is_published, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                    (page_id, ctitle, fq.get("question", ""), fq.get("answer_html", ""), f_order, now, now),
                )
                f_order += 1
        for fq in c.get("extra_faqs", []) or []:
            conn.execute(
                "INSERT INTO faqs (page_id, category_title, question, answer_html, sort_order, is_published, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                (page_id, c.get("extra_faq_heading") or "Extra FAQs", fq.get("question", ""), fq.get("answer_html", ""), f_order, now, now),
            )
            f_order += 1

        # Populate PageSEO
        conn.execute(
            "INSERT INTO page_seo (page_id, title, meta_description, focus_keyword, secondary_keywords, search_intent, "
            "canonical_url, robots_directive, og_title, og_description, og_image, og_type, twitter_card, breadcrumb_label, "
            "in_sitemap, sitemap_priority, sitemap_changefreq, updated_at) VALUES (?, ?, ?, ?, ?, 'transactional', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                page_id, seo.get("title", ""), seo.get("description", ""), seo.get("focus_keyword", ""),
                seo.get("keywords", ""), seo.get("canonical", ""), seo.get("robots", "index, follow"),
                seo.get("og_title", ""), seo.get("og_description", ""), seo.get("og_image", ""),
                seo.get("og_type", "website"), seo.get("twitter_card", "summary_large_image"),
                p.get("nav_label", slug), 1 if seo.get("in_sitemap", True) else 0,
                str(seo.get("sitemap_priority", "0.8")), seo.get("sitemap_changefreq", "weekly"), now,
            ),
        )

        # Populate Schemas
        conn.execute(
            "INSERT INTO schemas (page_id, schema_type, auto_generate, custom_json_ld, is_active, updated_at) VALUES (?, ?, 1, ?, 1, ?)",
            (page_id, seo.get("schema_type", "WebPage"), seo.get("custom_schema_json", ""), now),
        )

        # Seed Keywords from focus + secondary keywords (no fake search volumes — NULL until entered or API connected!)
        fk = (seo.get("focus_keyword") or "").strip()
        if fk:
            conn.execute(
                "INSERT INTO keywords (keyword, page_id, keyword_type, search_intent, target_url, status, notes, updated_at) "
                "VALUES (?, ?, 'primary', ?, ?, 'targeting', 'Seeded from page focus keyword (enter volume manually or connect GSC/API)', ?)",
                (fk, page_id, "transactional" if p.get("template") in ("home", "tool") else "informational", url_path, now),
            )
        for sk in [k.strip() for k in (seo.get("keywords") or "").split(",") if k.strip()][:4]:
            if sk.lower() != fk.lower():
                conn.execute(
                    "INSERT INTO keywords (keyword, page_id, keyword_type, search_intent, target_url, status, updated_at) "
                    "VALUES (?, ?, 'secondary', 'informational', ?, 'tracking', ?)",
                    (sk, page_id, url_path, now),
                )

        # Initial Revision snapshot
        snap = json.dumps({"page": p}, ensure_ascii=False)
        conn.execute(
            "INSERT INTO page_revisions (page_id, version_num, summary, snapshot_json, created_by, created_at) VALUES (?, 1, 'Initial CMS baseline import', ?, 'system', ?)",
            (page_id, snap, now),
        )


def _migration_4_seed_special_pages(conn, now):
    """Ensure Cookie Policy (legal page) and Custom 404 Page exist in CMS."""
    specials = [
        {
            "slug": "cookie-policy",
            "file_path": "cookie-policy.html",
            "url_path": "/cookie-policy",
            "template": "legal",
            "nav_label": "Cookie Policy",
            "is_core": 1,
            "is_legal": 1,
            "h1": 'Cookie <span class="brand-purple-text">Policy</span>',
            "subtitle": "Last Updated: January 2026 • How Toolsera handles local storage and essential technical preferences.",
            "title": "Cookie Policy - Toolsera",
            "desc": "Learn how Toolsera handles minimal browser storage and keeps your anonymous Instagram viewing free of tracking cookies.",
            "focus_kw": "toolsera cookie policy",
            "schema_type": "WebPage",
            "sections": [
                ("h2", "1. What Are Cookies & Local Storage?", "<p>Cookies and browser storage entries (such as <code>sessionStorage</code>) are tiny values saved in your browser to remember basic preferences and maintain interface speed.</p>"),
                ("h2", "2. How Toolsera Uses Browser Storage", "<p>Toolsera is designed around privacy. We do not place invasive third-party advertising trackers during normal Instagram viewing.</p><ul><li><strong>Session Performance:</strong> Temporary storage remembers whether you have already seen the intro splash animation during your session.</li><li><strong>Admin Authentication:</strong> Encrypted admin session tokens are stored only for site administrators accessing <code>/admin</code>.</li></ul>"),
                ("h2", "3. Managing or Clearing Cookies", "<p>You can clear cookies and site data anytime inside Chrome, Safari, Edge, or Firefox settings without affecting your access to Toolsera tools.</p>"),
            ],
        },
        {
            "slug": "404",
            "file_path": "404.html",
            "url_path": "/404",
            "template": "legal",
            "nav_label": "404 Not Found Page",
            "is_core": 1,
            "is_legal": 0,
            "h1": '404 — Page <span class="brand-purple-text">Not Found</span>',
            "subtitle": "The page you requested may have moved, been renamed, or never existed.",
            "title": "Page Not Found (404) - Toolsera",
            "desc": "Sorry, we couldn't find that page on Toolsera. Return to our free Instagram Reels downloader, Story viewer, or Profile inspector.",
            "focus_kw": "",
            "schema_type": "WebPage",
            "robots": "noindex, follow",
            "in_sitemap": 0,
            "sections": [
                ("h2", "Helpful Toolsera Links", '<p>Try one of our popular free Instagram utilities instead:</p><ul><li><a href="index.html">Toolsera Home &amp; Video Downloader</a></li><li><a href="story-viewer.html">Anonymous Instagram Story Viewer</a></li><li><a href="profile-viewer.html">Instagram Profile Viewer &amp; 1080p DP Zoomer</a></li><li><a href="posts-viewer.html">Instagram Posts &amp; Photos Viewer</a></li><li><a href="hashtag-generator.html">AI Hashtag Generator</a></li></ul>'),
            ],
        },
    ]

    for sp in specials:
        existing = conn.execute("SELECT id FROM pages WHERE slug = ?", (sp["slug"],)).fetchone()
        if existing:
            continue
        cur = conn.execute(
            "INSERT INTO pages (slug, file_path, url_path, template, nav_label, status, visibility, published_at, is_core, is_legal, h1, subtitle, content_json, updated_by, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 'published', 'public', ?, ?, ?, ?, ?, ?, 'system', ?, ?)",
            (
                sp["slug"], sp["file_path"], sp["url_path"], sp["template"], sp["nav_label"], now,
                sp["is_core"], sp["is_legal"], sp["h1"], sp["subtitle"],
                json.dumps({"sections": [{"heading_tag": t, "heading": h, "body_html": b} for t, h, b in sp["sections"]]}),
                now, now,
            ),
        )
        pid = cur.lastrowid
        for idx, (htag, htxt, bhtml) in enumerate(sp["sections"]):
            conn.execute(
                "INSERT INTO page_sections (page_id, section_key, section_type, heading_tag, heading, body_html, sort_order, is_visible, updated_at) "
                "VALUES (?, ?, 'legal_section', ?, ?, ?, ?, 1, ?)",
                (pid, f"sec_{idx}", htag, htxt, bhtml, idx, now),
            )
        conn.execute(
            "INSERT INTO page_seo (page_id, title, meta_description, focus_keyword, robots_directive, og_title, og_description, in_sitemap, sitemap_priority, sitemap_changefreq, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, '0.4', 'monthly', ?)",
            (pid, sp["title"], sp["desc"], sp["focus_kw"], sp.get("robots", "index, follow"), sp["title"], sp["desc"], sp.get("in_sitemap", 1), now),
        )
        conn.execute(
            "INSERT INTO schemas (page_id, schema_type, auto_generate, is_active, updated_at) VALUES (?, ?, 1, 1, ?)",
            (pid, sp["schema_type"], now),
        )


def _migration_5_seed_media_and_blog(conn, now):
    """Inventory existing images in assets/images into media table + seed default blog taxonomy."""
    img_dir = os.path.join(BASE_DIR, "assets", "images")
    if os.path.exists(img_dir):
        for root_dir, _, files in os.walk(img_dir):
            for fname in sorted(files):
                ext = os.path.splitext(fname)[1].lower()
                if ext not in (".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"):
                    continue
                full = os.path.join(root_dir, fname)
                rel = os.path.relpath(full, BASE_DIR).replace("\\", "/")
                size = os.path.getsize(full)
                mime = {
                    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                    ".webp": "image/webp", ".svg": "image/svg+xml", ".gif": "image/gif",
                }.get(ext, "application/octet-stream")
                alt_default = "Toolsera Logo" if "logo" in fname.lower() else ("Toolsera Favicon" if "favicon" in fname.lower() else fname)
                conn.execute(
                    "INSERT OR IGNORE INTO media (filename, file_path, mime_type, file_size, alt_text, title_text, lazy_load, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
                    (fname, rel, mime, size, alt_default, fname, now, now),
                )

    for cname, cslug, cdesc in [
        ("Instagram Guides", "instagram-guides", "Step-by-step tutorials for downloading Reels, Stories, Photos, and Audio."),
        ("Creator Growth & SEO", "creator-growth", "Hashtag optimization, Explore Page reach, and social media workflows."),
    ]:
        conn.execute(
            "INSERT OR IGNORE INTO categories (name, slug, description, created_at) VALUES (?, ?, ?, ?)",
            (cname, cslug, cdesc, now),
        )

    for tname, tslug in [("Instagram Reels", "instagram-reels"), ("Story Viewer", "story-viewer"), ("Hashtags", "hashtags"), ("1080p HD", "1080p-hd")]:
        conn.execute("INSERT OR IGNORE INTO tags (name, slug, created_at) VALUES (?, ?, ?)", (tname, tslug, now))

    cat_id = conn.execute("SELECT id FROM categories WHERE slug = 'instagram-guides'").fetchone()["id"]
    if conn.execute("SELECT COUNT(*) FROM blog_posts").fetchone()[0] == 0:
        sample_html = (
            "<p>Saving public Instagram Reels, carousel photos, and stories in original 1080p quality requires zero login or watermarks when using Toolsera.</p>"
            "<h2>How to Save Public Instagram Videos Without Watermarks</h2>"
            "<p>Copy any public Reel share link from Instagram, paste it into the <a href=\"reels-downloader.html\">Toolsera Reels Downloader</a>, and pick MP4 1080p or MP3 Audio.</p>"
            "<h2>Viewing Stories Privately Without Leaving a Seen Receipt</h2>"
            "<p>For active 24-hour public stories, open our <a href=\"story-viewer.html\">Anonymous Instagram Story Viewer</a> and enter the creator username without logging into your own account.</p>"
        )
        conn.execute(
            "INSERT INTO blog_posts (slug, title, excerpt, content_html, featured_image_url, author_name, category_id, status, show_toc, reading_time_min, "
            "seo_title, seo_description, focus_keyword, robots_directive, published_at, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 'Adeel Ahmad', ?, 'published', 1, 2, ?, ?, ?, 'index, follow', ?, ?, ?)",
            (
                "how-to-download-instagram-reels-1080p-guide",
                "How to Download Instagram Reels in 1080p Without Watermark (Complete Guide)",
                "Learn the fastest, privacy-safe way to save public Instagram Reels, Stories, and HD DP photos without logging in.",
                sample_html,
                "assets/images/toolsera-logo.jpg",
                cat_id,
                "How to Download Instagram Reels in 1080p Without Watermark | Toolsera Blog",
                "Step-by-step guide to downloading uncompressed 1080p Instagram Reels and viewing stories anonymously for free.",
                "download instagram reels 1080p",
                now, now, now,
            ),
        )


def _migration_6_feedbacks_svg_and_prune(conn, now):
    """Migrate feedbacks.json into SQLite, switch default raster header logo to SVG, and prune audit history."""
    for fb_path in ("/tmp/toolsera_feedbacks.json", LEGACY_FEEDBACK_PATH):
        if os.path.exists(fb_path):
            try:
                with open(fb_path, "r", encoding="utf-8") as f:
                    items = json.load(f)
                if isinstance(items, list):
                    for it in items:
                        if not isinstance(it, dict) or not it.get("id") or not it.get("message"):
                            continue
                        rating = int(it.get("rating") or 5)
                        rating = min(5, max(1, rating))
                        conn.execute(
                            "INSERT OR IGNORE INTO feedbacks "
                            "(id, timestamp, date, name, email, subject, category, rating, message, status, user_agent, created_at, updated_at) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (
                                str(it["id"]),
                                int(it.get("timestamp") or 0),
                                str(it.get("date") or now),
                                str(it.get("name") or "Anonymous Visitor")[:120],
                                str(it.get("email") or "None provided")[:160],
                                str(it.get("subject") or "General Feedback")[:200],
                                str(it.get("category") or "general")[:60],
                                rating,
                                str(it["message"])[:2000],
                                str(it.get("status") or "New")[:30],
                                str(it.get("user_agent") or "")[:160],
                                now,
                                now,
                            ),
                        )
            except Exception:
                pass

    # Upgrade default header logo from 94KB PNG to crisp vector SVG without overwriting user-uploaded custom logos
    logo_row = conn.execute("SELECT value FROM global_settings WHERE key = 'logo_url'").fetchone()
    if logo_row and logo_row["value"] == "assets/images/logo.png":
        conn.execute(
            "UPDATE global_settings SET value = 'assets/images/logo.svg', updated_at = ? WHERE key = 'logo_url'",
            (now,),
        )

    # Register logo.svg in media table & drop dead splash PNG entries
    conn.execute("DELETE FROM media WHERE file_path LIKE 'assets/images/splash/%'")
    logo_svg_abs = os.path.join(BASE_DIR, "assets", "images", "logo.svg")
    if os.path.exists(logo_svg_abs):
        conn.execute(
            "INSERT OR IGNORE INTO media (filename, file_path, mime_type, file_size, alt_text, title_text, lazy_load, created_at, updated_at) "
            "VALUES ('logo.svg', 'assets/images/logo.svg', 'image/svg+xml', ?, 'Toolsera Logo', 'Toolsera SVG Wordmark', 0, ?, ?)",
            (os.path.getsize(logo_svg_abs), now, now),
        )

    # Prune old bloated audit history keeping only the 20 latest entries per page
    conn.execute(
        "DELETE FROM seo_audit_reports WHERE id NOT IN ("
        "  SELECT id FROM seo_audit_reports AS r1 WHERE ("
        "    SELECT COUNT(*) FROM seo_audit_reports AS r2 WHERE r2.page_id = r1.page_id AND r2.id >= r1.id"
        "  ) <= 20"
        ")"
    )


def _rebrand_text(val):
    if not val:
        return val
    s = str(val)
    s = s.replace("assets/images/toolsera-logo.jpg", "assets/images/instavista-og.png")
    s = re.sub(r"\bToolsera\b", "InstaVista", s)
    s = re.sub(r"\bTOOLSERA\b", "INSTAVISTA", s)
    s = re.sub(r"\btoolsera\b(?!\.(?:com|local|app|org|net)|_)", "instavista", s)
    return s


def _migration_7_instavista_rebrand(conn, now):
    """Unify public branding, menus, copy, SEO titles, FAQs & media metadata to InstaVista."""
    for row in conn.execute("SELECT key, value FROM global_settings").fetchall():
        new_val = _rebrand_text(row["value"])
        if row["key"] == "site_name":
            new_val = "InstaVista"
        elif row["key"] == "default_og_image" and "toolsera-logo.jpg" in (row["value"] or ""):
            new_val = row["value"].replace("toolsera-logo.jpg", "instavista-og.png")
        if new_val != row["value"]:
            conn.execute("UPDATE global_settings SET value = ?, updated_at = ? WHERE key = ?", (new_val, now, row["key"]))

    for row in conn.execute("SELECT id, label FROM navigation_items").fetchall():
        nv = _rebrand_text(row["label"])
        if nv != row["label"]:
            conn.execute("UPDATE navigation_items SET label = ? WHERE id = ?", (nv, row["id"]))

    for row in conn.execute("SELECT id, nav_label, h1, subtitle, hero_pill, content_json FROM pages").fetchall():
        conn.execute(
            "UPDATE pages SET nav_label = ?, h1 = ?, subtitle = ?, hero_pill = ?, content_json = ?, updated_at = ? WHERE id = ?",
            (
                _rebrand_text(row["nav_label"]),
                _rebrand_text(row["h1"]),
                _rebrand_text(row["subtitle"]),
                _rebrand_text(row["hero_pill"]),
                _rebrand_text(row["content_json"]),
                now,
                row["id"],
            ),
        )

    for row in conn.execute("SELECT id, heading, body_html, tag_pill FROM page_sections").fetchall():
        conn.execute(
            "UPDATE page_sections SET heading = ?, body_html = ?, tag_pill = ?, updated_at = ? WHERE id = ?",
            (_rebrand_text(row["heading"]), _rebrand_text(row["body_html"]), _rebrand_text(row["tag_pill"]), now, row["id"]),
        )

    for row in conn.execute("SELECT id, title, meta_description, focus_keyword, secondary_keywords, og_title, og_description, og_image, twitter_title, twitter_description, twitter_image, breadcrumb_label FROM page_seo").fetchall():
        conn.execute(
            "UPDATE page_seo SET title = ?, meta_description = ?, focus_keyword = ?, secondary_keywords = ?, og_title = ?, og_description = ?, og_image = ?, twitter_title = ?, twitter_description = ?, twitter_image = ?, breadcrumb_label = ?, updated_at = ? WHERE id = ?",
            (
                _rebrand_text(row["title"]),
                _rebrand_text(row["meta_description"]),
                _rebrand_text(row["focus_keyword"]),
                _rebrand_text(row["secondary_keywords"]),
                _rebrand_text(row["og_title"]),
                _rebrand_text(row["og_description"]),
                _rebrand_text(row["og_image"]),
                _rebrand_text(row["twitter_title"]),
                _rebrand_text(row["twitter_description"]),
                _rebrand_text(row["twitter_image"]),
                _rebrand_text(row["breadcrumb_label"]),
                now,
                row["id"],
            ),
        )

    for row in conn.execute("SELECT id, question, answer_html FROM faqs").fetchall():
        conn.execute(
            "UPDATE faqs SET question = ?, answer_html = ?, updated_at = ? WHERE id = ?",
            (_rebrand_text(row["question"]), _rebrand_text(row["answer_html"]), now, row["id"]),
        )

    for row in conn.execute("SELECT id, title, excerpt, content_html, seo_title, seo_description, featured_image_url, og_image FROM blog_posts").fetchall():
        conn.execute(
            "UPDATE blog_posts SET title = ?, excerpt = ?, content_html = ?, seo_title = ?, seo_description = ?, featured_image_url = ?, og_image = ?, updated_at = ? WHERE id = ?",
            (
                _rebrand_text(row["title"]),
                _rebrand_text(row["excerpt"]),
                _rebrand_text(row["content_html"]),
                _rebrand_text(row["seo_title"]),
                _rebrand_text(row["seo_description"]),
                _rebrand_text(row["featured_image_url"]),
                _rebrand_text(row["og_image"]),
                now,
                row["id"],
            ),
        )

    for row in conn.execute("SELECT id, keyword, notes FROM keywords").fetchall():
        conn.execute(
            "UPDATE keywords SET keyword = ?, notes = ?, updated_at = ? WHERE id = ?",
            (_rebrand_text(row["keyword"]), _rebrand_text(row["notes"]), now, row["id"]),
        )

    # Update logo SVG media metadata & register crisp InstaVista OG PNG
    conn.execute(
        "UPDATE media SET alt_text = 'InstaVista Logo', title_text = 'InstaVista SVG Wordmark', updated_at = ? WHERE file_path = 'assets/images/logo.svg'",
        (now,),
    )
    og_abs = os.path.join(BASE_DIR, "assets", "images", "instavista-og.png")
    if os.path.exists(og_abs):
        conn.execute(
            "INSERT OR IGNORE INTO media (filename, file_path, mime_type, file_size, width, height, alt_text, title_text, lazy_load, created_at, updated_at) "
            "VALUES ('instavista-og.png', 'assets/images/instavista-og.png', 'image/png', ?, 1200, 630, 'InstaVista Brand Banner', 'InstaVista Social Share Banner', 1, ?, ?)",
            (os.path.getsize(og_abs), now, now),
        )

