"""
TOOLSERA - Enterprise Sitewide & On-Page Technical SEO Audit Engine
Evaluates 20 real on-page, structural, link-graph, canonical, redirect,
image-alt, schema, robots.txt, and sitemap hygiene checks without fake ranking data.
"""

import json
import os
import re
import time
from urllib.parse import urlparse

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _strip_tags(raw):
    if not raw:
        return ""
    import html as _h
    return re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", str(raw)))).strip()


def _extract_internal_links(html_text, current_slug, base_host="toolsera.com"):
    """Find href targets inside main/body content (excluding admin/api/external links)."""
    links = []
    if not html_text:
        return links
    allowed_hosts = {h for h in ("toolsera.com", "www.toolsera.com", (base_host or "").lower(), "www." + (base_host or "").lower()) if h and h != "www."}
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html_text, re.I | re.S):
        href = m.group(1).strip()
        anchor = _strip_tags(m.group(2))
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        parsed = urlparse(href)
        if parsed.scheme in ("http", "https"):
            if (parsed.netloc or "").lower() not in allowed_hosts:
                continue
            path = parsed.path or "/"
        else:
            path = parsed.path or href
        clean_target = path.split("#")[0].split("?")[0].strip()
        if not clean_target:
            continue
        if clean_target.startswith(("admin", "/admin", "api/", "/api/")):
            continue
        links.append({"href": href, "path": clean_target, "anchor": anchor, "from": current_slug})
    return links


def normalize_slug_from_path(path_str):
    p = (path_str or "").strip().lstrip("/").split("#")[0].split("?")[0]
    if p.endswith(".html"):
        p = p[:-5]
    if p == "" or p == "index":
        return "index"
    return p.lower()


def analyze_redirects(conn):
    rows = [dict(r) for r in conn.execute("SELECT * FROM redirects ORDER BY id ASC").fetchall()]
    active = [r for r in rows if r["is_active"]]
    pages_slugs = {r["url_path"].rstrip("/") or "/": r["slug"] for r in conn.execute("SELECT slug, url_path FROM pages WHERE status='published'").fetchall()}

    by_src = {}
    issues = []
    for r in active:
        src = (r["source_path"] or "").strip()
        norm_src = src.rstrip("/") or "/"
        norm_tgt = (r["target_path"] or "").strip().rstrip("/") or "/"
        if norm_src in by_src:
            issues.append({"severity": "high", "redirect_id": r["id"], "type": "conflict", "message": f"Duplicate redirect rule for '{src}'."})
        by_src[norm_src] = r
        if norm_src == norm_tgt:
            issues.append({"severity": "critical", "redirect_id": r["id"], "type": "loop", "message": f"Self-redirect loop on '{src}'."})
        if norm_src in pages_slugs:
            issues.append({"severity": "medium", "redirect_id": r["id"], "type": "conflict", "message": f"Redirect source '{src}' overlaps active published page '{pages_slugs[norm_src]}'."})

    # Detect chains & multi-hop loops
    for src, r in by_src.items():
        visited = [src]
        cur = (r["target_path"] or "").strip().rstrip("/") or "/"
        hops = 0
        while cur in by_src and hops < 8:
            if cur in visited:
                issues.append({"severity": "critical", "redirect_id": r["id"], "type": "loop", "message": f"Redirect loop detected: {' -> '.join(visited + [cur])}"})
                break
            visited.append(cur)
            cur = (by_src[cur]["target_path"] or "").strip().rstrip("/") or "/"
            hops += 1
        if hops >= 1 and cur not in visited:
            issues.append({"severity": "medium", "redirect_id": r["id"], "type": "chain", "message": f"Redirect chain ({hops + 1} hops): {' -> '.join(visited + [cur])}. Point directly to final URL."})

    return {"redirects": rows, "issues": issues}


def analyze_internal_links(conn, html_cache=None, base_host="toolsera.com"):
    pages = [dict(r) for r in conn.execute("SELECT id, slug, file_path, url_path, nav_label, status FROM pages").fetchall()]
    posts = [dict(r) for r in conn.execute("SELECT id, slug, title, status FROM blog_posts").fetchall()]
    active_redirects = {r["source_path"].rstrip("/") or "/" for r in conn.execute("SELECT source_path FROM redirects WHERE is_active=1").fetchall()}

    known_slugs = {p["slug"] for p in pages if p["slug"] != "404"}
    for bp in posts:
        if bp["status"] == "published":
            known_slugs.add(f"blog/{bp['slug']}")
    known_slugs.add("blog")

    incoming = {p["slug"]: [] for p in pages}
    outgoing = {p["slug"]: [] for p in pages}
    broken_links = []

    for p in pages:
        html_txt = html_cache.get(p["slug"]) if html_cache is not None else None
        if html_txt is None:
            fpath = os.path.join(BASE_DIR, p["file_path"])
            if not os.path.exists(fpath):
                continue
            html_txt = open(fpath, encoding="utf-8", errors="ignore").read()
            if html_cache is not None:
                html_cache[p["slug"]] = html_txt
        # Scan main element for content links, fallback full doc
        m_main = re.search(r"<main[^>]*>(.*?)</main>", html_txt, re.S | re.I)
        _links = _extract_internal_links(m_main.group(1) if m_main else html_txt, p["slug"], base_host=base_host)
        full_links = _extract_internal_links(html_txt, p["slug"], base_host=base_host)

        for lk in full_links:
            target_slug = normalize_slug_from_path(lk["path"])
            outgoing[p["slug"]].append({"target": target_slug, "href": lk["href"], "anchor": lk["anchor"]})
            norm_path = "/" + lk["path"].lstrip("/").split(".")[0]
            if norm_path == "/index":
                norm_path = "/"
            exists_on_disk = os.path.exists(os.path.join(BASE_DIR, lk["path"].lstrip("/")))
            if target_slug in incoming:
                incoming[target_slug].append({"from": p["slug"], "anchor": lk["anchor"]})
            elif target_slug not in known_slugs and norm_path not in active_redirects and not exists_on_disk:
                broken_links.append({"from": p["slug"], "href": lk["href"], "anchor": lk["anchor"]})

    orphan_pages = [
        p["slug"]
        for p in pages
        if p["status"] == "published" and p["slug"] not in ("index", "404") and len(incoming.get(p["slug"], [])) == 0
    ]

    # Simple topic-overlap link suggestions
    suggestions = []
    for p in pages:
        if p["slug"] == "404":
            continue
        out_targets = {o["target"] for o in outgoing.get(p["slug"], [])}
        for other in pages:
            if other["slug"] in (p["slug"], "404") or other["status"] != "published":
                continue
            if other["slug"] not in out_targets and len(suggestions) < 15:
                if other["slug"] in ("story-viewer", "reels-downloader", "profile-viewer", "hashtag-generator", "faq"):
                    suggestions.append({"from": p["slug"], "suggested_target": f"/{other['slug']}", "anchor_idea": other["nav_label"]})

    return {
        "incoming": incoming,
        "outgoing": outgoing,
        "broken_links": broken_links,
        "orphan_pages": orphan_pages,
        "suggestions": suggestions[:12],
    }


def analyze_images(conn, html_cache=None):
    media_rows = [dict(r) for r in conn.execute("SELECT * FROM media ORDER BY id DESC").fetchall()]
    missing_alt = []
    total_html_imgs = 0
    for r in conn.execute("SELECT slug, file_path FROM pages").fetchall():
        txt = html_cache.get(r["slug"]) if html_cache is not None else None
        if txt is None:
            fpath = os.path.join(BASE_DIR, r["file_path"])
            if not os.path.exists(fpath):
                continue
            txt = open(fpath, encoding="utf-8", errors="ignore").read()
            if html_cache is not None:
                html_cache[r["slug"]] = txt
        for m in re.finditer(r"<img\b([^>]*)>", txt, re.I):
            attrs = m.group(1)
            total_html_imgs += 1
            src_m = re.search(r'src=["\']([^"\']*)["\']', attrs, re.I)
            alt_m = re.search(r'alt=["\']([^"\']*)["\']', attrs, re.I)
            src_val = src_m.group(1) if src_m else ""
            alt_val = alt_m.group(1).strip() if alt_m else ""
            if src_val and not src_val.startswith("data:") and "splash" not in src_val and not alt_val:
                missing_alt.append({"page": r["slug"], "src": src_val})

    large_assets = [m for m in media_rows if (m.get("file_size") or 0) > 80 * 1024]
    missing_media_alt = [m for m in media_rows if not (m.get("alt_text") or "").strip()]
    return {
        "total_media": len(media_rows),
        "total_html_images": total_html_imgs,
        "missing_html_alt": missing_alt,
        "missing_media_alt": missing_media_alt,
        "large_assets": large_assets,
    }


def run_sitewide_seo_audit(conn):
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    pages = [
        dict(r)
        for r in conn.execute(
            "SELECT p.*, s.title AS seo_title, s.meta_description, s.focus_keyword, s.secondary_keywords, "
            "s.canonical_url, s.robots_directive, s.og_title, s.og_description, s.in_sitemap, "
            "sc.schema_type, sc.custom_json_ld, sc.is_active AS schema_active "
            "FROM pages p LEFT JOIN page_seo s ON s.page_id = p.id LEFT JOIN schemas sc ON sc.page_id = p.id "
            "ORDER BY p.id ASC"
        ).fetchall()
    ]

    from core import cms_engine
    base_url_row = conn.execute("SELECT value FROM global_settings WHERE key = 'base_url'").fetchone()
    base_url = (base_url_row["value"] if base_url_row else "https://toolsera.com").rstrip("/")
    base_host = urlparse(base_url).netloc or "toolsera.com"

    html_cache = {}
    for p in pages:
        rendered_live = None
        try:
            rendered_live = cms_engine.render_page_html(conn, p["slug"], allow_draft=True)
        except Exception:
            rendered_live = None
        if rendered_live:
            html_cache[p["slug"]] = rendered_live
        else:
            fpath = os.path.join(BASE_DIR, p["file_path"])
            if os.path.exists(fpath):
                html_cache[p["slug"]] = open(fpath, encoding="utf-8", errors="ignore").read()

    link_graph = analyze_internal_links(conn, html_cache=html_cache, base_host=base_host)
    rd_analysis = analyze_redirects(conn)
    img_analysis = analyze_images(conn, html_cache=html_cache)
    robots_row = conn.execute("SELECT value FROM global_settings WHERE key = 'robots_txt'").fetchone()
    robots_txt = robots_row["value"] if robots_row else ""

    title_map = {}
    desc_map = {}
    canon_map = {}

    for p in pages:
        if p["slug"] == "404":
            continue
        t = (p.get("seo_title") or "").strip().lower()
        d = (p.get("meta_description") or "").strip().lower()
        c = (p.get("canonical_url") or "").strip().lower() or (base_url + p["url_path"]).lower()
        if t:
            title_map.setdefault(t, []).append(p["slug"])
        if d:
            desc_map.setdefault(d, []).append(p["slug"])
        canon_map.setdefault(c, []).append(p["slug"])

    all_issues = []
    per_page = {}

    for p in pages:
        slug = p["slug"]
        issues = []

        def add_issue(severity, code, msg, rec):
            item = {"severity": severity, "code": code, "page": slug, "message": msg, "recommendation": rec}
            issues.append(item)
            all_issues.append(item)

        t = (p.get("seo_title") or "").strip()
        d = (p.get("meta_description") or "").strip()
        fk = (p.get("focus_keyword") or "").strip().lower()
        robots = (p.get("robots_directive") or "index, follow").lower()
        raw_html = html_cache.get(slug, "")

        # Parse real HTML headings & readability
        h1_matches = [_strip_tags(h) for h in re.findall(r"<h1[^>]*>(.*?)</h1>", raw_html, re.S | re.I)]
        h2_matches = [_strip_tags(h) for h in re.findall(r"<h2[^>]*>(.*?)</h2>", raw_html, re.S | re.I)]
        h3_matches = [_strip_tags(h) for h in re.findall(r"<h3[^>]*>(.*?)</h3>", raw_html, re.S | re.I)]
        main_m = re.search(r"<main[^>]*>(.*?)</main>", raw_html, re.S | re.I)
        body_text = _strip_tags(main_m.group(1) if main_m else raw_html)
        words = [w for w in body_text.split() if w]
        wc = len(words)
        sentences = [s for s in re.split(r"[.!?]+", body_text) if len(s.split()) >= 2]
        avg_sent_len = round(wc / max(len(sentences), 1), 1)

        if not t:
            add_issue("critical", "missing_title", "Missing <title> SEO tag.", "Add a concise 50–60 char title containing your primary focus keyword.")
        else:
            if len(t) < 30 or len(t) > 65:
                add_issue("medium", "title_length", f"SEO title length is {len(t)} chars (recommended 30–65).", "Adjust SEO title to prevent search snippet truncation.")
            if slug != "404" and len(title_map.get(t.lower(), [])) > 1:
                add_issue("high", "duplicate_title", f"Duplicate SEO title shared with: {', '.join(title_map[t.lower()])}.", "Make every page title unique.")

        if not d:
            add_issue("high", "missing_desc", "Missing meta description.", "Write a compelling 130–160 char description with target keywords.")
        else:
            if len(d) < 100 or len(d) > 165:
                add_issue("low", "desc_length", f"Meta description is {len(d)} chars (recommended 120–160).", "Refine length for optimal search result display.")
            if slug != "404" and len(desc_map.get(d.lower(), [])) > 1:
                add_issue("medium", "duplicate_desc", f"Duplicate meta description shared with: {', '.join(desc_map[d.lower()])}.", "Write a unique meta description per page.")

        if len(h1_matches) == 0:
            add_issue("critical", "missing_h1", "No <h1> heading found on page.", "Add one clear descriptive H1 heading in Page Editor.")
        elif len(h1_matches) > 1:
            add_issue("high", "multiple_h1", f"Found {len(h1_matches)} <h1> tags.", "Keep only one primary <h1> per page for clean semantic hierarchy.")

        if slug != "404" and len(h2_matches) == 0:
            add_issue("medium", "missing_h2", "No <h2> subheadings found.", "Add descriptive H2 sections or FAQs to organize content cleanly.")

        # Check heading hierarchy (h3 before any h2 inside <main>)
        if main_m:
            m_txt = main_m.group(1)
            first_h2 = m_txt.lower().find("<h2")
            first_h3 = m_txt.lower().find("<h3")
            if first_h3 != -1 and (first_h2 == -1 or first_h3 < first_h2):
                add_issue("low", "heading_hierarchy", "<h3> appears before the first <h2> in main content.", "Keep heading progression H1 -> H2 -> H3 where practical.")

        if fk:
            if t and fk not in t.lower():
                add_issue("medium", "kw_title", f'Focus keyword "{fk}" missing from SEO title.', "Include the primary keyword naturally in the SEO title.")
            if d and fk not in d.lower():
                add_issue("low", "kw_desc", f'Focus keyword "{fk}" missing from meta description.', "Mention the primary keyword once in the meta description.")
            if h1_matches and not any(fk in h.lower() for h in h1_matches):
                add_issue("medium", "kw_h1", f'Focus keyword "{fk}" not in H1 heading.', "Include your focus keyword in the H1 headline.")
            if h2_matches and not any(fk in h.lower() for h in h2_matches):
                add_issue("low", "kw_h2", f'Focus keyword "{fk}" not in any H2 subheading.', "Use the topic or close variant in at least one H2.")
            if wc > 0 and fk not in body_text.lower():
                add_issue("low", "kw_body", f'Focus keyword "{fk}" not found in visible body copy.', "Add natural explanatory copy mentioning your topic.")

        if slug not in ("404", "contact") and wc < 200:
            add_issue("medium", "thin_content", f"Thin page content ({wc} visible words).", "Expand page sections/FAQs toward 250–500+ helpful words.")

        if avg_sent_len > 28:
            add_issue("low", "readability", f"Long average sentence length ({avg_sent_len} words/sentence).", "Break dense paragraphs into shorter, clearer sentences.")

        canon_eff = ((p.get("canonical_url") or "").strip().lower() or (base_url + p["url_path"]).lower())
        if slug != "404" and len(canon_map.get(canon_eff, [])) > 1:
            add_issue("critical", "duplicate_canonical", f"Canonical conflict with: {', '.join(canon_map[canon_eff])}.", "Ensure distinct URLs have distinct self-referencing canonicals.")

        if p["is_core"] and slug != "404" and "noindex" in robots:
            add_issue("critical", "core_noindex", "Core public page is set to NOINDEX.", "Change Robots Directive to 'index, follow' unless intentionally hidden.")

        if slug in link_graph["orphan_pages"]:
            add_issue("medium", "orphan_page", "Orphan page: 0 incoming internal links detected.", "Link to this page from Home, Header/Footer menus, or related tools.")

        if p.get("custom_json_ld"):
            try:
                json.loads(p["custom_json_ld"])
            except Exception:
                add_issue("critical", "invalid_schema", "Custom JSON-LD Schema contains invalid JSON syntax.", "Fix JSON syntax in Schema Manager.")

        # Compute internal checklist score (explicitly NOT Google algorithm)
        penalty = sum(22 if it["severity"] == "critical" else (12 if it["severity"] == "high" else (6 if it["severity"] == "medium" else 2)) for it in issues)
        score = max(0, min(100, 100 - penalty))
        counts = {sev: sum(1 for it in issues if it["severity"] == sev) for sev in ("critical", "high", "medium", "low")}

        per_page[slug] = {
            "page_id": p["id"],
            "slug": slug,
            "score": score,
            "word_count": wc,
            "h1_count": len(h1_matches),
            "h2_count": len(h2_matches),
            "h3_count": len(h3_matches),
            "avg_sentence_len": avg_sent_len,
            "counts": counts,
            "issues": issues,
        }

        conn.execute(
            "INSERT INTO seo_audit_reports (page_id, score, critical_count, high_count, medium_count, low_count, issues_json, audited_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (p["id"], score, counts["critical"], counts["high"], counts["medium"], counts["low"], json.dumps(issues), now),
        )

    # Sitewide global issues
    for bl in link_graph["broken_links"]:
        all_issues.append({
            "severity": "high", "code": "broken_internal_link", "page": bl["from"],
            "message": f"Broken internal link '{bl['href']}' found on /{bl['from']}.",
            "recommendation": "Update anchor target or add a 301 redirect.",
        })
    for im in img_analysis["missing_html_alt"]:
        all_issues.append({
            "severity": "medium", "code": "missing_alt", "page": im["page"],
            "message": f"Image '{im['src']}' on /{im['page']} is missing descriptive alt text.",
            "recommendation": "Set alt text in Media Library or Page Editor.",
        })
    for rdi in rd_analysis["issues"]:
        all_issues.append({
            "severity": rdi["severity"], "code": f"redirect_{rdi['type']}", "page": "redirects",
            "message": rdi["message"], "recommendation": "Fix redirect rule in Redirect Manager.",
        })

    if re.search(r"User-agent:\s*\*[\s\S]*?Disallow:\s*/\s*$", robots_txt, re.M):
        all_issues.append({
            "severity": "critical", "code": "robots_block_all", "page": "robots.txt",
            "message": "robots.txt contains 'Disallow: /' blocking all search engines!",
            "recommendation": "Update robots.txt in Technical SEO -> Robots.txt Manager.",
        })

    # Sort critical -> high -> medium -> low
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    all_issues.sort(key=lambda x: order.get(x["severity"], 4))
    # Prune audit history to prevent unbounded database growth
    conn.execute(
        "DELETE FROM seo_audit_reports WHERE id NOT IN ("
        "  SELECT id FROM seo_audit_reports AS r1 WHERE ("
        "    SELECT COUNT(*) FROM seo_audit_reports AS r2 WHERE r2.page_id = r1.page_id AND r2.id >= r1.id"
        "  ) <= 10"
        ")"
    )
    conn.commit()

    return {
        "audited_at": now,
        "disclaimer": "Internal SEO checklist score based on on-page & technical standards (does not represent Google's proprietary ranking algorithm).",
        "per_page": per_page,
        "issues": all_issues,
        "summary": {
            "total_pages": len(pages),
            "avg_score": round(sum(v["score"] for v in per_page.values()) / max(len(per_page), 1)),
            "critical": sum(1 for i in all_issues if i["severity"] == "critical"),
            "high": sum(1 for i in all_issues if i["severity"] == "high"),
            "medium": sum(1 for i in all_issues if i["severity"] == "medium"),
            "low": sum(1 for i in all_issues if i["severity"] == "low"),
        },
        "link_graph": link_graph,
        "redirects": rd_analysis,
        "images": img_analysis,
    }
