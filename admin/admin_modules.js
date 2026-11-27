/* TOOLSERA - Enterprise SEO, Keywords, Blog, Media, Integrations, RBAC & Audit Modules */
(function () {
    const M = {};

    function getBaseUrl() {
        return (ADM.STATE.settings?.base_url || 'https://toolsera.com').replace(/\/$/, '');
    }

    function dispatchRoute(route, root) {
        const map = {
            'seo-overview': renderSeoOverview,
            'page-seo': renderPageSeoEditor,
            'keywords': renderKeywordsManager,
            'schemas': renderSchemaManager,
            'sitemaps': renderSitemapsManager,
            'robots': renderRobotsManager,
            'redirects': renderRedirectsManager,
            'internal-links': renderInternalLinksManager,
            'image-seo': renderImageSeo,
            'seo-audit': renderSeoAudit,
            'blog-posts': renderBlogManager,
            'categories': renderCategoriesTags.bind(null, 'categories'),
            'tags': renderCategoriesTags.bind(null, 'tags'),
            'faqs': renderFaqsManager,
            'media': renderMediaLibrary,
            'analytics': renderAnalyticsAnd404,
            'settings-general': renderSettingsGroup.bind(null, 'general'),
            'settings-identity': renderSettingsGroup.bind(null, 'identity'),
            'settings-social': renderSettingsGroup.bind(null, 'social'),
            'settings-contact': renderSettingsGroup.bind(null, 'contact'),
            'settings-scripts': renderSettingsGroup.bind(null, 'scripts'),
            'integ-gsc': renderIntegrationView.bind(null, 'gsc'),
            'integ-ga4': renderIntegrationView.bind(null, 'ga4'),
            'integ-gtm': renderIntegrationView.bind(null, 'gtm'),
            'integ-bing': renderIntegrationView.bind(null, 'bing'),
            'users': renderUsersManager,
            'roles': renderRolesMatrix,
            'activity-logs': renderActivityLogs,
            'revisions': renderGlobalRevisions,
        };
        if (map[route]) { map[route](root); return true; }
        return false;
    }

    // HEADER / FOOTER / FEEDBACK GLOBAL VIEWS
    M.renderHeaderFooterSettings = function (root, mode) {
        const s = ADM.STATE.settings;
        const esc = ADM.esc;
        if (mode === 'header') {
            root.innerHTML = `
                <div class="adm-card" style="max-width:760px;">
                    <div class="adm-card-hdr"><span class="adm-card-title">Header &amp; Brand Bar Configuration</span>
                        <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('menus')">Edit Menu Links →</button></div>
                    <div class="adm-field"><label>Site Name (Alt Text &amp; Logo Label)</label><input type="text" id="hsName" class="adm-input" value="${esc(s.site_name || 'Toolsera')}"></div>
                    <div class="adm-field"><label><span>Header Logo Image URL</span><button type="button" class="adm-btn adm-btn-sm" id="hsPickLogo">Pick from Media Library</button></label>
                        <input type="text" id="hsLogo" class="adm-input" value="${esc(s.logo_url || 'assets/images/logo.svg')}"></div>
                    <div class="adm-field"><label>Favicon URL</label><input type="text" id="hsFav" class="adm-input" value="${esc(s.favicon_url || 'assets/images/favicon.svg')}"></div>
                    <button type="button" class="adm-btn adm-btn-primary" id="hsSaveBtn" ${!ADM.can('settings.manage') ? 'disabled' : ''}>Save Header Across All Pages</button>
                </div>`;
            root.querySelector('#hsPickLogo').onclick = () => ADM.openMediaPicker(p => { root.querySelector('#hsLogo').value = p; });
            root.querySelector('#hsSaveBtn').onclick = async () => {
                const res = await ADM.api('/api/admin/settings', 'POST', { action: 'save_settings', settings: {
                    site_name: root.querySelector('#hsName').value.trim(),
                    logo_url: root.querySelector('#hsLogo').value.trim(),
                    favicon_url: root.querySelector('#hsFav').value.trim(),
                }});
                if (res.success) { ADM.toast(res.message); await ADM.reloadBootstrap(); } else ADM.toast(res.message || 'Error', 'error');
            };
        } else {
            root.innerHTML = `
                <div class="adm-card" style="max-width:820px;">
                    <div class="adm-card-hdr"><span class="adm-card-title">Footer Content, Disclaimer &amp; Copyright</span>
                        <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('menus')">Edit Footer Links →</button></div>
                    <div class="adm-field"><label>Brand Summary Text</label><textarea id="fsBrand" class="adm-textarea" rows="2">${esc(s.footer_brand_text || '')}</textarea></div>
                    <div class="adm-field"><label>Footer Legal Disclaimer</label><textarea id="fsDisc" class="adm-textarea" rows="2">${esc(s.footer_disclaimer_text || '')}</textarea></div>
                    <div class="adm-grid-2">
                        <div class="adm-field"><label>Copyright Line</label><input type="text" id="fsCopy" class="adm-input" value="${esc(s.copyright_text || '')}"></div>
                        <div class="adm-field"><label>Developer Credit Line</label><input type="text" id="fsDev" class="adm-input" value="${esc(s.developer_credit_text || '')}"></div>
                    </div>
                    <button type="button" class="adm-btn adm-btn-primary" id="fsSaveBtn" ${!ADM.can('settings.manage') ? 'disabled' : ''}>Save Footer Across All Pages</button>
                </div>`;
            root.querySelector('#fsSaveBtn').onclick = async () => {
                const res = await ADM.api('/api/admin/settings', 'POST', { action: 'save_settings', settings: {
                    footer_brand_text: root.querySelector('#fsBrand').value,
                    footer_disclaimer_text: root.querySelector('#fsDisc').value,
                    copyright_text: root.querySelector('#fsCopy').value,
                    developer_credit_text: root.querySelector('#fsDev').value,
                }});
                if (res.success) { ADM.toast(res.message); await ADM.reloadBootstrap(); } else ADM.toast(res.message || 'Error', 'error');
            };
        }
    };

    M.renderGlobalFeedbackView = function (root) {
        const fbs = ADM.STATE.feedbacks || [];
        const esc = ADM.esc;
        root.innerHTML = `
            <div class="adm-card">
                <div class="adm-card-hdr">
                    <div><span class="adm-card-title">Global Sections &amp; Visitor Feedback Inbox (${fbs.length})</span><p style="font-size:12.5px;color:var(--adm-muted);">Manage global header/footer blocks or review visitor feedback submissions.</p></div>
                    <div style="display:flex;gap:8px;">
                        <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('header-settings')">Header</button>
                        <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('footer-settings')">Footer</button>
                        <a href="/admin/feedback" class="adm-btn adm-btn-primary adm-btn-sm">Full Feedback Portal ↗</a>
                    </div>
                </div>
                ${fbs.length ? `<div class="adm-table-wrap"><table class="adm-table">
                    <thead><tr><th>Date</th><th>Visitor</th><th>Category</th><th>Subject &amp; Message</th><th>Status</th></tr></thead>
                    <tbody>${fbs.slice(0, 20).map(f => `<tr>
                        <td style="font-size:12px;">${esc(f.date || '')}</td>
                        <td><strong>${esc(f.name || 'Visitor')}</strong><div style="font-size:11.5px;color:var(--adm-muted);">${esc(f.email || '')}</div></td>
                        <td><span class="pill pill-slate">${esc(f.category || 'general')}</span></td>
                        <td><strong>${esc(f.subject || '')}</strong><div style="font-size:12.5px;color:#475569;">${esc((f.message || '').slice(0, 140))}</div></td>
                        <td><span class="pill ${f.status === 'Resolved' ? 'pill-green' : 'pill-indigo'}">${esc(f.status || 'New')}</span></td>
                    </tr>`).join('')}</tbody>
                </table></div>` : '<div class="empty-box">No visitor feedbacks recorded yet.</div>'}
            </div>
        `;
    };

    // SEO OVERVIEW
    function renderSeoOverview(root) {
        const esc = ADM.esc;
        const s = ADM.STATE.audit?.summary || {};
        root.innerHTML = `
            <div class="adm-alert adm-alert-info">${esc(ADM.STATE.audit?.disclaimer || 'Internal optimization checklist scores help spot technical & on-page issues.')}</div>
            <div class="adm-kpi-grid">
                <div class="adm-kpi"><div class="adm-kpi-lbl">Average Checklist Score</div><div class="adm-kpi-val">${s.avg_score || 0}%</div></div>
                <div class="adm-kpi"><div class="adm-kpi-lbl">Critical Issues</div><div class="adm-kpi-val" style="color:var(--adm-red);">${s.critical || 0}</div></div>
                <div class="adm-kpi"><div class="adm-kpi-lbl">High Issues</div><div class="adm-kpi-val" style="color:var(--adm-red);">${s.high || 0}</div></div>
                <div class="adm-kpi"><div class="adm-kpi-lbl">Orphan Pages</div><div class="adm-kpi-val">${(ADM.STATE.audit?.link_graph?.orphan_pages || []).length}</div></div>
                <div class="adm-kpi"><div class="adm-kpi-lbl">Broken Internal Links</div><div class="adm-kpi-val">${(ADM.STATE.audit?.link_graph?.broken_links || []).length}</div></div>
            </div>
            <div class="adm-table-wrap"><table class="adm-table">
                <thead><tr><th>Page</th><th>Focus Keyword</th><th>SEO Title</th><th>Index</th><th>Checklist</th><th>Issues</th><th style="text-align:right;">Edit</th></tr></thead>
                <tbody>
                    ${ADM.STATE.pages.map(p => {
                        const se = p.seo || {}; const au = p.audit || {};
                        const idx = (se.robots_directive || 'index, follow').includes('noindex') ? '<span class="pill pill-red">noindex</span>' : '<span class="pill pill-green">index</span>';
                        return `<tr>
                            <td><strong>${esc(p.nav_label)}</strong><div style="font-size:11.5px;color:var(--adm-muted);"><code>${esc(p.url_path)}</code></div></td>
                            <td>${esc(se.focus_keyword || '—')}</td>
                            <td style="max-width:260px;">${esc((se.title || '').slice(0, 62))}</td>
                            <td>${idx}</td>
                            <td>${ADM.scorePill(au.score ?? 0)}</td>
                            <td>${(au.issues || []).length} issues</td>
                            <td style="text-align:right;"><button type="button" class="adm-btn adm-btn-sm adm-btn-primary" onclick="ADM.navigate('page-seo',{slug:'${esc(p.slug)}'})">Edit SEO</button></td>
                        </tr>`;
                    }).join('')}
                </tbody>
            </table></div>
        `;
    }

    // 18-FIELD DEDICATED PAGE SEO EDITOR + LIVE SERP + CHECKLIST
    function renderPageSeoEditor(root) {
        const page = ADM.STATE.pages.find(p => p.slug === ADM.STATE.selectedSlug) || ADM.STATE.pages[0];
        if (!page) { root.innerHTML = '<div class="empty-box">No pages available.</div>'; return; }
        ADM.STATE.selectedSlug = page.slug;
        const seo = JSON.parse(JSON.stringify(page.seo || {}));
        const sc = JSON.parse(JSON.stringify(page.schema || {}));
        const esc = ADM.esc;
        const base = getBaseUrl();

        root.innerHTML = `
            <div class="adm-card">
                <div class="adm-toolbar" style="margin-bottom:0;">
                    <div style="display:flex;gap:10px;align-items:center;">
                        <select id="psPageSel" class="adm-select" style="width:260px;font-weight:700;">
                            ${ADM.STATE.pages.map(p => `<option value="${esc(p.slug)}" ${p.slug === page.slug ? 'selected' : ''}>${esc(p.nav_label)} (${esc(p.url_path)})</option>`).join('')}
                        </select>
                        ${ADM.scorePill(page.audit?.score ?? 0)}
                    </div>
                    <div style="display:flex;gap:8px;">
                        <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('page-editor',{slug:'${esc(page.slug)}'})">Content Editor</button>
                        <button type="button" class="adm-btn adm-btn-primary adm-btn-sm" id="psSaveBtn" ${!ADM.can('seo.edit') ? 'disabled' : ''}>Save Page SEO</button>
                    </div>
                </div>
            </div>

            <div class="serp-box">
                <div style="font-size:11px;font-weight:800;color:var(--adm-muted);text-transform:uppercase;margin-bottom:6px;">Google Search Snippet Preview</div>
                <div class="serp-url" id="serpUrlPrev">${esc((seo.canonical_url || '').trim() || (base + page.url_path))}</div>
                <div class="serp-title" id="serpTitlePrev">${esc(seo.title || '')}</div>
                <div class="serp-desc" id="serpDescPrev">${esc(seo.meta_description || '')}</div>
            </div>

            <div id="noindexWarn" class="adm-alert adm-alert-danger" style="${page.is_core && page.slug !== '404' && (seo.robots_directive || '').includes('noindex') ? '' : 'display:none;'}">
                Warning: Setting a core public page to <strong>noindex</strong> removes it from Google Search and sitemaps!
            </div>

            <div class="adm-grid-2">
                <div class="adm-card">
                    <div class="adm-card-hdr"><span class="adm-card-title">Core Meta Tags &amp; Keywords</span></div>
                    <div class="adm-field"><label><span>SEO Title</span><span id="psTitleCnt" class="pill pill-slate"></span></label><input type="text" id="psTitle" class="adm-input" value="${esc(seo.title || '')}"></div>
                    <div class="adm-field"><label><span>Meta Description</span><span id="psDescCnt" class="pill pill-slate"></span></label><textarea id="psDesc" class="adm-textarea" rows="3">${esc(seo.meta_description || '')}</textarea></div>
                    <div class="adm-grid-2">
                        <div class="adm-field"><label>Focus Keyword</label><input type="text" id="psFk" class="adm-input" value="${esc(seo.focus_keyword || '')}"></div>
                        <div class="adm-field"><label>Search Intent</label><select id="psIntent" class="adm-select">
                            ${['transactional', 'commercial', 'informational', 'navigational'].map(i => `<option value="${i}" ${seo.search_intent === i ? 'selected' : ''}>${i}</option>`).join('')}
                        </select></div>
                    </div>
                    <div class="adm-field"><label>Secondary Keywords (comma-separated)</label><textarea id="psKw2" class="adm-textarea" rows="2">${esc(seo.secondary_keywords || '')}</textarea></div>
                    <div class="adm-field"><label>Canonical URL (blank = ${esc(base + page.url_path)})</label><input type="text" id="psCanon" class="adm-input" value="${esc(seo.canonical_url || '')}"></div>
                    <div class="adm-grid-2">
                        <div class="adm-field"><label>Robots Index &amp; Follow</label><select id="psRobots" class="adm-select">
                            ${['index, follow', 'noindex, follow', 'index, nofollow', 'noindex, nofollow'].map(r => `<option value="${r}" ${seo.robots_directive === r ? 'selected' : ''}>${r}</option>`).join('')}
                        </select></div>
                        <div class="adm-field"><label>Breadcrumb Label</label><input type="text" id="psBc" class="adm-input" value="${esc(seo.breadcrumb_label || page.nav_label)}"></div>
                    </div>
                    <div style="display:flex;gap:16px;margin-bottom:14px;">
                        <label><input type="checkbox" id="psNoArch" ${seo.robots_noarchive ? 'checked' : ''}> <code>noarchive</code></label>
                        <label><input type="checkbox" id="psNoSnip" ${seo.robots_nosnippet ? 'checked' : ''}> <code>nosnippet</code></label>
                        <label><input type="checkbox" id="psInSm" ${seo.in_sitemap ? 'checked' : ''}> Include in Sitemap</label>
                    </div>
                    <div class="adm-grid-2">
                        <div class="adm-field" style="margin-bottom:0;"><label>Sitemap Priority</label><select id="psPrio" class="adm-select">
                            ${['1.0', '0.9', '0.8', '0.7', '0.6', '0.5', '0.4', '0.3'].map(v => `<option value="${v}" ${seo.sitemap_priority === v ? 'selected' : ''}>${v}</option>`).join('')}
                        </select></div>
                        <div class="adm-field" style="margin-bottom:0;"><label>Change Frequency</label><select id="psFreq" class="adm-select">
                            ${['daily', 'weekly', 'monthly', 'yearly'].map(v => `<option value="${v}" ${seo.sitemap_changefreq === v ? 'selected' : ''}>${v}</option>`).join('')}
                        </select></div>
                    </div>
                </div>

                <div>
                    <div class="adm-card">
                        <div class="adm-card-hdr"><span class="adm-card-title">Open Graph, Twitter Cards &amp; Hreflang</span></div>
                        <div class="adm-field"><label>Open Graph Title</label><input type="text" id="psOgT" class="adm-input" value="${esc(seo.og_title || '')}"></div>
                        <div class="adm-field"><label>Open Graph Description</label><textarea id="psOgD" class="adm-textarea" rows="2">${esc(seo.og_description || '')}</textarea></div>
                        <div class="adm-field"><label><span>Open Graph Image URL</span><button type="button" class="adm-btn adm-btn-sm" id="psPickOg">Media Picker</button></label><input type="text" id="psOgI" class="adm-input" value="${esc(seo.og_image || '')}"></div>
                        <div class="adm-grid-2">
                            <div class="adm-field"><label>Twitter Card Type</label><select id="psTwC" class="adm-select">${['summary_large_image', 'summary'].map(v => `<option value="${v}" ${seo.twitter_card === v ? 'selected' : ''}>${v}</option>`).join('')}</select></div>
                            <div class="adm-field"><label>Twitter Title</label><input type="text" id="psTwT" class="adm-input" value="${esc(seo.twitter_title || '')}"></div>
                        </div>
                        <div class="adm-field"><label>Twitter Description</label><input type="text" id="psTwD" class="adm-input" value="${esc(seo.twitter_description || '')}"></div>
                        <div class="adm-field"><label>Twitter Image URL</label><input type="text" id="psTwI" class="adm-input" value="${esc(seo.twitter_image || '')}"></div>
                        <div class="adm-field"><label>Hreflang Alternates JSON (optional)</label><textarea id="psHreflang" class="adm-textarea" rows="2" placeholder='[{"lang":"en","url":"https://..."}]'>${esc(seo.hreflang_json || '[]')}</textarea></div>
                        <div class="adm-field" style="margin-bottom:0;"><label>Custom Head Meta (Super Admin only)</label><textarea id="psCustomHead" class="adm-textarea" rows="2" ${!ADM.can('seo.scripts') ? 'disabled' : ''}>${esc(seo.custom_head_meta || '')}</textarea></div>
                    </div>

                    <div class="adm-card">
                        <div class="adm-card-hdr"><span class="adm-card-title">Page Checklist Issues (${(page.audit?.issues || []).length})</span></div>
                        ${(page.audit?.issues || []).length ? page.audit.issues.map(it => `<div style="padding:7px 0;border-bottom:1px solid var(--adm-border);font-size:12.5px;">${ADM.sevPill(it.severity)} <strong>${esc(it.message)}</strong><div style="color:#64748B;">Fix: ${esc(it.recommendation)}</div></div>`).join('') : '<div class="pill pill-green">All automated on-page checks passed cleanly.</div>'}
                    </div>
                </div>
            </div>
        `;

        const updCnt = () => {
            const tl = (seo.title || '').length, dl = (seo.meta_description || '').length;
            const tc = document.getElementById('psTitleCnt'), dc = document.getElementById('psDescCnt');
            tc.textContent = `${tl} / 60`; tc.className = 'pill ' + (tl >= 30 && tl <= 65 ? 'pill-green' : 'pill-amber');
            dc.textContent = `${dl} / 160`; dc.className = 'pill ' + (dl >= 100 && dl <= 165 ? 'pill-green' : 'pill-amber');
            document.getElementById('serpTitlePrev').textContent = seo.title || '';
            document.getElementById('serpDescPrev').textContent = seo.meta_description || '';
            document.getElementById('serpUrlPrev').textContent = (seo.canonical_url || '').trim() || (base + page.url_path);
            document.getElementById('noindexWarn').style.display = (page.is_core && page.slug !== '404' && (seo.robots_directive || '').includes('noindex')) ? 'block' : 'none';
        };
        updCnt();

        document.getElementById('psPageSel').onchange = e => ADM.navigate('page-seo', { slug: e.target.value });
        document.getElementById('psPickOg').onclick = () => ADM.openMediaPicker(p => { seo.og_image = p; document.getElementById('psOgI').value = p; ADM.markDirty(); });
        [
            ['psTitle', 'title'], ['psDesc', 'meta_description'], ['psFk', 'focus_keyword'], ['psIntent', 'search_intent'],
            ['psKw2', 'secondary_keywords'], ['psCanon', 'canonical_url'], ['psRobots', 'robots_directive'], ['psBc', 'breadcrumb_label'],
            ['psPrio', 'sitemap_priority'], ['psFreq', 'sitemap_changefreq'], ['psOgT', 'og_title'], ['psOgD', 'og_description'],
            ['psOgI', 'og_image'], ['psTwC', 'twitter_card'], ['psTwT', 'twitter_title'], ['psTwD', 'twitter_description'],
            ['psTwI', 'twitter_image'], ['psHreflang', 'hreflang_json'], ['psCustomHead', 'custom_head_meta'],
        ].forEach(([id, key]) => {
            const el = document.getElementById(id);
            if (!el) return;
            el.addEventListener(el.tagName === 'SELECT' ? 'change' : 'input', e => { seo[key] = e.target.value; updCnt(); ADM.markDirty(); });
        });
        document.getElementById('psNoArch').onchange = e => { seo.robots_noarchive = e.target.checked ? 1 : 0; ADM.markDirty(); };
        document.getElementById('psNoSnip').onchange = e => { seo.robots_nosnippet = e.target.checked ? 1 : 0; ADM.markDirty(); };
        document.getElementById('psInSm').onchange = e => { seo.in_sitemap = e.target.checked ? 1 : 0; ADM.markDirty(); };

        document.getElementById('psSaveBtn').onclick = async () => {
            const res = await ADM.api('/api/admin/seo', 'POST', { slug: page.slug, seo, schema: sc });
            if (res.success) { ADM.clearDirty(); ADM.toast(res.message); await ADM.reloadBootstrap(); }
            else ADM.toast(res.message || 'Error', 'error');
        };
    }

    // KEYWORD MANAGER (NO FAKE VOLUMES / MANUAL DATA ENTRY)
    function renderKeywordsManager(root) {
        const esc = ADM.esc;
        let q = '', pageFilter = 'all';
        const draw = () => {
            const rows = (ADM.STATE.keywords || []).filter(k => {
                if (pageFilter !== 'all' && String(k.page_id || '') !== pageFilter) return false;
                return !q || k.keyword.toLowerCase().includes(q) || (k.notes || '').toLowerCase().includes(q);
            });
            root.innerHTML = `
                <div class="adm-alert adm-alert-info">Manual Keyword Strategy Tracker — Search volume, difficulty, and ranking fields remain blank (<code>null</code>) until you enter verified data or connect Google Search Console / an external keyword API. Zero fabricated metrics.</div>
                <div class="adm-toolbar">
                    <div style="display:flex;gap:8px;flex-wrap:wrap;">
                        <input type="text" id="kwSearch" class="adm-input" style="width:220px;" placeholder="Filter keywords..." value="${esc(q)}">
                        <select id="kwPgFlt" class="adm-select" style="width:200px;"><option value="all">All Pages</option>${ADM.STATE.pages.map(p => `<option value="${p.id}" ${pageFilter === String(p.id) ? 'selected' : ''}>${esc(p.nav_label)}</option>`).join('')}</select>
                    </div>
                    <button type="button" class="adm-btn adm-btn-primary" id="kwAddBtn">+ Add Keyword</button>
                </div>
                <div class="adm-table-wrap"><table class="adm-table">
                    <thead><tr><th>Keyword</th><th>Target Page</th><th>Type / Intent</th><th>Volume</th><th>KD</th><th>Rank → Goal</th><th>Country/Lang</th><th>Status</th><th style="text-align:right;">Actions</th></tr></thead>
                    <tbody>${rows.length ? rows.map(k => `<tr>
                        <td><strong>${esc(k.keyword)}</strong>${k.notes ? `<div style="font-size:11.5px;color:#64748B;">${esc(k.notes.slice(0, 60))}</div>` : ''}</td>
                        <td>${esc(k.page_name || k.target_url || 'Unassigned')}</td>
                        <td><span class="pill ${k.keyword_type === 'primary' ? 'pill-indigo' : 'pill-slate'}">${esc(k.keyword_type)}</span> <span style="font-size:11.5px;">${esc(k.search_intent)}</span></td>
                        <td>${k.search_volume != null ? k.search_volume : '<span style="color:#94A3B8;">Manual</span>'}</td>
                        <td>${k.keyword_difficulty != null ? k.keyword_difficulty : '<span style="color:#94A3B8;">—</span>'}</td>
                        <td>${k.current_ranking != null ? '#' + k.current_ranking : '—'} → ${k.target_ranking != null ? '#' + k.target_ranking : '—'}</td>
                        <td>${esc(k.country)} / ${esc(k.language)}</td>
                        <td><span class="pill pill-green">${esc(k.status)}</span></td>
                        <td style="text-align:right;white-space:nowrap;">
                            <button type="button" class="adm-btn adm-btn-sm kw-ed" data-id="${k.id}">Edit</button>
                            <button type="button" class="adm-btn adm-btn-sm adm-btn-danger kw-rm" data-id="${k.id}">Delete</button>
                        </td>
                    </tr>`).join('') : '<tr><td colspan="9"><div class="empty-box">No keywords match filters.</div></td></tr>'}</tbody>
                </table></div>
            `;
            root.querySelector('#kwSearch').oninput = e => { q = e.target.value.toLowerCase(); draw(); };
            root.querySelector('#kwPgFlt').onchange = e => { pageFilter = e.target.value; draw(); };
            root.querySelector('#kwAddBtn').onclick = () => openKwModal(null);
            root.querySelectorAll('.kw-ed').forEach(b => b.onclick = () => openKwModal(ADM.STATE.keywords.find(x => x.id == b.dataset.id)));
            root.querySelectorAll('.kw-rm').forEach(b => b.onclick = async () => {
                if (!(await ADM.confirmDialog('Delete Keyword', 'Remove this keyword from tracking?', 'Delete'))) return;
                const res = await ADM.api('/api/admin/keywords', 'POST', { action: 'delete', id: Number(b.dataset.id) });
                if (res.success) { ADM.STATE.keywords = res.keywords; ADM.toast(res.message); draw(); }
            });
        };
        const openKwModal = (kw) => {
            const k = kw || { keyword_type: 'secondary', search_intent: 'informational', country: 'US', language: 'en', status: 'targeting' };
            const body = ADM.openModal(`
                <div class="adm-card-hdr"><span class="adm-card-title">${kw ? 'Edit Keyword' : 'Add Keyword'}</span><button type="button" class="adm-btn adm-btn-sm" id="kwMC">✕</button></div>
                <form id="kwForm">
                    <div class="adm-field"><label>Keyword *</label><input type="text" id="kfKw" class="adm-input" value="${esc(k.keyword || '')}" required></div>
                    <div class="adm-grid-2">
                        <div class="adm-field"><label>Assign Page</label><select id="kfPg" class="adm-select"><option value="">None</option>${ADM.STATE.pages.map(p => `<option value="${p.id}" ${k.page_id == p.id ? 'selected' : ''}>${esc(p.nav_label)}</option>`).join('')}</select></div>
                        <div class="adm-field"><label>Type</label><select id="kfTp" class="adm-select"><option value="primary" ${k.keyword_type === 'primary' ? 'selected' : ''}>Primary</option><option value="secondary" ${k.keyword_type === 'secondary' ? 'selected' : ''}>Secondary</option></select></div>
                        <div class="adm-field"><label>Search Intent</label><select id="kfIn" class="adm-select">${['informational', 'commercial', 'transactional', 'navigational'].map(i => `<option value="${i}" ${k.search_intent === i ? 'selected' : ''}>${i}</option>`).join('')}</select></div>
                        <div class="adm-field"><label>Status</label><select id="kfSt" class="adm-select">${['targeting', 'tracking', 'ranked', 'paused'].map(s => `<option value="${s}" ${k.status === s ? 'selected' : ''}>${s}</option>`).join('')}</select></div>
                        <div class="adm-field"><label>Search Volume (Optional)</label><input type="number" id="kfVol" class="adm-input" value="${k.search_volume ?? ''}"></div>
                        <div class="adm-field"><label>Difficulty 0-100 (Optional)</label><input type="number" id="kfKd" class="adm-input" value="${k.keyword_difficulty ?? ''}"></div>
                        <div class="adm-field"><label>Current Rank</label><input type="number" id="kfCur" class="adm-input" value="${k.current_ranking ?? ''}"></div>
                        <div class="adm-field"><label>Target Rank</label><input type="number" id="kfTgt" class="adm-input" value="${k.target_ranking ?? ''}"></div>
                        <div class="adm-field"><label>Country</label><input type="text" id="kfCo" class="adm-input" value="${esc(k.country || 'US')}"></div>
                        <div class="adm-field"><label>Language</label><input type="text" id="kfLa" class="adm-input" value="${esc(k.language || 'en')}"></div>
                    </div>
                    <div class="adm-field"><label>Notes</label><textarea id="kfNo" class="adm-textarea" rows="2">${esc(k.notes || '')}</textarea></div>
                    <button type="submit" class="adm-btn adm-btn-primary">Save Keyword</button>
                </form>
            `);
            body.querySelector('#kwMC').onclick = ADM.closeModal;
            body.querySelector('#kwForm').onsubmit = async e => {
                e.preventDefault();
                const res = await ADM.api('/api/admin/keywords', 'POST', {
                    action: kw ? 'update' : 'create', id: k.id,
                    keyword: body.querySelector('#kfKw').value.trim(),
                    page_id: body.querySelector('#kfPg').value ? Number(body.querySelector('#kfPg').value) : null,
                    keyword_type: body.querySelector('#kfTp').value, search_intent: body.querySelector('#kfIn').value,
                    status: body.querySelector('#kfSt').value, search_volume: body.querySelector('#kfVol').value,
                    keyword_difficulty: body.querySelector('#kfKd').value, current_ranking: body.querySelector('#kfCur').value,
                    target_ranking: body.querySelector('#kfTgt').value, country: body.querySelector('#kfCo').value,
                    language: body.querySelector('#kfLa').value, notes: body.querySelector('#kfNo').value,
                });
                if (res.success) { ADM.STATE.keywords = res.keywords; ADM.closeModal(); ADM.toast(res.message); draw(); }
                else ADM.toast(res.message || 'Error', 'error');
            };
        };
        draw();
    }

    // SCHEMA MANAGER
    function renderSchemaManager(root) {
        const esc = ADM.esc;
        const page = ADM.STATE.pages.find(p => p.slug === ADM.STATE.selectedSlug) || ADM.STATE.pages[0];
        const sc = JSON.parse(JSON.stringify(page.schema || {}));
        root.innerHTML = `
            <div class="adm-alert adm-alert-info">Structured Data Compliance: <code>FAQPage</code> JSON-LD is automatically emitted ONLY when visible published FAQ Q&amp;As exist on that page. Drafts/noindex pages never emit misleading structured data.</div>
            <div class="adm-card">
                <div class="adm-card-hdr">
                    <select id="scPgSel" class="adm-select" style="width:260px;">${ADM.STATE.pages.map(p => `<option value="${esc(p.slug)}" ${p.slug === page.slug ? 'selected' : ''}>${esc(p.nav_label)} (${esc(p.schema?.schema_type || 'WebPage')})</option>`).join('')}</select>
                    <button type="button" class="adm-btn adm-btn-primary" id="scSaveBtn">Save &amp; Validate Schema</button>
                </div>
                <div class="adm-grid-2">
                    <div class="adm-field"><label>Primary Schema Type</label><select id="scType" class="adm-select">${['WebApplication', 'SoftwareApplication', 'WebPage', 'Article', 'AboutPage', 'ContactPage', 'FAQPage', 'Product', 'None'].map(t => `<option value="${t}" ${sc.schema_type === t ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
                    <div class="adm-field"><label>Options</label><div style="display:flex;gap:16px;padding-top:8px;">
                        <label><input type="checkbox" id="scAuto" ${sc.auto_generate ? 'checked' : ''}> Auto-Generate Core Schemas</label>
                        <label><input type="checkbox" id="scAct" ${sc.is_active ? 'checked' : ''}> Enabled on Page</label>
                    </div></div>
                </div>
                <div class="adm-field"><label>Custom JSON-LD Override / Extension (Validated JSON)</label><textarea id="scJson" class="adm-textarea" rows="8" style="font-family:monospace;">${esc(sc.custom_json_ld || '')}</textarea></div>
            </div>
        `;
        root.querySelector('#scPgSel').onchange = e => { ADM.STATE.selectedSlug = e.target.value; renderSchemaManager(root); };
        root.querySelector('#scSaveBtn').onclick = async () => {
            const rawJson = root.querySelector('#scJson').value.trim();
            if (rawJson) { try { JSON.parse(rawJson); } catch (e) { ADM.toast('Invalid JSON syntax in Custom Schema.', 'error'); return; } }
            const res = await ADM.api('/api/admin/seo', 'POST', {
                slug: page.slug,
                seo: page.seo,
                schema: {
                    schema_type: root.querySelector('#scType').value,
                    auto_generate: root.querySelector('#scAuto').checked ? 1 : 0,
                    is_active: root.querySelector('#scAct').checked ? 1 : 0,
                    custom_json_ld: rawJson,
                }
            });
            if (res.success) { ADM.toast(res.message); await ADM.reloadBootstrap(); } else ADM.toast(res.message || 'Error', 'error');
        };
    }

    // SITEMAP MANAGER
    function renderSitemapsManager(root) {
        const esc = ADM.esc;
        let tab = 'pages';
        const draw = () => {
            const xml = tab === 'posts' ? ADM.STATE.sitemap_posts_xml : (tab === 'images' ? ADM.STATE.sitemap_images_xml : ADM.STATE.sitemap_xml);
            root.innerHTML = `
                <div class="adm-card">
                    <div class="adm-card-hdr">
                        <div class="adm-tabs">
                            <button type="button" class="adm-tab sm-t ${tab === 'pages' ? 'active' : ''}" data-t="pages">Main /sitemap.xml</button>
                            <button type="button" class="adm-tab sm-t ${tab === 'posts' ? 'active' : ''}" data-t="posts">Blog /sitemap-posts.xml</button>
                            <button type="button" class="adm-tab sm-t ${tab === 'images' ? 'active' : ''}" data-t="images">Images /sitemap-images.xml</button>
                        </div>
                        <div style="display:flex;gap:8px;">
                            <a href="/sitemap.xml" target="_blank" class="adm-btn adm-btn-sm">Open Live XML ↗</a>
                            <button type="button" class="adm-btn adm-btn-primary adm-btn-sm" onclick="document.getElementById('topSyncAllBtn').click()">Regenerate All Sitemaps</button>
                        </div>
                    </div>
                    <p style="font-size:12.5px;color:var(--adm-muted);margin-bottom:12px;">Automatically includes published &amp; indexable URLs only; drafts, private pages, 404, and <code>noindex</code> pages are excluded with accurate <code>lastmod</code> dates.</p>
                    <pre style="background:#0F172A;color:#E2E8F0;padding:14px;border-radius:10px;overflow-x:auto;font-size:12px;max-height:440px;">${esc(xml)}</pre>
                </div>
            `;
            root.querySelectorAll('.sm-t').forEach(b => b.onclick = () => { tab = b.dataset.t; draw(); });
        };
        draw();
    }

    // ROBOTS.TXT MANAGER
    function renderRobotsManager(root) {
        const esc = ADM.esc;
        const val = ADM.STATE.settings.robots_txt || ADM.STATE.robots_txt || '';
        const warns = [];
        if (/Disallow:\s*\/\s*$/m.test(val)) warns.push('CRITICAL: Contains "Disallow: /" which blocks Google from crawling your entire website!');
        if (!/Sitemap:/i.test(val)) warns.push('Warning: Missing Sitemap: directive pointing to sitemap.xml.');
        root.innerHTML = `
            <div class="adm-card" style="max-width:860px;">
                <div class="adm-card-hdr"><span class="adm-card-title">Robots.txt Crawler Control</span>
                    <div style="display:flex;gap:8px;"><a href="/robots.txt" target="_blank" class="adm-btn adm-btn-sm">View Live ↗</a>
                    <button type="button" class="adm-btn adm-btn-sm" id="rbResetBtn">Recommended Preset</button>
                    <button type="button" class="adm-btn adm-btn-primary adm-btn-sm" id="rbSaveBtn">Save robots.txt</button></div>
                </div>
                ${warns.map(w => `<div class="adm-alert adm-alert-danger">${esc(w)}</div>`).join('')}
                <textarea id="rbTxt" class="adm-textarea" rows="10" style="font-family:monospace;">${esc(val)}</textarea>
            </div>
        `;
        root.querySelector('#rbResetBtn').onclick = () => {
            root.querySelector('#rbTxt').value = `User-agent: *\nAllow: /\nDisallow: /admin/\nDisallow: /api/\nDisallow: /data/\nDisallow: /scratch/\n\nSitemap: ${getBaseUrl()}/sitemap.xml\n`;
        };
        root.querySelector('#rbSaveBtn').onclick = async () => {
            const newVal = root.querySelector('#rbTxt').value;
            if (/Disallow:\s*\/\s*$/m.test(newVal)) {
                if (!(await ADM.confirmDialog('Danger: Blocking All Crawlers', 'Your robots.txt has "Disallow: /" which blocks search engines from the entire site. Save anyway?', 'Yes, Save'))) return;
            }
            const res = await ADM.api('/api/admin/settings', 'POST', { action: 'save_settings', settings: { robots_txt: newVal } });
            if (res.success) { ADM.toast(res.message); await ADM.reloadBootstrap(); } else ADM.toast(res.message || 'Error', 'error');
        };
    }

    // REDIRECT MANAGER (w/ Chain, Loop & Conflict Detection)
    function renderRedirectsManager(root) {
        const esc = ADM.esc;
        const rds = ADM.STATE.redirects || [];
        const issues = ADM.STATE.redirect_issues || [];
        root.innerHTML = `
            ${issues.map(i => `<div class="adm-alert ${i.severity === 'critical' ? 'adm-alert-danger' : 'adm-alert-warn'}"><strong>${esc(i.type.toUpperCase())}:</strong> ${esc(i.message)}</div>`).join('')}
            <div class="adm-card">
                <div class="adm-card-hdr"><span class="adm-card-title">URL Redirects (301 / 302)</span>
                    <button type="button" class="adm-btn adm-btn-primary adm-btn-sm" id="rdAddBtn">+ Add Redirect</button></div>
                <div class="adm-table-wrap"><table class="adm-table">
                    <thead><tr><th>From Path</th><th>Target URL</th><th>Code</th><th>Hits</th><th>Status</th><th style="text-align:right;">Actions</th></tr></thead>
                    <tbody>${rds.length ? rds.map(r => `<tr>
                        <td><code>${esc(r.source_path)}</code></td><td><code>${esc(r.target_path)}</code></td><td>${r.status_code}</td><td>${r.hits || 0}</td>
                        <td><span class="pill ${r.is_active ? 'pill-green' : 'pill-slate'}">${r.is_active ? 'Active' : 'Disabled'}</span></td>
                        <td style="text-align:right;"><button type="button" class="adm-btn adm-btn-sm adm-btn-danger rd-del" data-id="${r.id}">Delete</button></td>
                    </tr>`).join('') : '<tr><td colspan="6"><div class="empty-box">No redirects configured.</div></td></tr>'}</tbody>
                </table></div>
            </div>
        `;
        root.querySelector('#rdAddBtn').onclick = () => {
            const body = ADM.openModal(`
                <div class="adm-card-hdr"><span class="adm-card-title">Create 301 / 302 Redirect</span><button type="button" class="adm-btn adm-btn-sm" id="rdMC">✕</button></div>
                <form id="rdForm">
                    <div class="adm-field"><label>Source Path *</label><input type="text" id="rdSrc" class="adm-input" placeholder="/old-page" required></div>
                    <div class="adm-field"><label>Target Path / URL *</label><input type="text" id="rdTgt" class="adm-input" placeholder="/new-page" required></div>
                    <div class="adm-field"><label>HTTP Status Code</label><select id="rdCode" class="adm-select"><option value="301">301 (Permanent — SEO Recommended)</option><option value="302">302 (Temporary)</option></select></div>
                    <button type="submit" class="adm-btn adm-btn-primary">Save Redirect</button>
                </form>
            `);
            body.querySelector('#rdMC').onclick = ADM.closeModal;
            body.querySelector('#rdForm').onsubmit = async e => {
                e.preventDefault();
                const res = await ADM.api('/api/admin/redirects', 'POST', { action: 'create', source_path: body.querySelector('#rdSrc').value.trim(), target_path: body.querySelector('#rdTgt').value.trim(), status_code: Number(body.querySelector('#rdCode').value) });
                if (res.success) { ADM.closeModal(); ADM.toast(res.message); await ADM.reloadBootstrap(); } else ADM.toast(res.message || 'Error', 'error');
            };
        };
        root.querySelectorAll('.rd-del').forEach(b => b.onclick = async () => {
            if (!(await ADM.confirmDialog('Delete Redirect', 'Delete this redirect rule?', 'Delete'))) return;
            const res = await ADM.api('/api/admin/redirects', 'POST', { action: 'delete', id: Number(b.dataset.id) });
            if (res.success) { ADM.toast(res.message); await ADM.reloadBootstrap(); }
        });
    }

    // INTERNAL LINK MANAGER
    function renderInternalLinksManager(root) {
        const lg = ADM.STATE.audit?.link_graph || {};
        const esc = ADM.esc;
        const inc = lg.incoming || {}, out = lg.outgoing || {};
        root.innerHTML = `
            <div class="adm-grid-2">
                <div class="adm-card">
                    <div class="adm-card-hdr"><span class="adm-card-title">Broken Internal Links (${(lg.broken_links || []).length})</span></div>
                    ${(lg.broken_links || []).length ? lg.broken_links.map(b => `<div class="adm-alert adm-alert-danger">On <strong>/${esc(b.from)}</strong>: broken href <code>${esc(b.href)}</code> (Anchor: "${esc(b.anchor)}")</div>`).join('') : '<div class="pill pill-green">Zero broken internal links found across HTML pages.</div>'}
                </div>
                <div class="adm-card">
                    <div class="adm-card-hdr"><span class="adm-card-title">Orphan Pages &amp; Suggested Links</span></div>
                    ${(lg.orphan_pages || []).length ? `<div class="adm-alert adm-alert-warn">Orphan pages (0 incoming internal links): ${lg.orphan_pages.map(s => `<code>/${esc(s)}</code>`).join(', ')}</div>` : '<div class="pill pill-green" style="margin-bottom:10px;">Zero orphan pages detected.</div>'}
                    ${(lg.suggestions || []).slice(0, 6).map(sg => `<div style="font-size:12.5px;padding:6px 0;border-bottom:1px solid var(--adm-border);">On <strong>/${esc(sg.from)}</strong> → consider linking to <code>${esc(sg.suggested_target)}</code> (Anchor: <em>"${esc(sg.anchor_idea)}"</em>)</div>`).join('')}
                </div>
            </div>
            <div class="adm-card">
                <div class="adm-card-hdr"><span class="adm-card-title">Page-to-Page Link Matrix</span></div>
                <div class="adm-table-wrap"><table class="adm-table">
                    <thead><tr><th>Page</th><th>Incoming Links</th><th>Outgoing Links</th><th>Action</th></tr></thead>
                    <tbody>${ADM.STATE.pages.map(p => `<tr>
                        <td><strong>${esc(p.nav_label)}</strong> <code>${esc(p.url_path)}</code></td>
                        <td><span class="pill ${(inc[p.slug] || []).length === 0 && p.slug !== 'index' && p.slug !== '404' ? 'pill-amber' : 'pill-green'}">${(inc[p.slug] || []).length} incoming</span></td>
                        <td>${(out[p.slug] || []).length} outgoing</td>
                        <td><button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('page-editor',{slug:'${esc(p.slug)}'})">Edit Links</button></td>
                    </tr>`).join('')}</tbody>
                </table></div>
            </div>
        `;
    }

    // IMAGE SEO
    function renderImageSeo(root) {
        const ia = ADM.STATE.image_audit || {};
        const esc = ADM.esc;
        root.innerHTML = `
            <div class="adm-kpi-grid">
                <div class="adm-kpi"><div class="adm-kpi-lbl">Media Library Assets</div><div class="adm-kpi-val">${ia.total_media || 0}</div></div>
                <div class="adm-kpi"><div class="adm-kpi-lbl">Missing Alt Text (HTML)</div><div class="adm-kpi-val" style="color:${(ia.missing_html_alt || []).length ? 'var(--adm-red)' : 'var(--adm-green)'};">${(ia.missing_html_alt || []).length}</div></div>
                <div class="adm-kpi"><div class="adm-kpi-lbl">Large Assets (&gt;80KB)</div><div class="adm-kpi-val" style="color:var(--adm-amber);">${(ia.large_assets || []).length}</div></div>
            </div>
            <div class="adm-card">
                <div class="adm-card-hdr"><span class="adm-card-title">Image Optimization &amp; Alt Text Audit</span><button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('media')">Open Media Library →</button></div>
                ${(ia.missing_html_alt || []).map(x => `<div class="adm-alert adm-alert-warn">Missing <code>alt</code> attribute on <strong>/${esc(x.page)}</strong> for <code>${esc(x.src)}</code></div>`).join('')}
                ${(ia.large_assets || []).map(m => `<div class="adm-alert adm-alert-info">Heavy asset <code>${esc(m.file_path)}</code> (${Math.round(m.file_size / 1024)} KB) — consider compressing or converting to WebP/AVIF.</div>`).join('')}
                ${(!(ia.missing_html_alt || []).length && !(ia.large_assets || []).length) ? '<div class="pill pill-green">All images look clean!</div>' : ''}
            </div>
        `;
    }

    // FULL PRIORITIZED SEO AUDIT
    function renderSeoAudit(root) {
        const esc = ADM.esc;
        const issues = ADM.STATE.audit?.issues || [];
        let sevFlt = 'all';
        const draw = () => {
            const list = issues.filter(i => sevFlt === 'all' || i.severity === sevFlt);
            root.innerHTML = `
                <div class="adm-toolbar">
                    <div class="adm-tabs">
                        ${['all', 'critical', 'high', 'medium', 'low'].map(s => `<button type="button" class="adm-tab aud-f ${sevFlt === s ? 'active' : ''}" data-s="${s}">${s.toUpperCase()} (${s === 'all' ? issues.length : issues.filter(x => x.severity === s).length})</button>`).join('')}
                    </div>
                    <button type="button" class="adm-btn adm-btn-primary adm-btn-sm" id="audRunBtn">Re-Run Sitewide Audit</button>
                </div>
                <div class="adm-table-wrap"><table class="adm-table">
                    <thead><tr><th>Severity</th><th>Affected Page</th><th>Issue</th><th>Recommended Fix</th><th style="text-align:right;">Action</th></tr></thead>
                    <tbody>${list.length ? list.map(i => `<tr>
                        <td>${ADM.sevPill(i.severity)}</td>
                        <td><strong>/${esc(i.page)}</strong></td>
                        <td>${esc(i.message)}</td>
                        <td style="color:#475569;">${esc(i.recommendation)}</td>
                        <td style="text-align:right;">${ADM.STATE.pages.some(p => p.slug === i.page) ? `<button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('page-seo',{slug:'${esc(i.page)}'})">Fix →</button>` : ''}</td>
                    </tr>`).join('') : '<tr><td colspan="5"><div class="empty-box">No issues in this category.</div></td></tr>'}</tbody>
                </table></div>
            `;
            root.querySelectorAll('.aud-f').forEach(b => b.onclick = () => { sevFlt = b.dataset.s; draw(); });
            root.querySelector('#audRunBtn').onclick = async () => {
                const res = await ADM.api('/api/admin/audit', 'POST', {});
                if (res.success) { ADM.STATE.audit = res.audit; ADM.toast('Sitewide audit updated.'); draw(); }
            };
        };
        draw();
    }

    // BLOG MANAGER + CATEGORIES + TAGS
    function renderBlogManager(root) {
        const esc = ADM.esc;
        let editingPost = null;
        const drawList = () => {
            const posts = ADM.STATE.blog_posts || [];
            root.innerHTML = `
                <div class="adm-toolbar">
                    <span class="adm-card-title">Blog Posts (${posts.length})</span>
                    <button type="button" class="adm-btn adm-btn-primary" id="bpNewBtn">+ Write New Article</button>
                </div>
                <div class="adm-table-wrap"><table class="adm-table">
                    <thead><tr><th>Title</th><th>Category</th><th>Status</th><th>Read Time</th><th>Updated</th><th style="text-align:right;">Actions</th></tr></thead>
                    <tbody>${posts.length ? posts.map(p => `<tr>
                        <td><strong>${esc(p.title)}</strong><div style="font-size:11.5px;color:#64748B;"><code>/blog/${esc(p.slug)}</code></div></td>
                        <td>${esc(p.category_name || 'Uncategorized')}</td>
                        <td><span class="pill ${p.status === 'published' ? 'pill-green' : 'pill-amber'}">${esc(p.status)}</span></td>
                        <td>${p.reading_time_min || 1} min</td>
                        <td>${esc((p.updated_at || '').slice(0, 10))}</td>
                        <td style="text-align:right;white-space:nowrap;">
                            <button type="button" class="adm-btn adm-btn-sm adm-btn-primary bp-ed" data-id="${p.id}">Edit</button>
                            ${p.status === 'published' ? `<a href="/blog/${esc(p.slug)}.html" target="_blank" class="adm-btn adm-btn-sm">View ↗</a>` : ''}
                            ${ADM.can('cms.delete') ? `<button type="button" class="adm-btn adm-btn-sm adm-btn-danger bp-rm" data-id="${p.id}">Delete</button>` : ''}
                        </td>
                    </tr>`).join('') : '<tr><td colspan="6"><div class="empty-box">No blog articles yet.</div></td></tr>'}</tbody>
                </table></div>
            `;
            root.querySelector('#bpNewBtn').onclick = () => { editingPost = { status: 'draft', show_toc: 1, tag_ids: [], author_name: ADM.STATE.user?.display_name || 'Adeel Ahmad' }; drawEditor(); };
            root.querySelectorAll('.bp-ed').forEach(b => b.onclick = () => { editingPost = JSON.parse(JSON.stringify(posts.find(x => x.id == b.dataset.id))); drawEditor(); });
            root.querySelectorAll('.bp-rm').forEach(b => b.onclick = async () => {
                if (!(await ADM.confirmDialog('Delete Blog Post', 'Permanently delete this article and remove from blog sitemap?', 'Delete Post'))) return;
                const res = await ADM.api('/api/admin/blog', 'POST', { action: 'delete_post', id: Number(b.dataset.id) });
                if (res.success) { ADM.toast(res.message); await ADM.reloadBootstrap(); }
            });
        };
        const drawEditor = () => {
            const p = editingPost;
            root.innerHTML = `
                <div class="adm-card">
                    <div class="adm-card-hdr">
                        <button type="button" class="adm-btn adm-btn-sm" id="bpBackBtn">← All Posts</button>
                        <div style="display:flex;gap:8px;">
                            <button type="button" class="adm-btn adm-btn-sm" id="bpSaveDraft">Save Draft</button>
                            <button type="button" class="adm-btn adm-btn-primary adm-btn-sm" id="bpSavePub">Save &amp; Publish</button>
                        </div>
                    </div>
                    <div class="adm-grid-2">
                        <div class="adm-field"><label>Article Title *</label><input type="text" id="bpTitle" class="adm-input" value="${esc(p.title || '')}"></div>
                        <div class="adm-field"><label>URL Slug</label><input type="text" id="bpSlug" class="adm-input" value="${esc(p.slug || '')}"></div>
                        <div class="adm-field"><label>Category</label><select id="bpCat" class="adm-select"><option value="">Uncategorized</option>${ADM.STATE.categories.map(c => `<option value="${c.id}" ${p.category_id == c.id ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}</select></div>
                        <div class="adm-field"><label><span>Featured Image URL</span><button type="button" class="adm-btn adm-btn-sm" id="bpPickImg">Pick Image</button></label><input type="text" id="bpImg" class="adm-input" value="${esc(p.featured_image_url || '')}"></div>
                        <div class="adm-field"><label>Author</label><input type="text" id="bpAuth" class="adm-input" value="${esc(p.author_name || 'Adeel Ahmad')}"></div>
                        <div class="adm-field"><label>Table of Contents &amp; Tags</label><div style="display:flex;gap:12px;flex-wrap:wrap;padding-top:6px;">
                            <label><input type="checkbox" id="bpToc" ${p.show_toc !== 0 ? 'checked' : ''}> Auto TOC</label>
                            ${ADM.STATE.tags.map(t => `<label style="font-size:12px;"><input type="checkbox" class="bp-tag" value="${t.id}" ${(p.tag_ids || []).includes(t.id) ? 'checked' : ''}> #${esc(t.name)}</label>`).join('')}
                        </div></div>
                    </div>
                    <div class="adm-field"><label>Excerpt</label><textarea id="bpExc" class="adm-textarea" rows="2">${esc(p.excerpt || '')}</textarea></div>
                    <div class="adm-field"><label>Article Content</label><div id="bpRichHost"></div></div>
                    <div class="adm-grid-2" style="margin-top:16px;padding-top:14px;border-top:1px solid var(--adm-border);">
                        <div class="adm-field"><label>Article SEO Title</label><input type="text" id="bpSeoT" class="adm-input" value="${esc(p.seo_title || '')}"></div>
                        <div class="adm-field"><label>Focus Keyword</label><input type="text" id="bpFk" class="adm-input" value="${esc(p.focus_keyword || '')}"></div>
                    </div>
                    <div class="adm-field" style="margin-bottom:0;"><label>Article Meta Description</label><textarea id="bpSeoD" class="adm-textarea" rows="2">${esc(p.seo_description || '')}</textarea></div>
                </div>
            `;
            root.querySelector('#bpBackBtn').onclick = drawList;
            root.querySelector('#bpPickImg').onclick = () => ADM.openMediaPicker(path => { root.querySelector('#bpImg').value = path; });
            root.querySelector('#bpRichHost').appendChild(ADM.createRichEditor(p.content_html || '', v => { p.content_html = v; }));
            const submitPost = async (status) => {
                ADM.flushRichSyncs();
                const tagIds = Array.from(root.querySelectorAll('.bp-tag:checked')).map(x => Number(x.value));
                const res = await ADM.api('/api/admin/blog', 'POST', {
                    action: 'save_post', id: p.id, status,
                    title: root.querySelector('#bpTitle').value.trim(),
                    slug: root.querySelector('#bpSlug').value.trim(),
                    category_id: root.querySelector('#bpCat').value ? Number(root.querySelector('#bpCat').value) : null,
                    featured_image_url: root.querySelector('#bpImg').value.trim(),
                    author_name: root.querySelector('#bpAuth').value.trim(),
                    show_toc: root.querySelector('#bpToc').checked ? 1 : 0,
                    tag_ids: tagIds,
                    excerpt: root.querySelector('#bpExc').value,
                    content_html: p.content_html,
                    seo_title: root.querySelector('#bpSeoT').value.trim(),
                    focus_keyword: root.querySelector('#bpFk').value.trim(),
                    seo_description: root.querySelector('#bpSeoD').value.trim(),
                });
                if (res.success) { ADM.clearDirty(); ADM.toast(res.message); await ADM.reloadBootstrap(); } else ADM.toast(res.message || 'Error', 'error');
            };
            root.querySelector('#bpSaveDraft').onclick = () => submitPost('draft');
            root.querySelector('#bpSavePub').onclick = () => submitPost(ADM.can('cms.publish') ? 'published' : 'draft');
        };
        drawList();
    }

    function renderCategoriesTags(mode, root) {
        const esc = ADM.esc;
        const list = mode === 'categories' ? ADM.STATE.categories : ADM.STATE.tags;
        root.innerHTML = `
            <div class="adm-card" style="max-width:720px;">
                <div class="adm-card-hdr"><span class="adm-card-title">${mode === 'categories' ? 'Blog Categories' : 'Blog Tags'}</span></div>
                <form id="ctForm" style="display:flex;gap:8px;margin-bottom:16px;">
                    <input type="text" id="ctName" class="adm-input" placeholder="New ${mode === 'categories' ? 'Category' : 'Tag'} Name" required>
                    <button type="submit" class="adm-btn adm-btn-primary">Add</button>
                </form>
                <div class="adm-table-wrap"><table class="adm-table" style="min-width:400px;">
                    <thead><tr><th>Name</th><th>Slug</th><th style="text-align:right;">Action</th></tr></thead>
                    <tbody>${list.map(x => `<tr><td><strong>${esc(x.name)}</strong></td><td><code>${esc(x.slug)}</code></td><td style="text-align:right;"><button type="button" class="adm-btn adm-btn-sm adm-btn-danger ct-del" data-id="${x.id}">Delete</button></td></tr>`).join('')}</tbody>
                </table></div>
            </div>
        `;
        root.querySelector('#ctForm').onsubmit = async e => {
            e.preventDefault();
            const act = mode === 'categories' ? 'save_category' : 'save_tag';
            const res = await ADM.api('/api/admin/blog', 'POST', { action: act, name: root.querySelector('#ctName').value.trim() });
            if (res.success) { ADM.toast('Saved.'); await ADM.reloadBootstrap(); }
        };
        root.querySelectorAll('.ct-del').forEach(b => b.onclick = async () => {
            const act = mode === 'categories' ? 'delete_category' : 'delete_tag';
            const res = await ADM.api('/api/admin/blog', 'POST', { action: act, id: Number(b.dataset.id) });
            if (res.success) { ADM.toast('Deleted.'); await ADM.reloadBootstrap(); }
        });
    }

    // CENTRALIZED FAQS MANAGER
    function renderFaqsManager(root) {
        const esc = ADM.esc;
        let pgFlt = 'all';
        const draw = () => {
            const rows = (ADM.STATE.faqs || []).filter(f => pgFlt === 'all' || String(f.page_id) === pgFlt);
            root.innerHTML = `
                <div class="adm-toolbar">
                    <select id="fqPgFlt" class="adm-select" style="width:240px;"><option value="all">All Pages (${ADM.STATE.faqs.length} FAQs)</option>${ADM.STATE.pages.map(p => `<option value="${p.id}" ${pgFlt === String(p.id) ? 'selected' : ''}>${esc(p.nav_label)}</option>`).join('')}</select>
                    <button type="button" class="adm-btn adm-btn-primary" id="fqAddBtn">+ Add FAQ</button>
                </div>
                <div class="adm-table-wrap"><table class="adm-table">
                    <thead><tr><th>Page &amp; Category</th><th>Question &amp; Answer</th><th>Published</th><th style="text-align:right;">Actions</th></tr></thead>
                    <tbody>${rows.map(f => `<tr>
                        <td><strong>${esc(f.page_name || 'Global')}</strong><div style="font-size:11.5px;color:#64748B;">${esc(f.category_title)}</div></td>
                        <td><strong>${esc(f.question)}</strong><div style="font-size:12px;color:#475569;">${esc(ADM.stripTags(f.answer_html).slice(0, 120))}...</div></td>
                        <td><span class="pill ${f.is_published ? 'pill-green' : 'pill-slate'}">${f.is_published ? 'Live + Schema' : 'Hidden'}</span></td>
                        <td style="text-align:right;white-space:nowrap;">
                            <button type="button" class="adm-btn adm-btn-sm fq-ed" data-id="${f.id}">Edit</button>
                            <button type="button" class="adm-btn adm-btn-sm adm-btn-danger fq-rm" data-id="${f.id}">Delete</button>
                        </td>
                    </tr>`).join('')}</tbody>
                </table></div>
            `;
            root.querySelector('#fqPgFlt').onchange = e => { pgFlt = e.target.value; draw(); };
            root.querySelector('#fqAddBtn').onclick = () => openFaqModal(null);
            root.querySelectorAll('.fq-ed').forEach(b => b.onclick = () => openFaqModal(ADM.STATE.faqs.find(x => x.id == b.dataset.id)));
            root.querySelectorAll('.fq-rm').forEach(b => b.onclick = async () => {
                if (!(await ADM.confirmDialog('Delete FAQ', 'Delete this FAQ item and update FAQPage Schema?', 'Delete'))) return;
                const res = await ADM.api('/api/admin/faqs', 'POST', { action: 'delete', id: Number(b.dataset.id) });
                if (res.success) { ADM.toast(res.message); await ADM.reloadBootstrap(); }
            });
        };
        const openFaqModal = (fq) => {
            const f = fq || { page_id: ADM.STATE.pages[0]?.id, category_title: 'Main FAQ', is_published: 1, sort_order: 0 };
            let ansHtml = f.answer_html || '<p></p>';
            const body = ADM.openModal(`
                <div class="adm-card-hdr"><span class="adm-card-title">${fq ? 'Edit FAQ' : 'Add FAQ'}</span><button type="button" class="adm-btn adm-btn-sm" id="fqMC">✕</button></div>
                <form id="fqForm">
                    <div class="adm-grid-2">
                        <div class="adm-field"><label>Page</label><select id="ffPg" class="adm-select">${ADM.STATE.pages.map(p => `<option value="${p.id}" ${f.page_id == p.id ? 'selected' : ''}>${esc(p.nav_label)}</option>`).join('')}</select></div>
                        <div class="adm-field"><label>Category Group</label><input type="text" id="ffCat" class="adm-input" value="${esc(f.category_title || 'General')}"></div>
                    </div>
                    <div class="adm-field"><label>Question *</label><input type="text" id="ffQ" class="adm-input" value="${esc(f.question || '')}" required></div>
                    <div class="adm-field"><label>Answer</label><div id="ffRich"></div></div>
                    <div style="display:flex;justify-content:space-between;align-items:center;"><label><input type="checkbox" id="ffPub" ${f.is_published ? 'checked' : ''}> Published (Emits FAQPage Schema)</label>
                    <button type="submit" class="adm-btn adm-btn-primary">Save FAQ</button></div>
                </form>
            `);
            body.querySelector('#fqMC').onclick = ADM.closeModal;
            body.querySelector('#ffRich').appendChild(ADM.createRichEditor(ansHtml, v => { ansHtml = v; }, false));
            body.querySelector('#fqForm').onsubmit = async e => {
                e.preventDefault(); ADM.flushRichSyncs();
                const res = await ADM.api('/api/admin/faqs', 'POST', {
                    action: fq ? 'update' : 'create', id: f.id,
                    page_id: Number(body.querySelector('#ffPg').value),
                    category_title: body.querySelector('#ffCat').value.trim(),
                    question: body.querySelector('#ffQ').value.trim(),
                    answer_html: ansHtml,
                    is_published: body.querySelector('#ffPub').checked ? 1 : 0,
                });
                if (res.success) { ADM.clearDirty(); ADM.closeModal(); ADM.toast(res.message); await ADM.reloadBootstrap(); }
            };
        };
        draw();
    }

    // MEDIA LIBRARY (Real Upload + Replace + Alt/Meta + Delete)
    function renderMediaLibrary(root) {
        const esc = ADM.esc;
        let q = '';
        const draw = () => {
            const list = (ADM.STATE.media || []).filter(m => !q || m.filename.toLowerCase().includes(q) || (m.alt_text || '').toLowerCase().includes(q));
            root.innerHTML = `
                <div class="adm-toolbar">
                    <input type="text" id="mdSearch" class="adm-input" style="width:240px;" placeholder="Search media library..." value="${esc(q)}">
                    <div><input type="file" id="mdFileIn" accept="image/*" style="display:none;"><button type="button" class="adm-btn adm-btn-primary" id="mdUploadBtn" ${!ADM.can('media.manage') ? 'disabled' : ''}>Upload Image</button></div>
                </div>
                <div class="media-grid">
                    ${list.map(m => `<div class="media-card-adm">
                        <div class="media-thumb"><img src="/${esc(m.file_path)}?v=${encodeURIComponent(m.updated_at || '')}" alt="${esc(m.alt_text || '')}"></div>
                        <div style="padding:10px 12px;flex:1;display:flex;flex-direction:column;gap:4px;">
                            <strong style="font-size:12.5px;word-break:break-all;">${esc(m.filename)}</strong>
                            <div style="font-size:11.5px;color:#64748B;">${Math.round((m.file_size || 0) / 1024)} KB • ${esc(m.mime_type)}</div>
                            <div style="font-size:11.5px;color:#475569;">Alt: ${esc(m.alt_text || 'Missing!')}</div>
                            <div style="display:flex;gap:6px;margin-top:auto;padding-top:8px;">
                                <button type="button" class="adm-btn adm-btn-sm md-ed" data-id="${m.id}">Edit Alt / Replace</button>
                                ${ADM.can('cms.delete') ? `<button type="button" class="adm-btn adm-btn-sm adm-btn-danger md-rm" data-id="${m.id}">✕</button>` : ''}
                            </div>
                        </div>
                    </div>`).join('')}
                </div>
            `;
            root.querySelector('#mdSearch').oninput = e => { q = e.target.value.toLowerCase(); draw(); };
            const fi = root.querySelector('#mdFileIn');
            root.querySelector('#mdUploadBtn').onclick = () => fi.click();
            fi.onchange = () => {
                const file = fi.files[0]; if (!file) return;
                const reader = new FileReader();
                reader.onload = async () => {
                    const res = await ADM.api('/api/admin/media', 'POST', { action: 'upload', filename: file.name, data_base64: reader.result, alt_text: file.name.replace(/\.[^.]+$/, '') });
                    if (res.success) { ADM.STATE.media = res.media; ADM.toast('Image uploaded cleanly.'); draw(); } else ADM.toast(res.message || 'Upload error', 'error');
                };
                reader.readAsDataURL(file);
            };
            root.querySelectorAll('.md-ed').forEach(b => b.onclick = () => {
                const m = ADM.STATE.media.find(x => x.id == b.dataset.id);
                const body = ADM.openModal(`
                    <div class="adm-card-hdr"><span class="adm-card-title">Edit Image SEO &amp; Replace File</span><button type="button" class="adm-btn adm-btn-sm" id="mdMC">✕</button></div>
                    <form id="mdMetaForm">
                        <div class="adm-field"><label>Path</label><input type="text" class="adm-input" value="${esc(m.file_path)}" disabled></div>
                        <div class="adm-field"><label>Alt Text</label><input type="text" id="mmAlt" class="adm-input" value="${esc(m.alt_text || '')}"></div>
                        <div class="adm-field"><label>Title Text</label><input type="text" id="mmTitle" class="adm-input" value="${esc(m.title_text || '')}"></div>
                        <div class="adm-field"><label>Caption</label><input type="text" id="mmCap" class="adm-input" value="${esc(m.caption || '')}"></div>
                        <div class="adm-field"><label>Replace Image File (Keeps same path without breaking URLs!)</label><input type="file" id="mmRepFile" accept="image/*" class="adm-input"></div>
                        <button type="submit" class="adm-btn adm-btn-primary">Save Image Settings</button>
                    </form>
                `);
                body.querySelector('#mdMC').onclick = ADM.closeModal;
                body.querySelector('#mdMetaForm').onsubmit = async e => {
                    e.preventDefault();
                    await ADM.api('/api/admin/media', 'POST', { action: 'update_meta', id: m.id, alt_text: body.querySelector('#mmAlt').value, title_text: body.querySelector('#mmTitle').value, caption: body.querySelector('#mmCap').value, lazy_load: 1 });
                    const rf = body.querySelector('#mmRepFile').files[0];
                    if (rf) {
                        const b64 = await new Promise(r => { const fr = new FileReader(); fr.onload = () => r(fr.result); fr.readAsDataURL(rf); });
                        await ADM.api('/api/admin/media', 'POST', { action: 'replace', id: m.id, filename: rf.name, data_base64: b64 });
                    }
                    ADM.closeModal(); ADM.toast('Media updated.'); await ADM.reloadBootstrap();
                };
            });
            root.querySelectorAll('.md-rm').forEach(b => b.onclick = async () => {
                if (!(await ADM.confirmDialog('Delete Image', 'Remove this image from Media Library?', 'Delete'))) return;
                const res = await ADM.api('/api/admin/media', 'POST', { action: 'delete', id: Number(b.dataset.id) });
                if (res.success) { ADM.toast('Media deleted.'); await ADM.reloadBootstrap(); }
            });
        };
        draw();
    }

    // ANALYTICS (REAL STATUS ONLY — NO FAKE NUMBERS) + 404 TRACKER
    function renderAnalyticsAnd404(root) {
        const esc = ADM.esc;
        const gsc = ADM.STATE.integrations.find(i => i.provider === 'gsc') || {};
        const ga4 = ADM.STATE.integrations.find(i => i.provider === 'ga4') || {};
        const nf = ADM.STATE.not_found_logs || [];
        root.innerHTML = `
            <div class="adm-grid-2">
                <div class="adm-card">
                    <div class="adm-card-hdr"><span class="adm-card-title">Google Search Console</span><span class="pill ${gsc.credentials_configured ? 'pill-green' : 'pill-amber'}">${gsc.credentials_configured ? 'Verification Configured' : 'API Not Connected'}</span></div>
                    <p style="font-size:13px;color:#475569;margin-bottom:10px;">Clicks, impressions, CTR, search queries, and country breakdowns will appear automatically once Google Search Console OAuth/Service Account credentials are connected on the backend.</p>
                    <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('integ-gsc')">Configure GSC Settings →</button>
                </div>
                <div class="adm-card">
                    <div class="adm-card-hdr"><span class="adm-card-title">Google Analytics 4</span><span class="pill ${ga4.is_enabled && ga4.measurement_id ? 'pill-green' : 'pill-amber'}">${ga4.is_enabled && ga4.measurement_id ? esc(ga4.measurement_id) : 'Not Enabled'}</span></div>
                    <p style="font-size:13px;color:#475569;margin-bottom:10px;">No simulated visitor numbers are displayed. Enable your GA4 Measurement ID in Integrations to track real traffic, organic landing pages, and conversions in Google Analytics.</p>
                    <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('integ-ga4')">Configure GA4 →</button>
                </div>
            </div>
            <div class="adm-card">
                <div class="adm-card-hdr"><span class="adm-card-title">404 Broken URL Monitor (${nf.length})</span>
                    ${nf.length ? '<button type="button" class="adm-btn adm-btn-sm adm-btn-danger" id="nfClearBtn">Clear 404 Logs</button>' : ''}</div>
                ${nf.length ? `<div class="adm-table-wrap"><table class="adm-table">
                    <thead><tr><th>Broken Path</th><th>Hits</th><th>Referrer</th><th>Last Seen</th><th>Resolution</th><th style="text-align:right;">Fix</th></tr></thead>
                    <tbody>${nf.map(n => `<tr>
                        <td><code>${esc(n.path)}</code></td><td>${n.hits}</td><td style="font-size:12px;">${esc(n.referrer || 'Direct')}</td>
                        <td style="font-size:12px;">${esc((n.last_seen_at || '').slice(0, 16))}</td>
                        <td>${n.resolved_to ? `<span class="pill pill-green">→ ${esc(n.resolved_to)}</span>` : '<span class="pill pill-amber">Unresolved</span>'}</td>
                        <td style="text-align:right;"><button type="button" class="adm-btn adm-btn-sm nf-fix" data-path="${esc(n.path)}">301 Redirect</button></td>
                    </tr>`).join('')}</tbody>
                </table></div>` : '<div class="empty-box">No 404 errors logged yet.</div>'}
            </div>
        `;
        if (root.querySelector('#nfClearBtn')) root.querySelector('#nfClearBtn').onclick = async () => {
            await ADM.api('/api/admin/notfound', 'POST', { action: 'clear' }); await ADM.reloadBootstrap();
        };
        root.querySelectorAll('.nf-fix').forEach(b => b.onclick = () => {
            const srcPath = b.dataset.path || '';
            const body = ADM.openModal(`
                <div class="adm-card-hdr"><span class="adm-card-title">Create 301 Redirect</span><button type="button" class="adm-btn adm-btn-sm" id="nfRdCancel">&times;</button></div>
                <form id="nfRdForm">
                    <div class="adm-field"><label>404 Source Path</label><input type="text" class="adm-input" value="${esc(srcPath)}" readonly></div>
                    <div class="adm-field"><label>Target URL Path *</label><input type="text" id="nfRdTgt" class="adm-input" value="/" required placeholder="/new-path"></div>
                    <div style="display:flex;gap:8px;justify-content:flex-end;">
                        <button type="button" class="adm-btn adm-btn-sm" id="nfRdCloseBtn">Cancel</button>
                        <button type="submit" class="adm-btn adm-btn-primary">Create 301 Redirect</button>
                    </div>
                </form>
            `);
            body.querySelector('#nfRdCancel').onclick = ADM.closeModal;
            body.querySelector('#nfRdCloseBtn').onclick = ADM.closeModal;
            body.querySelector('#nfRdForm').onsubmit = async e => {
                e.preventDefault();
                const tgt = body.querySelector('#nfRdTgt').value.trim();
                if (!tgt) return;
                const res = await ADM.api('/api/admin/notfound', 'POST', { action: 'resolve_redirect', path: srcPath, target_path: tgt });
                if (res && res.success === false) { ADM.toast(res.message || 'Error creating redirect', 'error'); return; }
                ADM.closeModal();
                ADM.toast('301 Redirect created.');
                await ADM.reloadBootstrap();
            };
        });
    }

    // WEBSITE SETTINGS & INTEGRATIONS
    function renderSettingsGroup(group, root) {
        const s = ADM.STATE.settings;
        const esc = ADM.esc;
        if (group === 'scripts') {
            if (!ADM.can('seo.scripts')) {
                root.innerHTML = `<div class="adm-alert adm-alert-danger">Restricted Access: Only administrators with the <code>seo.scripts</code> permission (Super Admin) may view or modify global custom scripts.</div>`;
                return;
            }
            root.innerHTML = `
                <div class="adm-card" style="max-width:860px;">
                    <div class="adm-card-hdr"><span class="adm-card-title">Custom Head &amp; Footer Scripts (Super Admin Restricted)</span></div>
                    <div class="adm-field"><label>Custom &lt;head&gt; Scripts / Verification Meta</label><textarea id="scH" class="adm-textarea" rows="6" style="font-family:monospace;">${esc(s.custom_head_scripts || '')}</textarea></div>
                    <div class="adm-field"><label>Custom &lt;/body&gt; Footer Scripts</label><textarea id="scF" class="adm-textarea" rows="6" style="font-family:monospace;">${esc(s.custom_footer_scripts || '')}</textarea></div>
                    <button type="button" class="adm-btn adm-btn-primary" id="scSaveScripts">Save Global Scripts</button>
                </div>`;
            root.querySelector('#scSaveScripts').onclick = async () => {
                const res = await ADM.api('/api/admin/settings', 'POST', { action: 'save_settings', settings: { custom_head_scripts: root.querySelector('#scH').value, custom_footer_scripts: root.querySelector('#scF').value } });
                if (res.success) { ADM.toast(res.message); await ADM.reloadBootstrap(); } else ADM.toast(res.message || 'Error', 'error');
            };
            return;
        }
        const defs = {
            general: [['site_name', 'Website Name'], ['base_url', 'Canonical Website URL'], ['language', 'Language (e.g. en)'], ['timezone', 'Timezone'], ['default_seo_title', 'Default SEO Title'], ['default_meta_description', 'Default Meta Description']],
            identity: [['site_name', 'Organization / Brand Name'], ['author', 'Founder / Author Name'], ['logo_url', 'Logo Image URL'], ['favicon_url', 'Favicon URL'], ['default_og_image', 'Default Social Share Image URL'], ['org_schema_enabled', 'Emit Organization JSON-LD (1 or 0)']],
            social: [['twitter_handle', 'Twitter / X @handle'], ['social_urls_json', 'Organization Social Profiles JSON Array (["https://..."])']],
            contact: [['contact_email', 'Primary Contact Email'], ['contact_person', 'Contact / Developer Name'], ['contact_response_time', 'Support Response Time']],
        }[group] || [];
        root.innerHTML = `
            <div class="adm-card" style="max-width:780px;">
                <div class="adm-card-hdr"><span class="adm-card-title">Website Settings — ${esc(group.toUpperCase())}</span></div>
                ${defs.map(([k, lbl]) => `<div class="adm-field"><label>${esc(lbl)}</label><input type="text" class="adm-input st-in" data-key="${k}" value="${esc(s[k] || '')}"></div>`).join('')}
                <button type="button" class="adm-btn adm-btn-primary" id="stSaveBtn" ${!ADM.can('settings.manage') ? 'disabled' : ''}>Save &amp; Sync Settings</button>
            </div>`;
        root.querySelector('#stSaveBtn').onclick = async () => {
            const patch = {};
            root.querySelectorAll('.st-in').forEach(i => patch[i.dataset.key] = i.value);
            const res = await ADM.api('/api/admin/settings', 'POST', { action: 'save_settings', settings: patch });
            if (res.success) { ADM.toast(res.message); await ADM.reloadBootstrap(); } else ADM.toast(res.message || 'Error', 'error');
        };
    }

    function renderIntegrationView(provider, root) {
        const it = ADM.STATE.integrations.find(i => i.provider === provider) || { provider, display_name: provider.toUpperCase() };
        const esc = ADM.esc;
        root.innerHTML = `
            <div class="adm-card" style="max-width:760px;">
                <div class="adm-card-hdr"><span class="adm-card-title">${esc(it.display_name)}</span><span class="pill ${it.is_enabled ? 'pill-green' : 'pill-slate'}">${it.is_enabled ? 'Enabled' : 'Disabled'}</span></div>
                <div class="adm-field"><label><input type="checkbox" id="inEn" ${it.is_enabled ? 'checked' : ''}> Enable ${esc(it.display_name)} Tags</label></div>
                ${(provider === 'ga4' || provider === 'gtm') ? `<div class="adm-field"><label>${provider === 'ga4' ? 'GA4 Measurement ID (G-XXXXXXXXXX)' : 'GTM Container ID (GTM-XXXXXXX)'}</label><input type="text" id="inMid" class="adm-input" value="${esc(it.measurement_id || '')}"></div>` : `<div class="adm-field"><label>HTML Verification Meta Content Code</label><input type="text" id="inVer" class="adm-input" value="${esc(it.verification_code || '')}"></div>`}
                <div class="adm-field"><label>Configuration Notes / Property JSON</label><textarea id="inCfg" class="adm-textarea" rows="3">${esc(it.config_json || '{}')}</textarea></div>
                <button type="button" class="adm-btn adm-btn-primary" id="inSaveBtn" ${!ADM.can('settings.manage') ? 'disabled' : ''}>Save Integration</button>
            </div>
        `;
        root.querySelector('#inSaveBtn').onclick = async () => {
            const updated = {
                provider,
                is_enabled: root.querySelector('#inEn').checked ? 1 : 0,
                measurement_id: root.querySelector('#inMid')?.value || it.measurement_id || '',
                verification_code: root.querySelector('#inVer')?.value || it.verification_code || '',
                config_json: root.querySelector('#inCfg').value,
            };
            const res = await ADM.api('/api/admin/settings', 'POST', { action: 'save_integrations', integrations: [updated] });
            if (res.success) { ADM.toast(res.message); await ADM.reloadBootstrap(); } else ADM.toast(res.message || 'Error', 'error');
        };
    }

    // USERS, ROLES, LOGS & REVISIONS
    function renderUsersManager(root) {
        if (!ADM.can('users.manage')) { root.innerHTML = '<div class="adm-alert adm-alert-danger">Permission required: <code>users.manage</code>.</div>'; return; }
        const esc = ADM.esc;
        root.innerHTML = `
            <div class="adm-card">
                <div class="adm-card-hdr"><span class="adm-card-title">Admin Users (${ADM.STATE.admin_users.length})</span><button type="button" class="adm-btn adm-btn-primary adm-btn-sm" id="uAddBtn">+ Add Admin User</button></div>
                <div class="adm-table-wrap"><table class="adm-table">
                    <thead><tr><th>User</th><th>Email</th><th>Role</th><th>Status</th><th>Last Login</th><th style="text-align:right;">Manage</th></tr></thead>
                    <tbody>${ADM.STATE.admin_users.map(u => `<tr>
                        <td><strong>${esc(u.username)}</strong><div>${esc(u.display_name)}</div></td><td>${esc(u.email)}</td>
                        <td><span class="pill pill-indigo">${esc(u.role_name)}</span></td>
                        <td><span class="pill ${u.is_active ? 'pill-green' : 'pill-red'}">${u.is_active ? 'Active' : 'Disabled'}</span></td>
                        <td style="font-size:12px;">${esc((u.last_login_at || 'Never').replace('T', ' ').slice(0, 16))}</td>
                        <td style="text-align:right;"><button type="button" class="adm-btn adm-btn-sm u-ed" data-id="${u.id}">Edit / Reset PW</button></td>
                    </tr>`).join('')}</tbody>
                </table></div>
            </div>
        `;
        const openUserM = (u) => {
            const body = ADM.openModal(`
                <div class="adm-card-hdr"><span class="adm-card-title">${u ? 'Edit Admin User' : 'Create Admin User'}</span><button type="button" class="adm-btn adm-btn-sm" id="uMC">✕</button></div>
                <form id="uForm">
                    ${!u ? `<div class="adm-field"><label>Username *</label><input type="text" id="ufU" class="adm-input" required></div><div class="adm-field"><label>Email *</label><input type="email" id="ufE" class="adm-input" required></div>` : ''}
                    <div class="adm-field"><label>Display Name</label><input type="text" id="ufD" class="adm-input" value="${esc(u?.display_name || '')}"></div>
                    <div class="adm-field"><label>Role</label><select id="ufR" class="adm-select">${ADM.STATE.roles.map(r => `<option value="${r.id}" ${u?.role_id == r.id ? 'selected' : ''}>${esc(r.name)}</option>`).join('')}</select></div>
                    <div class="adm-field"><label>${u ? 'New Password (leave blank to keep)' : 'Password (min 6 chars) *'}</label><input type="password" id="ufP" class="adm-input" ${u ? '' : 'required'}></div>
                    ${u ? `<div class="adm-field"><label><input type="checkbox" id="ufA" ${u.is_active ? 'checked' : ''}> Active</label></div>` : ''}
                    <button type="submit" class="adm-btn adm-btn-primary">Save User</button>
                </form>
            `);
            body.querySelector('#uMC').onclick = ADM.closeModal;
            body.querySelector('#uForm').onsubmit = async e => {
                e.preventDefault();
                const payload = u ? { action: 'update_user', id: u.id, display_name: body.querySelector('#ufD').value, role_id: Number(body.querySelector('#ufR').value), password: body.querySelector('#ufP').value, is_active: body.querySelector('#ufA').checked ? 1 : 0 }
                    : { action: 'create_user', username: body.querySelector('#ufU').value.trim(), email: body.querySelector('#ufE').value.trim(), display_name: body.querySelector('#ufD').value.trim(), role_id: Number(body.querySelector('#ufR').value), password: body.querySelector('#ufP').value };
                const res = await ADM.api('/api/admin/users', 'POST', payload);
                if (res.success) { ADM.closeModal(); ADM.toast(res.message); await ADM.reloadBootstrap(); } else ADM.toast(res.message || 'Error', 'error');
            };
        };
        root.querySelector('#uAddBtn').onclick = () => openUserM(null);
        root.querySelectorAll('.u-ed').forEach(b => b.onclick = () => openUserM(ADM.STATE.admin_users.find(x => x.id == b.dataset.id)));
    }

    function renderRolesMatrix(root) {
        if (!ADM.can('users.manage')) { root.innerHTML = '<div class="adm-alert adm-alert-danger">Permission required: <code>users.manage</code>.</div>'; return; }
        const esc = ADM.esc;
        root.innerHTML = ADM.STATE.roles.map(r => `
            <div class="adm-card">
                <div class="adm-card-hdr"><div><span class="adm-card-title">${esc(r.name)}</span><div style="font-size:12px;color:#64748B;">${esc(r.description)}</div></div>
                    ${r.slug !== 'super_admin' ? `<button type="button" class="adm-btn adm-btn-primary adm-btn-sm rl-save" data-rid="${r.id}">Save Role Permissions</button>` : '<span class="pill pill-indigo">Full Permissions Locked</span>'}</div>
                <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:8px;">
                    ${ADM.STATE.permissions.map(p => `<label style="font-size:12.5px;"><input type="checkbox" class="rp-chk-${r.id}" value="${esc(p.code)}" ${(r.permission_codes || []).includes(p.code) ? 'checked' : ''} ${r.slug === 'super_admin' ? 'disabled' : ''}> <code>${esc(p.code)}</code> — ${esc(p.label)}</label>`).join('')}
                </div>
            </div>
        `).join('');
        root.querySelectorAll('.rl-save').forEach(b => b.onclick = async () => {
            const rid = Number(b.dataset.rid);
            const codes = Array.from(root.querySelectorAll(`.rp-chk-${rid}:checked`)).map(x => x.value);
            const res = await ADM.api('/api/admin/users', 'POST', { action: 'update_role_permissions', role_id: rid, permission_codes: codes });
            if (res.success) { ADM.toast(res.message); await ADM.reloadBootstrap(); } else ADM.toast(res.message || 'Error', 'error');
        });
    }

    function renderActivityLogs(root) {
        const logs = ADM.STATE.activity_logs || [];
        const esc = ADM.esc;
        root.innerHTML = `<div class="adm-card"><div class="adm-card-hdr"><span class="adm-card-title">System Activity &amp; Audit Trail</span></div>
            <div class="adm-table-wrap"><table class="adm-table"><thead><tr><th>Timestamp</th><th>User</th><th>Action</th><th>Entity</th><th>IP</th></tr></thead>
            <tbody>${logs.map(l => `<tr><td style="font-size:12px;">${esc(l.created_at)}</td><td><strong>${esc(l.username)}</strong></td><td><code>${esc(l.action)}</code></td><td>${esc(l.entity_type)} ${esc(l.entity_id)}</td><td>${esc(l.ip_address || '')}</td></tr>`).join('')}</tbody></table></div></div>`;
    }

    function renderGlobalRevisions(root) {
        const revs = ADM.STATE.all_revisions || [];
        const esc = ADM.esc;
        root.innerHTML = `<div class="adm-card"><div class="adm-card-hdr"><span class="adm-card-title">Global Page Revision History</span></div>
            <div class="adm-table-wrap"><table class="adm-table"><thead><tr><th>Page</th><th>Version</th><th>Summary</th><th>Author</th><th>Date</th><th style="text-align:right;">Action</th></tr></thead>
            <tbody>${revs.map(r => `<tr><td><strong>${esc(r.nav_label)}</strong> <code>/${esc(r.slug)}</code></td><td>v${r.version_num}</td><td>${esc(r.summary)}</td><td>${esc(r.created_by)}</td><td style="font-size:12px;">${esc((r.created_at || '').slice(0, 16))}</td>
            <td style="text-align:right;"><button type="button" class="adm-btn adm-btn-sm rv-go" data-slug="${esc(r.slug)}">Open Page Revisions →</button></td></tr>`).join('')}</tbody></table></div></div>`;
        root.querySelectorAll('.rv-go').forEach(b => b.onclick = () => ADM.navigate('page-editor', { slug: b.dataset.slug }));
    }

    M.dispatchRoute = dispatchRoute;
    window.ADM_MODULES = M;
})();
