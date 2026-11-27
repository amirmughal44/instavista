"""
TOOLSERA - Blog Index & Article Static Compiler
Generates SEO-optimized /blog (blog.html) and /blog/<slug>.html pages
directly from SQLite blog_posts, categories, and tags with Article Schema,
BreadcrumbList, Reading Time, Auto-TOC, and Related Articles.
"""

import html as html_lib
import json
import os
import re

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def esc(v):
    return html_lib.escape(str(v or ""), quote=True)


def sanitize_article_html(raw):
    if not raw:
        return ""
    s = str(raw)
    s = re.sub(r"<\s*(script|iframe|object|embed|style|meta|link|base)[^>]*>.*?<\s*/\s*\1\s*>", "", s, flags=re.I | re.S)
    s = re.sub(r"<\s*/?\s*(script|iframe|object|embed|style|meta|link|base)[^>]*>", "", s, flags=re.I)
    s = re.sub(r"""\s+on[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", "", s, flags=re.I)
    return s.strip()


def inject_toc_anchors(content_html):
    """Add id anchors to h2/h3 headings inside article body and extract TOC entries."""
    toc = []
    seen = set()

    def repl(match):
        tag = match.group(1).lower()
        attrs = match.group(2)
        inner = match.group(3)
        text = re.sub(r"<[^>]+>", "", html_lib.unescape(inner)).strip()
        slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"
        cand = slug
        n = 2
        while cand in seen:
            cand = f"{slug}-{n}"
            n += 1
        seen.add(cand)
        toc.append({"level": tag, "id": cand, "text": text})
        if 'id=' in attrs.lower():
            return f"<{tag}{attrs}>{inner}</{tag}>"
        return f'<{tag}{attrs} id="{cand}">{inner}</{tag}>'

    out = re.sub(r"<(h[23])([^>]*)>(.*?)</\1>", repl, content_html or "", flags=re.I | re.S)
    return out, toc


def estimate_reading_time(content_html):
    words = len(re.sub(r"<[^>]+>", " ", content_html or "").split())
    return max(1, round(words / 200))


def build_blog_index_html(conn, build_header_fn, build_footer_fn, settings, extra_head="", extra_footer=""):
    base_url = settings.get("base_url", "https://toolsera.com").rstrip("/")
    site_name = settings.get("site_name", "InstaVista")
    og_img = settings.get("default_og_image", f"{base_url}/assets/images/instavista-og.png")
    header_html = build_header_fn(conn, "blog", prefix="")
    footer_html = build_footer_fn(conn, prefix="")

    posts = [
        dict(r)
        for r in conn.execute(
            "SELECT b.*, c.name AS category_name, c.slug AS category_slug FROM blog_posts b "
            "LEFT JOIN categories c ON c.id = b.category_id WHERE b.status = 'published' "
            "ORDER BY b.published_at DESC, b.id DESC"
        ).fetchall()
    ]
    cats = [dict(r) for r in conn.execute("SELECT * FROM categories ORDER BY name ASC").fetchall()]

    cat_pills = '<button type="button" class="niche-pill active" data-blog-cat="all">All Guides</button>' + "".join(
        f'<button type="button" class="niche-pill" data-blog-cat="{esc(c["slug"])}">{esc(c["name"])}</button>' for c in cats
    )

    cards_html = []
    for p in posts:
        img_src = p.get("featured_image_url") or "assets/images/toolsera-logo.jpg"
        cat_badge = f'<span class="section-tag-pill" style="margin-bottom:10px;">{esc(p.get("category_name") or "Guide")}</span>'
        cards_html.append(
            f'<article class="page-card blog-card-item" data-cat="{esc(p.get("category_slug") or "")}" data-reveal>'
            f'<a href="blog/{esc(p["slug"])}.html" class="blog-card-thumb">'
            f'<img src="{esc(img_src)}" alt="{esc(p["title"])}" width="230" height="155" loading="lazy"></a>'
            f'<div>{cat_badge}'
            f'<h2 style="margin:0 0 8px;font-size:20px;font-weight:600;letter-spacing:-0.02em;"><a href="blog/{esc(p["slug"])}.html" style="color:var(--ink-primary);">{esc(p["title"])}</a></h2>'
            f'<p style="margin:0 0 12px;">{esc(p.get("excerpt") or "")}</p>'
            f'<div class="blog-card-meta">'
            f'<span>By <strong>{esc(p.get("author_name") or "Adeel Ahmad")}</strong></span>'
            f'<span>· {p.get("reading_time_min") or 1} min read</span>'
            f'<span>· {esc((p.get("published_at") or "")[:10])}</span>'
            f'<a href="blog/{esc(p["slug"])}.html" style="margin-left:auto;color:var(--accent);font-weight:600;">Read Article →</a>'
            f'</div></div></article>'
        )

    if not cards_html:
        cards_html.append('<div class="page-card"><p>No published articles yet. Create and publish articles inside <code>/admin</code>.</p></div>')

    blog_schema = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Blog",
            "name": f"{site_name} Blog & SEO Guides",
            "url": f"{base_url}/blog",
            "publisher": {"@type": "Organization", "name": site_name},
        },
        indent=2,
    )

    return f"""<!DOCTYPE html>
<html lang="{esc(settings.get("language") or "en")}">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="referrer" content="no-referrer">
    <title>Blog &amp; Instagram Guides - {esc(site_name)}</title>
    <meta name="description" content="Tutorials, privacy guides, and tips for downloading Instagram Reels, Stories, Photos, and growing reach with {esc(site_name)}.">
    <meta name="robots" content="index, follow">
    <link rel="canonical" href="{esc(base_url)}/blog">
    <meta property="og:title" content="Blog &amp; Instagram Guides - {esc(site_name)}">
    <meta property="og:description" content="Tutorials, privacy guides, and creator tips from {esc(site_name)}.">
    <meta property="og:type" content="website">
    <meta property="og:image" content="{esc(og_img)}">
    <script type="application/ld+json">{blog_schema}</script>
    <link rel="icon" type="image/svg+xml" href="{esc(settings.get("favicon_url") or "assets/images/favicon.svg")}">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
    <link rel="preload" as="style" href="assets/css/style.css?v=20261128d">
    <link rel="stylesheet" href="assets/css/style.css?v=20261128d">
{extra_head}
</head>
<body>
    <header class="site-header"><!-- CMS:HEADER_START -->{header_html}<!-- CMS:HEADER_END --></header>
    <main class="page-container">
        <div class="page-header" data-reveal>
            <div class="section-tag-pill">Guides &amp; Tutorials</div>
            <h1 class="page-title">{esc(site_name)} <span class="brand-purple-text">Blog</span></h1>
            <p class="page-subtitle">Practical creator guides, privacy tutorials, and tips for getting 1080p Instagram content safely.</p>
            <div class="blog-cat-bar" id="blogCatBar">{cat_pills}</div>
        </div>
        <div id="blogListWrap">{"".join(cards_html)}</div>
    </main>
    <footer class="site-footer"><!-- CMS:FOOTER_START -->{footer_html}<!-- CMS:FOOTER_END --></footer>
    <div id="toastContainer" class="toast-container" aria-live="polite"></div>
    <script defer src="assets/js/app.js?v=20261128c"></script>
    <script>
        document.getElementById('blogCatBar')?.addEventListener('click', (e) => {{
            const b = e.target.closest('.niche-pill');
            if (!b) return;
            document.querySelectorAll('#blogCatBar .niche-pill').forEach(x => x.classList.remove('active'));
            b.classList.add('active');
            const c = b.dataset.blogCat;
            document.querySelectorAll('.blog-card-item').forEach(card => {{
                card.style.display = (c === 'all' || card.dataset.cat === c) ? '' : 'none';
            }});
        }});
    </script>
{extra_footer}
</body>
</html>"""


def build_blog_post_html(conn, post_row, build_header_fn, build_footer_fn, settings, extra_head="", extra_footer=""):
    p = dict(post_row)
    base_url = settings.get("base_url", "https://toolsera.com").rstrip("/")
    site_name = settings.get("site_name", "InstaVista")
    header_html = build_header_fn(conn, "blog", prefix="../")
    footer_html = build_footer_fn(conn, prefix="../")

    cat = conn.execute("SELECT * FROM categories WHERE id = ?", (p.get("category_id"),)).fetchone()
    tags = conn.execute(
        "SELECT t.name, t.slug FROM tags t JOIN blog_post_tags pt ON pt.tag_id = t.id WHERE pt.post_id = ?",
        (p["id"],),
    ).fetchall()

    body_clean = sanitize_article_html(p.get("content_html") or "")
    body_with_ids, toc = inject_toc_anchors(body_clean)
    # Fix relative internal asset/page links when sitting under /blog/<slug>.html
    body_rel = re.sub(
        r'((?:href|src)=["\'])(assets/|index\.html|story-viewer\.html|profile-viewer\.html|posts-viewer\.html|reels-downloader\.html|hashtag-generator\.html|pricing\.html|faq\.html)',
        r"\1../\2",
        body_with_ids,
    )

    toc_html = ""
    if p.get("show_toc", 1) and toc:
        toc_links = "".join(
            f'<li style="margin-left:{14 if t["level"] == "h3" else 0}px;margin-bottom:6px;">'
            f'<a href="#{esc(t["id"])}" style="color:var(--accent);font-weight:500;text-decoration:none;">{esc(t["text"])}</a></li>'
            for t in toc
        )
        toc_html = (
            '<div style="background:var(--bg-recessed);border:1px solid var(--border-hairline);border-radius:var(--radius-md);padding:16px 20px;margin-bottom:24px;">'
            '<div style="font-family:var(--font-mono);font-size:11px;font-weight:500;text-transform:uppercase;letter-spacing:0.06em;color:var(--ink-primary);margin-bottom:8px;">Table of Contents</div>'
            f'<ul style="list-style:none;padding:0;margin:0;font-size:14px;">{toc_links}</ul></div>'
        )

    related = conn.execute(
        "SELECT slug, title, excerpt FROM blog_posts WHERE status='published' AND id != ? ORDER BY (category_id = ?) DESC, id DESC LIMIT 3",
        (p["id"], p.get("category_id") or 0),
    ).fetchall()
    rel_html = ""
    if related:
        rcards = "".join(
            f'<div style="background:var(--bg-page);border:1px solid var(--border-hairline);border-radius:var(--radius-md);padding:14px;">'
            f'<h3 style="margin:0 0 6px;font-size:15px;font-weight:600;"><a href="{esc(r["slug"])}.html" style="color:var(--ink-primary);text-decoration:none;">{esc(r["title"])}</a></h3>'
            f'<p style="margin:0;font-size:13px;color:var(--ink-secondary);">{esc((r["excerpt"] or "")[:110])}...</p></div>'
            for r in related
        )
        rel_html = (
            '<section style="margin-top:32px;padding-top:24px;border-top:1px solid var(--border-hairline);"><h2 style="font-size:18px;font-weight:600;margin-bottom:14px;">Related Articles</h2>'
            f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;">{rcards}</div></section>'
        )

    seo_t = p.get("seo_title") or f"{p['title']} - {site_name}"
    seo_d = p.get("seo_description") or p.get("excerpt") or p["title"]
    kw_tag = f'\n    <meta name="keywords" content="{esc(p["focus_keyword"])}">' if (p.get("focus_keyword") or "").strip() else ""
    canon = (p.get("canonical_url") or "").strip() or f"{base_url}/blog/{p['slug']}"
    img_raw = p.get("featured_image_url") or "assets/images/toolsera-logo.jpg"
    img_rel = img_raw if img_raw.startswith(("http", "/")) else f"../{img_raw}"
    og_img = p.get("og_image") or (img_raw if img_raw.startswith("http") else f"{base_url}/{img_raw.lstrip('/')}")
    fav_raw = (settings.get("favicon_url") or "assets/images/favicon.svg").strip()
    fav_rel = fav_raw if fav_raw.startswith(("http://", "https://", "/")) else f"../{fav_raw.lstrip('/')}"

    schema_article = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "BlogPosting",
            "headline": p["title"],
            "description": seo_d,
            "image": og_img,
            "author": {"@type": "Person", "name": p.get("author_name") or "Adeel Ahmad"},
            "publisher": {"@type": "Organization", "name": site_name},
            "datePublished": p.get("published_at") or p.get("created_at"),
            "dateModified": p.get("updated_at") or p.get("published_at"),
            "mainEntityOfPage": canon,
        },
        indent=2,
    )
    schema_bc = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{base_url}/"},
                {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{base_url}/blog"},
                {"@type": "ListItem", "position": 3, "name": p["title"], "item": canon},
            ],
        },
        indent=2,
    )

    tag_pills = "".join(f'<span class="tag-pill" style="margin-right:6px;">#{esc(t["name"])}</span>' for t in tags)
    return f"""<!DOCTYPE html>
<html lang="{esc(settings.get("language") or "en")}">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="referrer" content="no-referrer">
    <title>{esc(seo_t)}</title>
    <meta name="description" content="{esc(seo_d)}">{kw_tag}
    <meta name="robots" content="{esc(p.get("robots_directive") or "index, follow")}">
    <link rel="canonical" href="{esc(canon)}">
    <meta property="og:title" content="{esc(seo_t)}">
    <meta property="og:description" content="{esc(seo_d)}">
    <meta property="og:type" content="article">
    <meta property="og:url" content="{esc(canon)}">
    <meta property="og:image" content="{esc(og_img)}">
    <meta name="twitter:card" content="summary_large_image">
    <script type="application/ld+json">{schema_article}</script>
    <script type="application/ld+json">{schema_bc}</script>
    <link rel="icon" type="image/svg+xml" href="{esc(fav_rel)}">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
    <link rel="preload" as="style" href="../assets/css/style.css?v=20261128d">
    <link rel="stylesheet" href="../assets/css/style.css?v=20261128d">
{extra_head}
</head>
<body>
    <header class="site-header"><!-- CMS:HEADER_START -->{header_html}<!-- CMS:HEADER_END --></header>
    <main class="page-container">
        <nav aria-label="Breadcrumb" style="font-family:var(--font-mono);font-size:12px;color:var(--ink-muted);margin-bottom:14px;">
            <a href="../index.html" style="color:var(--ink-primary);">Home</a> /
            <a href="../blog.html" style="color:var(--ink-primary);">Blog</a> /
            <span>{esc(p["title"])}</span>
        </nav>
        <div class="page-header" style="text-align:left;max-width:none;">
            <div class="section-tag-pill">{esc(cat["name"] if cat else "Guide")}</div>
            <h1 class="page-title" style="font-size:clamp(26px,3.8vw,38px);">{esc(p["title"])}</h1>
            <p class="page-subtitle" style="margin:10px 0 0;">By <strong>{esc(p.get("author_name") or "Adeel Ahmad")}</strong> · {p.get("reading_time_min") or 1} min read · Updated {esc((p.get("updated_at") or "")[:10])}</p>
        </div>
        <article class="page-card">
            <img src="{esc(img_rel)}" alt="{esc(p["title"])}" loading="lazy" style="width:100%;max-height:360px;object-fit:cover;border-radius:var(--radius-md);margin-bottom:22px;border:1px solid var(--border-hairline);">
            {toc_html}
            <div class="blog-article-body">{body_rel}</div>
            {f'<div style="margin-top:24px;padding-top:16px;border-top:1px solid var(--border-hairline);">{tag_pills}</div>' if tag_pills else ''}
            {rel_html}
        </article>
    </main>
    <footer class="site-footer"><!-- CMS:FOOTER_START -->{footer_html}<!-- CMS:FOOTER_END --></footer>
    <div id="toastContainer" class="toast-container" aria-live="polite"></div>
    <script defer src="../assets/js/app.js?v=20261128c"></script>
{extra_footer}
</body>
</html>"""
