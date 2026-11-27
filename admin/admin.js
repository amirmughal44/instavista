/* TOOLSERA - Dashbyte-Style Enterprise Analytics, CMS & SEO Controller */
(function () {
    const STORAGE_KEY = 'toolsera_admin_token';
    const CSRF_KEY = 'toolsera_admin_csrf';

    const STATE = {
        user: null, pages: [], menus: [], settings: {}, integrations: [],
        keywords: [], redirects: [], redirect_issues: [], media: [], image_audit: {},
        blog_posts: [], categories: [], tags: [], faqs: [], not_found_logs: [],
        audit: {}, feedbacks: [], activity_logs: [], all_revisions: [],
        admin_users: [], roles: [], permissions: [],
        sitemap_xml: '', sitemap_posts_xml: '', sitemap_images_xml: '', robots_txt: '',
        activeRoute: 'dashboard', selectedSlug: 'index', selectedPostId: null,
        dirty: false, pageSearch: '', pageFilter: 'all', richSyncs: [],
        collapsedGroups: {},
    };

    window.ADM = {
        STATE, esc, stripTags, toast, confirmDialog, openModal, closeModal,
        openMediaPicker, can, api, reloadBootstrap, navigate, markDirty, clearDirty,
        flushRichSyncs, createRichEditor, scorePill, sevPill,
    };

    function getToken() { return sessionStorage.getItem(STORAGE_KEY) || localStorage.getItem(STORAGE_KEY) || ''; }
    function can(perm) {
        if (!STATE.user) return false;
        return STATE.user.role_slug === 'super_admin' || (STATE.user.permissions || []).includes(perm);
    }
    function esc(v) {
        return String(v == null ? '' : v).replace(/[&<>'"]/g, t => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[t] || t));
    }
    function stripTags(html) {
        const d = document.createElement('div'); d.innerHTML = html || '';
        return (d.textContent || d.innerText || '').trim();
    }
    function toast(msg, type = 'ok') {
        const c = document.getElementById('admToasts'); if (!c) return;
        const el = document.createElement('div');
        el.className = `adm-toast ${type === 'error' ? 'err' : 'ok'}`;
        el.textContent = msg; c.appendChild(el);
        setTimeout(() => el.remove(), 3800);
    }
    function scorePill(score) {
        const cls = score >= 85 ? 'pill-green' : (score >= 65 ? 'pill-amber' : 'pill-red');
        return `<span class="pill ${cls}">${score}/100</span>`;
    }
    function sevPill(sev) {
        const m = { critical: 'pill-red', high: 'pill-red', medium: 'pill-amber', low: 'pill-slate' };
        return `<span class="pill ${m[sev] || 'pill-slate'}">${esc((sev || 'low').toUpperCase())}</span>`;
    }
    function markDirty(note = 'Unsaved edits') {
        STATE.dirty = true;
        const el = document.getElementById('saveStatusText');
        if (el) el.textContent = '● ' + note;
    }
    function clearDirty(note = '') {
        STATE.dirty = false;
        const el = document.getElementById('saveStatusText');
        if (el) el.textContent = note;
    }
    function flushRichSyncs() { STATE.richSyncs.forEach(fn => { try { fn(); } catch (_) {} }); }

    function confirmDialog(title, msg, dangerLabel = 'Confirm') {
        return new Promise((resolve) => {
            const bg = document.getElementById('confirmModalBg');
            document.getElementById('confirmTitle').textContent = title;
            document.getElementById('confirmMessage').textContent = msg;
            const ok = document.getElementById('confirmOkBtn');
            const cancel = document.getElementById('confirmCancelBtn');
            ok.textContent = dangerLabel;
            bg.style.display = 'flex';
            const cleanup = (ans) => { bg.style.display = 'none'; ok.onclick = null; cancel.onclick = null; resolve(ans); };
            ok.onclick = () => cleanup(true);
            cancel.onclick = () => cleanup(false);
        });
    }

    function openModal(innerHtml) {
        const bg = document.getElementById('genericModalBg');
        const body = document.getElementById('genericModalContent');
        body.innerHTML = innerHtml; bg.style.display = 'flex'; return body;
    }
    function closeModal() { document.getElementById('genericModalBg').style.display = 'none'; }

    function openMediaPicker(onSelect) {
        const items = STATE.media || [];
        const body = openModal(`
            <div class="adm-card-hdr" style="margin-bottom:12px;">
                <span class="adm-card-title">Select Image from Media Library</span>
                <button type="button" class="adm-btn adm-btn-sm" id="mpCloseBtn">✕</button>
            </div>
            <input type="text" id="mpSearch" class="adm-input" placeholder="Filter images..." style="margin-bottom:12px;">
            <div id="mpGrid" class="media-grid" style="max-height:360px;overflow-y:auto;"></div>
        `);
        body.querySelector('#mpCloseBtn').onclick = closeModal;
        const grid = body.querySelector('#mpGrid');
        const render = () => {
            const q = (body.querySelector('#mpSearch').value || '').toLowerCase();
            const filt = items.filter(m => !q || m.filename.toLowerCase().includes(q) || (m.alt_text || '').toLowerCase().includes(q));
            if (!filt.length) { grid.innerHTML = '<div class="empty-box" style="grid-column:1/-1;">No matching images.</div>'; return; }
            grid.innerHTML = filt.map(m => `
                <button type="button" class="media-card-adm mp-pick" data-path="${esc(m.file_path)}" data-alt="${esc(m.alt_text || '')}" style="cursor:pointer;text-align:left;">
                    <div class="media-thumb" style="height:90px;"><img src="/${esc(m.file_path)}" alt="${esc(m.alt_text || '')}"></div>
                    <div style="padding:8px;font-size:12px;"><strong>${esc(m.filename)}</strong><div style="color:#6B7280;">${esc(m.alt_text || 'No alt')}</div></div>
                </button>
            `).join('');
            grid.querySelectorAll('.mp-pick').forEach(btn => btn.onclick = () => { closeModal(); onSelect(btn.dataset.path, btn.dataset.alt); });
        };
        body.querySelector('#mpSearch').oninput = render;
        render();
    }

    async function api(path, method = 'GET', payload = null) {
        const headers = { 'Content-Type': 'application/json' };
        const tok = getToken(); if (tok) headers['Authorization'] = `Bearer ${tok}`;
        const csrf = sessionStorage.getItem(CSRF_KEY); if (csrf) headers['X-CSRF-Token'] = csrf;
        const res = await fetch(path, { method, headers, body: payload ? JSON.stringify(payload) : undefined });
        if (res.status === 401 && !path.includes('/auth/login')) {
            sessionStorage.removeItem(STORAGE_KEY); localStorage.removeItem(STORAGE_KEY);
            showLogin(); throw new Error('Authentication required');
        }
        return res.json();
    }

    function createRichEditor(initialHtml, onUpdate, allowImagePick = true) {
        const wrap = document.createElement('div'); wrap.className = 'rich-wrap';
        const tb = document.createElement('div'); tb.className = 'rich-tb';
        const area = document.createElement('div'); area.className = 'rich-area'; area.contentEditable = 'true'; area.innerHTML = initialHtml || '<p></p>';
        const src = document.createElement('textarea'); src.className = 'rich-src'; src.style.display = 'none'; src.value = initialHtml || '';
        let srcMode = false;
        const notify = () => { onUpdate(srcMode ? src.value : area.innerHTML); markDirty(); };
        area.addEventListener('input', notify); src.addEventListener('input', notify);
        const exec = (cmd, val = null) => { if (!srcMode) { area.focus(); document.execCommand(cmd, false, val); notify(); } };
        [['B', () => exec('bold')], ['I', () => exec('italic')], ['U', () => exec('underline')], ['H2', () => exec('formatBlock', '<h2>')], ['H3', () => exec('formatBlock', '<h3>')], ['¶', () => exec('formatBlock', '<p>')], ['• List', () => exec('insertUnorderedList')], ['1. List', () => exec('insertOrderedList')], ['Link', () => {
            if (srcMode) return;
            const sel = window.getSelection();
            const savedRange = (sel && sel.rangeCount > 0) ? sel.getRangeAt(0).cloneRange() : null;
            const body = openModal(`
                <div class="adm-card-hdr"><span class="adm-card-title">Insert Hyperlink</span><button type="button" class="adm-btn adm-btn-sm" id="rlClose">Close</button></div>
                <form id="rlForm">
                    <div class="adm-field"><label>Destination URL</label><input type="url" id="rlUrl" class="adm-input" value="https://" required></div>
                    <button type="submit" class="adm-btn adm-btn-primary">Apply Link</button>
                </form>
            `);
            body.querySelector('#rlClose').onclick = closeModal;
            body.querySelector('#rlForm').onsubmit = (e) => {
                e.preventDefault();
                const u = body.querySelector('#rlUrl').value.trim();
                closeModal();
                area.focus();
                if (savedRange && sel) { sel.removeAllRanges(); sel.addRange(savedRange); }
                if (u) exec('createLink', u);
            };
        }]].forEach(([lbl, fn]) => {
            const b = document.createElement('button'); b.type = 'button'; b.className = 'rich-btn'; b.textContent = lbl;
            b.onmousedown = e => e.preventDefault(); b.onclick = fn; tb.appendChild(b);
        });
        if (allowImagePick) {
            const imgBtn = document.createElement('button'); imgBtn.type = 'button'; imgBtn.className = 'rich-btn'; imgBtn.textContent = 'Image';
            imgBtn.onclick = () => openMediaPicker((p, alt) => {
                if (srcMode) return;
                area.focus(); document.execCommand('insertHTML', false, `<img src="${esc(p)}" alt="${esc(alt)}" loading="lazy" style="max-width:100%;border-radius:8px;margin:10px 0;">`); notify();
            });
            tb.appendChild(imgBtn);
        }
        const tog = document.createElement('button'); tog.type = 'button'; tog.className = 'rich-btn'; tog.style.marginLeft = 'auto'; tog.textContent = '<> HTML';
        tog.onclick = () => {
            srcMode = !srcMode;
            if (srcMode) { src.value = area.innerHTML; area.style.display = 'none'; src.style.display = 'block'; tog.textContent = 'Visual'; }
            else { area.innerHTML = src.value; src.style.display = 'none'; area.style.display = 'block'; tog.textContent = '<> HTML'; }
        };
        tb.appendChild(tog); wrap.append(tb, area, src);
        STATE.richSyncs.push(() => onUpdate(srcMode ? src.value : area.innerHTML));
        return wrap;
    }

    // Crisp Stroke SVG Icons Matching Clean Enterprise Dashboard Design
    function navIcon(route) {
        const s = 'width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"';
        const icons = {
            dashboard: `<svg ${s}><rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/></svg>`,
            pages: `<svg ${s}><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>`,
            'page-editor': `<svg ${s}><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>`,
            'create-page': `<svg ${s}><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="16"/><line x1="8" y1="12" x2="16" y2="12"/></svg>`,
            menus: `<svg ${s}><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/></svg>`,
            'header-settings': `<svg ${s}><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="3" y1="9" x2="21" y2="9"/></svg>`,
            'footer-settings': `<svg ${s}><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="3" y1="15" x2="21" y2="15"/></svg>`,
            'global-sections': `<svg ${s}><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>`,
            'seo-overview': `<svg ${s}><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>`,
            'page-seo': `<svg ${s}><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>`,
            keywords: `<svg ${s}><path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/></svg>`,
            schemas: `<svg ${s}><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>`,
            sitemaps: `<svg ${s}><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>`,
            robots: `<svg ${s}><rect x="4" y="8" width="16" height="12" rx="2"/><path d="M12 2v6"/><circle cx="9" cy="14" r="1"/><circle cx="15" cy="14" r="1"/></svg>`,
            redirects: `<svg ${s}><polyline points="15 14 20 9 15 4"/><path d="M4 20v-7a4 4 0 0 1 4-4h12"/></svg>`,
            'internal-links': `<svg ${s}><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>`,
            'image-seo': `<svg ${s}><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>`,
            'seo-audit': `<svg ${s}><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`,
            'blog-posts': `<svg ${s}><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>`,
            categories: `<svg ${s}><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>`,
            tags: `<svg ${s}><path d="M4 9h16"/><path d="M4 15h16"/><path d="M10 3L8 21"/><path d="M16 3l-2 18"/></svg>`,
            faqs: `<svg ${s}><circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>`,
            'landing-pages': `<svg ${s}><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>`,
            media: `<svg ${s}><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>`,
            analytics: `<svg ${s}><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>`,
            'legal-pages': `<svg ${s}><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg>`,
            users: `<svg ${s}><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
            roles: `<svg ${s}><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`,
            'activity-logs': `<svg ${s}><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>`,
            revisions: `<svg ${s}><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/></svg>`,
        };
        return icons[route] || `<svg ${s}><circle cx="12" cy="12" r="4"/></svg>`;
    }

    const NAV_GROUPS = [
        { title: 'Dashboard', items: [['dashboard', 'Website & SEO Overview'], ['analytics', 'Analytics & 404 Monitor'], ['seo-audit', 'SEO Audit Reports']] },
        {
            title: 'Website Content',
            items: [
                ['pages', 'All Pages'],
                ['page-editor', 'Page Editor'],
                ['create-page', 'Create New Page'],
                ['legal-pages', 'Legal Pages'],
                ['menus', 'Navigation Menus'],
                ['header-settings', 'Header Management'],
                ['footer-settings', 'Footer Management'],
                ['global-sections', 'Global Sections & Feedback'],
            ],
        },
        {
            title: 'SEO Management',
            items: [
                ['seo-overview', 'SEO Overview'],
                ['page-seo', 'Page SEO'],
                ['keywords', 'Keyword Manager'],
                ['schemas', 'Schema Manager'],
                ['sitemaps', 'Sitemap Manager'],
                ['robots', 'Robots.txt Manager'],
                ['redirects', 'Redirect Manager'],
                ['internal-links', 'Internal Link Manager'],
                ['image-seo', 'Image SEO'],
            ],
        },
        {
            title: 'Applications & Content',
            items: [
                ['media', 'Media Library'],
                ['blog-posts', 'Blog Posts'],
                ['categories', 'Categories'],
                ['tags', 'Tags'],
                ['faqs', 'FAQs'],
                ['landing-pages', 'Landing Pages'],
            ],
        },
        {
            title: 'Settings & System',
            items: [
                ['settings-general', 'General Settings'],
                ['settings-identity', 'Website Identity'],
                ['settings-social', 'Social Media'],
                ['settings-contact', 'Contact Information'],
                ['settings-scripts', 'Custom Scripts'],
                ['integ-gsc', 'Google Search Console'],
                ['integ-ga4', 'Google Analytics 4'],
                ['integ-gtm', 'Google Tag Manager'],
                ['integ-bing', 'Bing Webmaster Tools'],
                ['users', 'Admin Users'],
                ['roles', 'Roles & Permissions'],
                ['activity-logs', 'Activity Logs'],
                ['revisions', 'Revision History'],
            ],
        },
    ];

    function renderSidebar() {
        const nav = document.getElementById('admSidebarNav');
        const crit = (STATE.audit?.summary?.critical || 0) + (STATE.audit?.summary?.high || 0);
        nav.innerHTML = NAV_GROUPS.map(g => {
            const collapsed = !!STATE.collapsedGroups[g.title];
            return `
            <div class="adm-nav-group ${collapsed ? 'collapsed' : ''}" data-group="${esc(g.title)}">
                <button type="button" class="adm-nav-group-btn">
                    <span>${esc(g.title)}</span>
                    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="${collapsed ? '9 18 15 12 9 6' : '6 9 12 15 18 9'}"/></svg>
                </button>
                <div class="adm-nav-group-items">
                    ${g.items.map(([id, lbl]) => {
                        let badge = '';
                        if (id === 'seo-audit' && crit > 0) badge = `<span class="adm-nav-badge danger">${crit}</span>`;
                        else if (id === 'pages') badge = `<span class="adm-nav-badge">${STATE.pages.length}</span>`;
                        return `<button type="button" class="adm-nav-item ${STATE.activeRoute === id ? 'active' : ''}" data-route="${id}">
                            <span class="adm-nav-item-left">${navIcon(id)}<span>${esc(lbl)}</span></span>${badge}
                        </button>`;
                    }).join('')}
                </div>
            </div>`;
        }).join('');

        nav.querySelectorAll('.adm-nav-group-btn').forEach(btn => {
            btn.onclick = () => {
                const grp = btn.parentElement.dataset.group;
                STATE.collapsedGroups[grp] = !STATE.collapsedGroups[grp];
                renderSidebar();
            };
        });
        nav.querySelectorAll('.adm-nav-item').forEach(btn => btn.onclick = () => navigate(btn.dataset.route));
    }

    function updateHeaderIdentityAndAlerts() {
        const u = STATE.user || {};
        const name = u.display_name || u.username || 'Admin';
        const initials = name.split(/\s+/).map(w => w[0] || '').join('').slice(0, 2).toUpperCase() || 'AD';
        document.getElementById('userRoleChip').textContent = u.role_name || 'Admin';
        document.getElementById('currentUserName').textContent = name;
        document.getElementById('currentUserRoleText').textContent = u.role_name || 'Admin';
        document.getElementById('sidebarAvatar').innerHTML = `${esc(initials)}<span class="adm-avatar-dot"></span>`;
        document.getElementById('topUserAvatar').innerHTML = `${esc(initials)}<span class="adm-avatar-dot"></span>`;

        const issues = (STATE.audit?.issues || []).filter(i => i.severity === 'critical' || i.severity === 'high');
        const newFbs = (STATE.feedbacks || []).filter(f => f.status === 'New');
        const totalAlerts = issues.length + newFbs.length;
        const badge = document.getElementById('topNotifBadge');
        if (totalAlerts > 0) {
            badge.style.display = 'flex';
            badge.textContent = totalAlerts > 99 ? '99+' : String(totalAlerts);
        } else {
            badge.style.display = 'none';
        }
        const pop = document.getElementById('topNotifPopover');
        pop.innerHTML = `
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
                <strong style="font-size:13px;">Notifications (${totalAlerts})</strong>
                <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('seo-audit')">View Audit</button>
            </div>
            ${issues.slice(0, 3).map(i => `<div style="padding:7px 0;border-bottom:1px solid #F3F4F6;font-size:12px;">${sevPill(i.severity)} <strong>/${esc(i.page)}</strong> — ${esc(i.message)}</div>`).join('')}
            ${newFbs.slice(0, 3).map(f => `<div style="padding:7px 0;border-bottom:1px solid #F3F4F6;font-size:12px;"><span class="pill pill-indigo">Feedback</span> <strong>${esc(f.name)}</strong>: ${esc((f.subject || f.message || '').slice(0, 55))}</div>`).join('')}
            ${totalAlerts === 0 ? '<div style="font-size:12.5px;color:#6B7280;">All clear — no urgent alerts or unread feedbacks.</div>' : ''}
        `;
    }

    async function navigate(route, extra = {}) {
        if (STATE.dirty) {
            const ok = await confirmDialog('Unsaved Changes', 'You have unsaved edits. Leave without saving?', 'Discard & Continue');
            if (!ok) return;
            clearDirty('');
        }
        if (extra.slug) STATE.selectedSlug = extra.slug;
        if (extra.postId !== undefined) STATE.selectedPostId = extra.postId;
        STATE.activeRoute = route;
        document.getElementById('admSidebar').classList.remove('open');
        document.getElementById('topNotifPopover').style.display = 'none';
        renderSidebar();
        renderActiveView();
    }

    async function reloadBootstrap() {
        const res = await api('/api/admin/bootstrap', 'GET');
        if (!res.success) throw new Error(res.message || 'Bootstrap failed');
        Object.assign(STATE, {
            user: res.user, pages: res.pages || [], menus: res.menus || [],
            settings: res.settings || {}, integrations: res.integrations || [],
            keywords: res.keywords || [], redirects: res.redirects || [],
            redirect_issues: res.redirect_issues || [], media: res.media || [],
            image_audit: res.image_audit || {}, blog_posts: res.blog_posts || [],
            categories: res.categories || [], tags: res.tags || [], faqs: res.faqs || [],
            not_found_logs: res.not_found_logs || [], audit: res.audit || {},
            feedbacks: res.feedbacks || [], activity_logs: res.activity_logs || [],
            all_revisions: res.all_revisions || [], admin_users: res.admin_users || [],
            roles: res.roles || [], permissions: res.permissions || [],
            sitemap_xml: res.sitemap_xml || '', sitemap_posts_xml: res.sitemap_posts_xml || '',
            sitemap_images_xml: res.sitemap_images_xml || '', robots_txt: res.robots_txt || '',
            storage_mode: res.storage_mode || 'persistent_sqlite',
        });
        updateHeaderIdentityAndAlerts();
        renderSidebar();
        renderActiveView();
    }

    function renderActiveView() {
        STATE.richSyncs = [];
        const root = document.getElementById('admContent');
        const r = STATE.activeRoute;
        const M = window.ADM_MODULES || {};

        let grpName = 'Dashboard', lblName = 'Website & SEO Overview';
        for (const g of NAV_GROUPS) {
            const f = g.items.find(x => x[0] === r);
            if (f) { grpName = g.title; lblName = f[1]; break; }
        }

        const headerBanner = r === 'dashboard'
            ? `<div class="db-page-header">
                    <div>
                        <div class="db-breadcrumb">Dashboard / <span class="cur">${esc(lblName)}</span></div>
                        <h1 class="db-title">Welcome to Dashboard</h1>
                    </div>
                    <div class="db-hdr-actions">
                        <button type="button" class="adm-icon-btn" title="Edit Home Page" onclick="ADM.navigate('page-editor',{slug:'index'})"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg></button>
                        <button type="button" class="adm-icon-btn" title="Print Report" onclick="window.print()"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg></button>
                        <button type="button" class="adm-icon-btn" title="Run SEO Audit" onclick="ADM.navigate('seo-audit')"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg></button>
                    </div>
               </div>`
            : `<div class="db-page-header">
                    <div>
                        <div class="db-breadcrumb">${esc(grpName)} / <span class="cur">${esc(lblName)}</span></div>
                        <h1 class="db-title">${esc(lblName)}</h1>
                    </div>
                    <div class="db-hdr-actions">
                        <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('dashboard')">← Back to Dashboard</button>
                    </div>
               </div>`;

        const container = document.createElement('div');
        root.innerHTML = headerBanner;
        root.appendChild(container);

        if (r === 'dashboard') return renderDashboard(container);
        if (r === 'pages' || r === 'landing-pages') return renderPagesList(container, r === 'landing-pages');
        if (r === 'page-editor') return renderPageEditor(container);
        if (r === 'create-page') return renderCreatePage(container);
        if (r === 'menus') return renderMenusManager(container);
        if (r === 'header-settings') return M.renderHeaderFooterSettings?.(container, 'header');
        if (r === 'footer-settings') return M.renderHeaderFooterSettings?.(container, 'footer');
        if (r === 'global-sections') return M.renderGlobalFeedbackView?.(container);
        if (r === 'legal-pages') return renderLegalPagesHub(container);
        if (M.dispatchRoute && M.dispatchRoute(r, container)) return;
        container.innerHTML = `<div class="empty-box">View "${esc(r)}" not found.</div>`;
    }

    // DASHBYTE-STYLE ANALYTICS DASHBOARD (100% REAL LIVE CMS & SEO METRICS)
    function renderDashboard(root) {
        const pages = STATE.pages || [];
        const pubPages = pages.filter(p => p.status === 'published');
        const pubPosts = (STATE.blog_posts || []).filter(p => p.status === 'published');
        const totalPublished = pubPages.length + pubPosts.length;
        const avgScore = STATE.audit?.summary?.avg_score ?? 0;
        const critHigh = (STATE.audit?.summary?.critical || 0) + (STATE.audit?.summary?.high || 0);
        const totalKeywords = STATE.keywords.length;
        const totalRedirects = STATE.redirects.length;
        const connectedIntegs = (STATE.integrations || []).filter(i => i.is_enabled || i.credentials_configured).length;
        const total404 = (STATE.not_found_logs || []).length;

        // Real micro-bar sparkline builder (height values mapped cleanly)
        const sparkBars = (vals, color1, color2) => vals.slice(0, 14).map((v, i) => {
            const h = Math.max(8, Math.min(52, Math.round(v)));
            const col = i >= vals.length - 5 ? color1 : (i >= vals.length - 9 ? color2 : '#E5E7EB');
            return `<span class="db-spark-bar" style="height:${h}px;background:${col};"></span>`;
        }).join('');

        const scoreSeries = pages.map(p => (p.audit?.score ?? 50) * 0.52);
        const wordSeries = pages.map(p => Math.min(52, Math.max(10, Math.round((p.audit?.word_count || 60) / 12))));
        const kwPerPage = pages.map(p => Math.min(52, 10 + (STATE.keywords.filter(k => k.page_id === p.id).length * 9)));

        // Row 2 Left: Interactive Stacked Bar Chart across REAL CMS Pages
        const chartPages = pages.slice(0, 15);
        const barsHtml = chartPages.map(p => {
            const sc = p.audit?.score ?? 0; // 0..100
            const wc = p.audit?.word_count || 0;
            const botPct = Math.round(sc * 0.65); // primary cobalt bar height
            const topPct = Math.min(35, Math.round(Math.min(100, wc / 6) * 0.35)); // sky top bar height (content depth)
            return `<div class="db-bar-col" data-slug="${esc(p.slug)}" title="${esc(p.nav_label)} (${esc(p.url_path)}): ${sc}/100 SEO • ${wc} words • ${p.audit?.h2_count || 0} H2s">
                <div class="db-bar-stack" style="height:${Math.max(8, botPct + topPct)}%;">
                    <div class="db-bar-top" style="height:${Math.round((topPct / Math.max(botPct + topPct, 1)) * 100)}%;"></div>
                    <div class="db-bar-bot" style="flex:1;"></div>
                </div>
                <span class="db-bar-lbl">${esc(p.slug === 'index' ? 'home' : p.slug.replace(/-downloader|-viewer|-generator|-policy/g, ''))}</span>
            </div>`;
        }).join('');

        // Row 2 Right: Real SEO Performance Tier Breakdown
        const tiers = [
            { label: 'Excellent (90–100)', color: '#C0266A', count: pages.filter(p => p.status === 'published' && (p.audit?.score || 0) >= 90).length },
            { label: 'Very Good (80–89)', color: '#10B981', count: pages.filter(p => p.status === 'published' && (p.audit?.score || 0) >= 80 && (p.audit?.score || 0) < 90).length },
            { label: 'Good (65–79)', color: '#F58529', count: pages.filter(p => p.status === 'published' && (p.audit?.score || 0) >= 65 && (p.audit?.score || 0) < 80).length },
            { label: 'Needs Work (<65)', color: '#EF4444', count: pages.filter(p => p.status === 'published' && (p.audit?.score || 0) < 65).length },
            { label: 'Draft / Scheduled', color: '#7E2ED8', count: pages.filter(p => p.status !== 'published').length },
            { label: 'Critical / High Alerts', color: '#EC4899', count: critHigh },
        ];
        const tierTotal = Math.max(1, tiers.reduce((s, t) => s + t.count, 0));

        // Row 3 Right Table: Core & High-Priority Pages SEO Table
        const topPages = [...pages].sort((a, b) => (a.audit?.score ?? 100) - (b.audit?.score ?? 100)).slice(0, 6);

        root.innerHTML = `
            ${STATE.storage_mode === 'ephemeral_tmp' ? `<div class="adm-alert adm-alert-warn"><strong>Ephemeral Serverless Storage (/tmp):</strong> Running on a read-only filesystem without a persistent database mount; CMS changes only live for the active warm worker instance.</div>` : ''}
            <!-- Row 1: 3 Dashbyte KPI Sparkline Cards -->
            <div class="db-kpi-3">
                <div class="db-metric-card" style="cursor:pointer;" onclick="ADM.navigate('pages')">
                    <div>
                        <div class="db-metric-num">${totalPublished.toLocaleString()}</div>
                        <div class="db-metric-lbl">Published URLs</div>
                        <div class="db-metric-sub">${pubPages.length} core/custom pages &amp; ${pubPosts.length} blog posts live in sitemap.</div>
                    </div>
                    <div class="db-spark-bars">${sparkBars(wordSeries, '#C0266A', '#FBCFE8')}</div>
                </div>

                <div class="db-metric-card" style="cursor:pointer;" onclick="ADM.navigate('keywords')">
                    <div>
                        <div class="db-metric-num">${totalKeywords.toLocaleString()}</div>
                        <div class="db-metric-lbl">Tracked Keywords</div>
                        <div class="db-metric-sub">Assigned primary &amp; secondary terms + ${pages.filter(p => p.schema?.is_active).length} Schema blocks.</div>
                    </div>
                    <div class="db-spark-bars">${sparkBars(kwPerPage, '#7E2ED8', '#DDD6FE')}</div>
                </div>

                <div class="db-metric-card" style="cursor:pointer;" onclick="ADM.navigate('seo-audit')">
                    <div>
                        <div class="db-metric-num">${avgScore}<span style="font-size:17px;color:#6B7280;">%</span></div>
                        <div class="db-metric-lbl">SEO Checklist Avg</div>
                        <div class="db-metric-sub">${critHigh} critical/high alerts • ${totalRedirects} active 301/302 redirects.</div>
                    </div>
                    <div class="db-spark-bars">${sparkBars(scoreSeries, '#F58529', '#FED7AA')}</div>
                </div>
            </div>

            <!-- Row 2: Stacked Page SEO Chart & Performance Tiers -->
            <div class="db-row-mid">
                <div class="db-card">
                    <div class="db-card-top">
                        <span class="db-card-h">Page Optimization &amp; Word Depth</span>
                        <div class="db-card-tools">
                            <span style="font-size:11.5px;display:inline-flex;align-items:center;gap:5px;margin-right:8px;"><span style="width:9px;height:9px;border-radius:2px;background:#C0266A;display:inline-block;"></span>SEO Score</span>
                            <span style="font-size:11.5px;display:inline-flex;align-items:center;gap:5px;margin-right:8px;"><span style="width:9px;height:9px;border-radius:2px;background:#F5D0FE;display:inline-block;"></span>Copy Depth</span>
                            <button type="button" class="adm-btn adm-btn-sm" id="dbAuditRefreshBtn">Re-Audit</button>
                        </div>
                    </div>
                    <div class="db-chart-area">
                        <div class="db-grid-lines">
                            <div class="db-grid-line"><span class="db-grid-y">100</span></div>
                            <div class="db-grid-line"><span class="db-grid-y">75</span></div>
                            <div class="db-grid-line"><span class="db-grid-y">50</span></div>
                            <div class="db-grid-line"><span class="db-grid-y">25</span></div>
                            <div class="db-grid-line"><span class="db-grid-y">0</span></div>
                        </div>
                        <div class="db-bars-row">${barsHtml}</div>
                    </div>
                </div>

                <div class="db-card">
                    <div class="db-card-top">
                        <span class="db-card-h">SEO Health Breakdown</span>
                        <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('seo-overview')">Overview</button>
                    </div>
                    <div class="db-perf-score">
                        <span class="db-perf-num">${(avgScore / 10).toFixed(1)}</span>
                        <span class="db-perf-delta">${critHigh === 0 ? '✓ 0 Critical' : critHigh + ' Priority'}</span>
                    </div>
                    <div class="db-perf-sub">Internal SEO Checklist Score (out of 10.0)</div>
                    <div class="db-seg-bar">
                        ${tiers.filter(t => t.count > 0).map(t => `<span style="width:${(t.count / tierTotal) * 100}%;background:${t.color};" title="${esc(t.label)}: ${t.count}"></span>`).join('')}
                    </div>
                    <div>
                        ${tiers.map(t => `<div class="db-perf-row">
                            <span style="display:flex;align-items:center;"><span class="db-ring-dot" style="border-color:${t.color};"></span>${esc(t.label)}</span>
                            <span style="display:flex;gap:18px;font-variant-numeric:tabular-nums;"><strong>${t.count}</strong><span style="color:#6B7280;width:36px;text-align:right;">${Math.round((t.count / tierTotal) * 100)}%</span></span>
                        </div>`).join('')}
                    </div>
                </div>
            </div>

            <!-- Row 3: Acquisition/Integrations Card + Pages Table -->
            <div class="db-row-bot">
                <div class="db-card">
                    <div class="db-card-top">
                        <span class="db-card-h">Integrations &amp; Crawl Health</span>
                        <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('integ-gsc')">Setup</button>
                    </div>
                    <p style="font-size:12.5px;color:#6B7280;line-height:1.55;">
                        Connect Google Search Console &amp; GA4 to pull live organic clicks, impressions, and search queries cleanly without fabricated metrics. <a href="javascript:void(0)" onclick="ADM.navigate('analytics')">Learn more</a>
                    </p>
                    <div class="db-acq-grid">
                        <div class="db-acq-tile" onclick="ADM.navigate('integ-gsc')">
                            <div class="db-acq-icon" style="background:#4F63F5;">
                                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
                            </div>
                            <div>
                                <div style="font-family:var(--adm-display);font-size:20px;font-weight:700;color:#111827;">${connectedIntegs} / 4</div>
                                <div style="font-size:11.5px;color:#6B7280;">SEO Integrations</div>
                            </div>
                        </div>
                        <div class="db-acq-tile" onclick="ADM.navigate('analytics')">
                            <div class="db-acq-icon" style="background:#60A5FA;">
                                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
                            </div>
                            <div>
                                <div style="font-family:var(--adm-display);font-size:20px;font-weight:700;color:#111827;">${total404}</div>
                                <div style="font-size:11.5px;color:#6B7280;">Logged 404 Paths</div>
                            </div>
                        </div>
                    </div>
                </div>

                <div class="db-card">
                    <div class="db-card-top">
                        <span class="db-card-h">Pages Needing Attention &amp; Quick Edit</span>
                        <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('pages')">All ${pages.length} Pages →</button>
                    </div>
                    <div class="adm-table-wrap" style="border:none;">
                        <table class="adm-table" style="min-width:440px;">
                            <thead><tr><th>Page</th><th>Words / H2s</th><th>Checklist</th><th style="text-align:right;">Action</th></tr></thead>
                            <tbody>
                                ${topPages.map(p => `<tr>
                                    <td><strong style="color:#111827;">${esc(p.nav_label)}</strong> <code style="margin-left:6px;">${esc(p.url_path)}</code></td>
                                    <td style="font-variant-numeric:tabular-nums;">${p.audit?.word_count || 0}w / ${p.audit?.h2_count || 0} H2</td>
                                    <td>${scorePill(p.audit?.score ?? 0)}</td>
                                    <td style="text-align:right;">
                                        <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('page-editor',{slug:'${esc(p.slug)}'})">Edit</button>
                                        <button type="button" class="adm-btn adm-btn-sm adm-btn-primary" onclick="ADM.navigate('page-seo',{slug:'${esc(p.slug)}'})">SEO</button>
                                    </td>
                                </tr>`).join('')}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        `;

        root.querySelectorAll('.db-bar-col').forEach(col => col.onclick = () => navigate('page-seo', { slug: col.dataset.slug }));
        root.querySelector('#dbAuditRefreshBtn').onclick = async () => {
            const res = await api('/api/admin/audit', 'POST', {});
            if (res.success) { toast('Sitewide SEO Audit updated.'); await reloadBootstrap(); }
        };
    }

    // ALL PAGES LIST
    function renderPagesList(root, landingOnly = false) {
        let list = STATE.pages.filter(p => {
            if (landingOnly && p.template !== 'home' && p.template !== 'tool' && p.template !== 'custom') return false;
            if (STATE.pageFilter === 'legal' && !p.is_legal) return false;
            if (STATE.pageFilter === 'draft' && p.status === 'published') return false;
            if (STATE.pageFilter === 'published' && p.status !== 'published') return false;
            const q = STATE.pageSearch.toLowerCase().trim();
            return !q || p.slug.includes(q) || p.nav_label.toLowerCase().includes(q) || (p.seo?.title || '').toLowerCase().includes(q);
        });
        root.innerHTML = `
            <div class="adm-toolbar">
                <div style="display:flex;gap:8px;flex-wrap:wrap;">
                    <input type="text" id="pgSearchIn" class="adm-input" style="width:240px;" placeholder="Filter pages or slugs..." value="${esc(STATE.pageSearch)}">
                    <select id="pgFilterSel" class="adm-select" style="width:155px;">
                        <option value="all" ${STATE.pageFilter === 'all' ? 'selected' : ''}>All Statuses</option>
                        <option value="published" ${STATE.pageFilter === 'published' ? 'selected' : ''}>Published Only</option>
                        <option value="draft" ${STATE.pageFilter === 'draft' ? 'selected' : ''}>Draft / Scheduled</option>
                        <option value="legal" ${STATE.pageFilter === 'legal' ? 'selected' : ''}>Legal Pages</option>
                    </select>
                </div>
                <button type="button" class="adm-btn adm-btn-primary" onclick="ADM.navigate('create-page')">+ Create New Page</button>
            </div>
            <div class="adm-table-wrap"><table class="adm-table">
                <thead><tr><th>Page &amp; Slug</th><th>Status</th><th>Visibility</th><th>Checklist</th><th>Words / H2</th><th>Updated</th><th style="text-align:right;">Actions</th></tr></thead>
                <tbody>${list.length ? list.map(p => {
                    const stCls = p.status === 'published' ? 'pill-green' : (p.status === 'scheduled' ? 'pill-indigo' : 'pill-amber');
                    return `<tr>
                        <td><strong>${esc(p.nav_label)}</strong> ${p.is_core ? '<span class="pill pill-slate">Core</span>' : '<span class="pill pill-indigo">Custom</span>'}<div style="font-size:12px;color:#6B7280;"><code>${esc(p.url_path)}</code></div></td>
                        <td><span class="pill ${stCls}">${esc(p.status)}</span></td>
                        <td>${esc(p.visibility)}</td>
                        <td>${scorePill(p.audit?.score ?? 0)}</td>
                        <td>${p.audit?.word_count || 0}w / ${p.audit?.h2_count || 0} H2</td>
                        <td style="font-size:12px;color:#6B7280;">${esc((p.updated_at || '').slice(0, 10))}</td>
                        <td style="text-align:right;white-space:nowrap;">
                            <button type="button" class="adm-btn adm-btn-sm adm-btn-primary" onclick="ADM.navigate('page-editor',{slug:'${esc(p.slug)}'})">Edit</button>
                            <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('page-seo',{slug:'${esc(p.slug)}'})">SEO</button>
                            <button type="button" class="adm-btn adm-btn-sm pg-dup" data-slug="${esc(p.slug)}">Duplicate</button>
                            <a href="${esc(p.url_path || '/' + p.file_path)}" target="_blank" class="adm-btn adm-btn-sm">View ↗</a>
                            ${!p.is_core && can('cms.delete') ? `<button type="button" class="adm-btn adm-btn-sm adm-btn-danger pg-del" data-slug="${esc(p.slug)}">Delete</button>` : ''}
                        </td>
                    </tr>`;
                }).join('') : '<tr><td colspan="7"><div class="empty-box">No pages match filter.</div></td></tr>'}</tbody>
            </table></div>
        `;
        root.querySelector('#pgSearchIn').oninput = e => { STATE.pageSearch = e.target.value; renderPagesList(root, landingOnly); };
        root.querySelector('#pgFilterSel').onchange = e => { STATE.pageFilter = e.target.value; renderPagesList(root, landingOnly); };
        root.querySelectorAll('.pg-dup').forEach(b => b.onclick = async () => {
            const res = await api('/api/admin/pages', 'POST', { action: 'duplicate_page', slug: b.dataset.slug });
            if (res.success) { toast(res.message); await reloadBootstrap(); navigate('page-editor', { slug: res.slug }); } else toast(res.message || 'Error', 'error');
        });
        root.querySelectorAll('.pg-del').forEach(b => b.onclick = async () => {
            if (!(await confirmDialog('Delete Page', `Permanently delete '/${b.dataset.slug}'?`, 'Delete'))) return;
            const res = await api('/api/admin/pages', 'POST', { action: 'delete_page', slug: b.dataset.slug });
            if (res.success) { toast(res.message); await reloadBootstrap(); } else toast(res.message || 'Error', 'error');
        });
    }

    // PAGE EDITOR + LIVE PREVIEW + REVISIONS
    function renderPageEditor(root) {
        const page = STATE.pages.find(p => p.slug === STATE.selectedSlug) || STATE.pages[0];
        if (!page) { root.innerHTML = '<div class="empty-box">No pages available.</div>'; return; }
        STATE.selectedSlug = page.slug;
        const draft = JSON.parse(JSON.stringify(page));
        const c = draft.content;
        const secs = draft.sections || [];
        let previewOpen = false, previewWidth = '100%';

        function renderBody() {
            STATE.richSyncs = [];
            root.innerHTML = `
                <div class="adm-card" style="padding:14px 18px;">
                    <div class="adm-toolbar" style="margin-bottom:0;">
                        <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
                            <select id="pePageSelect" class="adm-select" style="width:240px;font-weight:700;">
                                ${STATE.pages.map(p => `<option value="${esc(p.slug)}" ${p.slug === draft.slug ? 'selected' : ''}>${esc(p.nav_label)} (${esc(p.url_path)})</option>`).join('')}
                            </select>
                            <select id="peStatusSel" class="adm-select" style="width:135px;" ${!can('cms.publish') ? 'disabled' : ''}>
                                <option value="published" ${draft.status === 'published' ? 'selected' : ''}>Published</option>
                                <option value="draft" ${draft.status === 'draft' ? 'selected' : ''}>Draft</option>
                                <option value="scheduled" ${draft.status === 'scheduled' ? 'selected' : ''}>Scheduled</option>
                            </select>
                            <select id="peVisSel" class="adm-select" style="width:115px;">
                                <option value="public" ${draft.visibility === 'public' ? 'selected' : ''}>Public</option>
                                <option value="private" ${draft.visibility === 'private' ? 'selected' : ''}>Private</option>
                            </select>
                            <input type="text" id="peSchedInput" class="adm-input" style="width:185px;${draft.status === 'scheduled' ? '' : 'display:none;'}" placeholder="YYYY-MM-DDTHH:MM:SSZ" value="${esc(draft.scheduled_for || '')}">
                        </div>
                        <div style="display:flex;gap:8px;flex-wrap:wrap;">
                            <button type="button" class="adm-btn adm-btn-sm" id="peTogglePreviewBtn">${previewOpen ? 'Hide Preview' : 'Preview (Desktop/Mobile)'}</button>
                            <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('page-seo',{slug:'${esc(draft.slug)}'})">Page SEO</button>
                            <button type="button" class="adm-btn adm-btn-sm" id="peSaveDraftBtn">Save Draft</button>
                            <button type="button" class="adm-btn adm-btn-primary adm-btn-sm" id="pePublishBtn" ${!can('cms.edit') ? 'disabled' : ''}>Save &amp; Publish</button>
                        </div>
                    </div>
                </div>

                <div id="pePreviewCard" class="adm-card" style="${previewOpen ? '' : 'display:none;'}">
                    <div class="adm-card-hdr" style="margin-bottom:10px;">
                        <span class="adm-card-title">Viewport Preview</span>
                        <div class="adm-tabs">
                            <button type="button" class="adm-tab vp-btn ${previewWidth === '100%' ? 'active' : ''}" data-w="100%">Desktop</button>
                            <button type="button" class="adm-tab vp-btn ${previewWidth === '768px' ? 'active' : ''}" data-w="768px">Tablet (768px)</button>
                            <button type="button" class="adm-tab vp-btn ${previewWidth === '390px' ? 'active' : ''}" data-w="390px">Mobile (390px)</button>
                        </div>
                    </div>
                    <div class="preview-stage"><iframe id="peIframe" class="preview-frame" style="width:${previewWidth};" src="/api/admin/pages/preview?slug=${encodeURIComponent(draft.slug)}&_=${Date.now()}"></iframe></div>
                </div>

                <div id="peSlotsHost"></div>

                <div class="adm-card">
                    <div class="adm-card-hdr"><span class="adm-card-title">Revision History (${(draft.revisions || []).length})</span></div>
                    ${(draft.revisions || []).length ? `<div class="adm-table-wrap"><table class="adm-table" style="min-width:500px;">
                        <thead><tr><th>Version</th><th>Summary</th><th>Author</th><th>Date</th><th style="text-align:right;">Restore</th></tr></thead>
                        <tbody>${draft.revisions.map(rv => `<tr><td><strong>v${rv.version_num}</strong></td><td>${esc(rv.summary)}</td><td>${esc(rv.created_by)}</td><td>${esc((rv.created_at || '').replace('T', ' ').slice(0, 16))}</td><td style="text-align:right;"><button type="button" class="adm-btn adm-btn-sm pe-restore" data-rev="${rv.id}">Restore</button></td></tr>`).join('')}</tbody>
                    </table></div>` : '<div class="empty-box">No revisions yet.</div>'}
                </div>
            `;

            const host = document.getElementById('peSlotsHost');
            const heroCard = document.createElement('div');
            heroCard.className = 'adm-card';
            heroCard.innerHTML = `
                <div class="adm-card-hdr"><span class="adm-card-title">Page Header, H1 Headline &amp; Slug</span></div>
                <div class="adm-grid-3">
                    <div class="adm-field"><label>Navigation Label</label><input type="text" class="adm-input" id="fNavLbl" value="${esc(draft.nav_label || '')}"></div>
                    <div class="adm-field"><label>URL Slug ${draft.is_core ? '(Core Locked)' : '(Editable)'}</label><input type="text" class="adm-input" id="fSlug" value="${esc(draft.slug)}" ${draft.is_core ? 'disabled' : ''}></div>
                    <div class="adm-field"><label>Hero / Tag Pill</label><input type="text" class="adm-input" id="fPill" value="${esc(c.hero_pill || '')}"></div>
                </div>
                <div class="adm-field">
                    <label><span>Main H1 Heading</span><button type="button" class="adm-btn adm-btn-sm" id="fH1PurpleBtn">Wrap Selection in Purple</button></label>
                    <input type="text" class="adm-input" id="fH1" value="${esc(c.h1 || '')}">
                </div>
                <div class="adm-field" style="margin-bottom:${('input_placeholder' in c) ? '14px' : '0'};"><label>Subtitle / Date Line</label><textarea class="adm-textarea" rows="2" id="fSub">${esc(c.subtitle || '')}</textarea></div>
                ${('input_placeholder' in c || 'cta_button_text' in c) ? `<div class="adm-grid-2">
                    <div class="adm-field" style="margin-bottom:0;"><label>Tool Input Placeholder</label><input type="text" class="adm-input" id="fPh" value="${esc(c.input_placeholder || '')}"></div>
                    <div class="adm-field" style="margin-bottom:0;"><label>Primary CTA Button Label</label><input type="text" class="adm-input" id="fCta" value="${esc(c.cta_button_text || '')}"></div>
                </div>` : ''}
            `;
            host.appendChild(heroCard);
            heroCard.querySelector('#fNavLbl').oninput = e => { draft.nav_label = e.target.value; markDirty(); };
            heroCard.querySelector('#fPill').oninput = e => { c.hero_pill = e.target.value; markDirty(); };
            heroCard.querySelector('#fH1').oninput = e => { c.h1 = e.target.value; markDirty(); };
            heroCard.querySelector('#fSub').oninput = e => { c.subtitle = e.target.value; markDirty(); };
            if (heroCard.querySelector('#fSlug') && !draft.is_core) heroCard.querySelector('#fSlug').oninput = e => { draft._new_slug = e.target.value; markDirty(); };
            if (heroCard.querySelector('#fPh')) heroCard.querySelector('#fPh').oninput = e => { c.input_placeholder = e.target.value; markDirty(); };
            if (heroCard.querySelector('#fCta')) heroCard.querySelector('#fCta').oninput = e => { c.cta_button_text = e.target.value; markDirty(); };
            heroCard.querySelector('#fH1PurpleBtn').onclick = () => {
                const inp = heroCard.querySelector('#fH1'), a = inp.selectionStart, b = inp.selectionEnd;
                if (b > a) { inp.value = inp.value.slice(0, a) + `<span class="brand-purple-text">${inp.value.slice(a, b)}</span>` + inp.value.slice(b); c.h1 = inp.value; markDirty(); }
                else toast('Select words inside the H1 input box first.', 'error');
            };

            if (c.whatis) {
                const wc = document.createElement('div'); wc.className = 'adm-card';
                wc.innerHTML = `<div class="adm-card-hdr"><span class="adm-card-title">"What Is..." Explanatory Section</span></div>
                    <div class="adm-grid-2"><div class="adm-field"><label>Badge Pill</label><input type="text" class="adm-input wi-p" value="${esc(c.whatis.pill || '')}"></div>
                    <div class="adm-field"><label>H2 Heading</label><input type="text" class="adm-input wi-h" value="${esc(c.whatis.heading || '')}"></div></div>`;
                wc.querySelector('.wi-p').oninput = e => { c.whatis.pill = e.target.value; markDirty(); };
                wc.querySelector('.wi-h').oninput = e => { c.whatis.heading = e.target.value; markDirty(); };
                wc.appendChild(createRichEditor(c.whatis.body_html || '', v => { c.whatis.body_html = v; }));
                host.appendChild(wc);
            }
            if (c.features) {
                const fc = document.createElement('div'); fc.className = 'adm-card';
                fc.innerHTML = `<div class="adm-card-hdr"><span class="adm-card-title">Features Checklist</span><button type="button" class="adm-btn adm-btn-sm" id="addFtItem">+ Add Feature</button></div>
                    <div class="adm-field"><label>H2 Heading</label><input type="text" class="adm-input ft-h" value="${esc(c.features.heading || '')}"></div>
                    <div class="adm-field"><label>Lead Text</label><input type="text" class="adm-input ft-l" value="${esc(c.features.lead || '')}"></div><div id="ftItemsBox"></div>`;
                fc.querySelector('.ft-h').oninput = e => { c.features.heading = e.target.value; markDirty(); };
                fc.querySelector('.ft-l').oninput = e => { c.features.lead = e.target.value; markDirty(); };
                const box = fc.querySelector('#ftItemsBox');
                (c.features.items || []).forEach((it, idx) => {
                    const r = document.createElement('div'); r.className = 'rep-box';
                    r.innerHTML = `<div style="display:flex;gap:8px;"><input type="text" class="adm-input t" style="width:200px;" value="${esc(it.title)}"><input type="text" class="adm-input d" value="${esc(it.text)}"><button type="button" class="adm-btn adm-btn-sm adm-btn-danger rm">✕</button></div>`;
                    r.querySelector('.t').oninput = e => { it.title = e.target.value; markDirty(); };
                    r.querySelector('.d').oninput = e => { it.text = e.target.value; markDirty(); };
                    r.querySelector('.rm').onclick = () => { flushRichSyncs(); c.features.items.splice(idx, 1); renderBody(); markDirty(); };
                    box.appendChild(r);
                });
                fc.querySelector('#addFtItem').onclick = () => { flushRichSyncs(); c.features.items.push({ title: 'New Feature.', text: 'Describe benefit...' }); renderBody(); markDirty(); };
                host.appendChild(fc);
            }
            if (c.contact) {
                const cc = document.createElement('div'); cc.className = 'adm-card';
                cc.innerHTML = `<div class="adm-card-hdr"><span class="adm-card-title">Contact Info</span></div>
                    <div class="adm-grid-2">
                        <div class="adm-field"><label>Info H2</label><input type="text" class="adm-input c-ih" value="${esc(c.contact.info_heading || '')}"></div>
                        <div class="adm-field"><label>Form H2</label><input type="text" class="adm-input c-fh" value="${esc(c.contact.form_heading || '')}"></div>
                        <div class="adm-field"><label>Support Email</label><input type="text" class="adm-input c-em" value="${esc(c.contact.email || '')}"></div>
                        <div class="adm-field"><label>Response Time</label><input type="text" class="adm-input c-rt" value="${esc(c.contact.response_time || '')}"></div>
                    </div><div class="adm-field" style="margin-bottom:0;"><label>Intro Paragraph</label><textarea class="adm-textarea c-tx" rows="2">${esc(c.contact.info_text || '')}</textarea></div>`;
                cc.querySelector('.c-ih').oninput = e => { c.contact.info_heading = e.target.value; markDirty(); };
                cc.querySelector('.c-fh').oninput = e => { c.contact.form_heading = e.target.value; markDirty(); };
                cc.querySelector('.c-em').oninput = e => { c.contact.email = e.target.value; markDirty(); };
                cc.querySelector('.c-rt').oninput = e => { c.contact.response_time = e.target.value; markDirty(); };
                cc.querySelector('.c-tx').oninput = e => { c.contact.info_text = e.target.value; markDirty(); };
                host.appendChild(cc);
            }

            const secCard = document.createElement('div'); secCard.className = 'adm-card';
            secCard.innerHTML = `<div class="adm-card-hdr"><span class="adm-card-title">Editable Content Sections (${secs.length})</span>
                <div style="display:flex;gap:8px;">
                    ${draft.template === 'legal' || draft.template === 'custom' ? '<button type="button" class="adm-btn adm-btn-sm" id="addLegalSecBtn">+ Add Section</button>' : ''}
                    <button type="button" class="adm-btn adm-btn-sm" id="addCustomSecBtn">+ Add SEO Guide Block</button>
                </div></div><div id="secRepList"></div>`;
            const sbox = secCard.querySelector('#secRepList');
            if (!secs.length) sbox.innerHTML = '<div class="empty-box">No extra sections yet. Click "+ Add SEO Guide Block" to add H2/H3 copy.</div>';
            secs.forEach((sec, idx) => {
                const r = document.createElement('div'); r.className = 'rep-box';
                r.innerHTML = `<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px;">
                    <select class="adm-select s-tag" style="width:82px;"><option value="h2" ${sec.heading_tag !== 'h3' ? 'selected' : ''}>H2</option><option value="h3" ${sec.heading_tag === 'h3' ? 'selected' : ''}>H3</option></select>
                    <input type="text" class="adm-input s-hd" style="flex:1;min-width:180px;" value="${esc(sec.heading || '')}" placeholder="Section Heading">
                    <label style="font-size:12px;"><input type="checkbox" class="s-vis" ${sec.is_visible ? 'checked' : ''}> Visible</label>
                    <button type="button" class="adm-btn adm-btn-sm s-up">↑</button><button type="button" class="adm-btn adm-btn-sm s-dn">↓</button>
                    <button type="button" class="adm-btn adm-btn-sm s-dup">Copy</button><button type="button" class="adm-btn adm-btn-sm adm-btn-danger s-rm">✕</button>
                </div>`;
                r.querySelector('.s-tag').onchange = e => { sec.heading_tag = e.target.value; markDirty(); };
                r.querySelector('.s-hd').oninput = e => { sec.heading = e.target.value; markDirty(); };
                r.querySelector('.s-vis').onchange = e => { sec.is_visible = e.target.checked ? 1 : 0; markDirty(); };
                r.querySelector('.s-up').onclick = () => { if (!idx) return; flushRichSyncs(); [secs[idx - 1], secs[idx]] = [secs[idx], secs[idx - 1]]; renderBody(); markDirty(); };
                r.querySelector('.s-dn').onclick = () => { if (idx === secs.length - 1) return; flushRichSyncs(); [secs[idx + 1], secs[idx]] = [secs[idx], secs[idx + 1]]; renderBody(); markDirty(); };
                r.querySelector('.s-dup').onclick = () => { flushRichSyncs(); secs.splice(idx + 1, 0, { ...sec, section_key: `sec_${Date.now()}` }); renderBody(); markDirty(); };
                r.querySelector('.s-rm').onclick = async () => { if (!(await confirmDialog('Remove Section', `Remove "${sec.heading || 'Untitled'}"?`, 'Remove'))) return; flushRichSyncs(); secs.splice(idx, 1); renderBody(); markDirty(); };
                r.appendChild(createRichEditor(sec.body_html || '', v => { sec.body_html = v; }));
                sbox.appendChild(r);
            });
            if (secCard.querySelector('#addLegalSecBtn')) secCard.querySelector('#addLegalSecBtn').onclick = () => { flushRichSyncs(); secs.push({ section_type: 'legal_section', heading_tag: 'h2', heading: `${secs.length + 1}. New Clause`, body_html: '<p>Details...</p>', is_visible: 1 }); renderBody(); markDirty(); };
            secCard.querySelector('#addCustomSecBtn').onclick = () => { flushRichSyncs(); secs.push({ section_type: 'custom_seo_block', tag_pill: 'Guide', heading_tag: 'h2', heading: 'New SEO Guide Heading', body_html: '<p>Helpful guide content...</p>', is_visible: 1 }); renderBody(); markDirty(); };
            host.appendChild(secCard);

            document.getElementById('pePageSelect').onchange = e => navigate('page-editor', { slug: e.target.value });
            document.getElementById('peStatusSel').onchange = e => { draft.status = e.target.value; document.getElementById('peSchedInput').style.display = draft.status === 'scheduled' ? 'block' : 'none'; markDirty(); };
            document.getElementById('peVisSel').onchange = e => { draft.visibility = e.target.value; markDirty(); };
            document.getElementById('peSchedInput').oninput = e => { draft.scheduled_for = e.target.value; markDirty(); };
            document.getElementById('peTogglePreviewBtn').onclick = () => { previewOpen = !previewOpen; renderBody(); };
            root.querySelectorAll('.vp-btn').forEach(b => b.onclick = () => { previewWidth = b.dataset.w; root.querySelectorAll('.vp-btn').forEach(x => x.classList.remove('active')); b.classList.add('active'); document.getElementById('peIframe').style.width = previewWidth; });
            const doSave = async (forceStatus = null) => {
                flushRichSyncs();
                const res = await api('/api/admin/pages', 'POST', { action: 'save_page', slug: draft.slug, new_slug: draft._new_slug || draft.slug, auto_redirect: !!draft._new_slug, nav_label: draft.nav_label, status: forceStatus || draft.status, visibility: draft.visibility, scheduled_for: draft.scheduled_for, content: c, sections: secs });
                if (res.success) { clearDirty('Saved'); toast(res.message); STATE.selectedSlug = res.slug; await reloadBootstrap(); } else toast(res.message || 'Save error', 'error');
            };
            document.getElementById('peSaveDraftBtn').onclick = () => doSave('draft');
            document.getElementById('pePublishBtn').onclick = () => doSave(null);
            root.querySelectorAll('.pe-restore').forEach(b => b.onclick = async () => {
                if (!(await confirmDialog('Restore Revision', 'Restore this previous version?', 'Restore'))) return;
                const res = await api('/api/admin/pages', 'POST', { action: 'restore_revision', slug: draft.slug, revision_id: Number(b.dataset.rev) });
                if (res.success) { clearDirty(); toast(res.message); await reloadBootstrap(); } else toast(res.message || 'Error', 'error');
            });
        }
        renderBody();
    }

    function renderCreatePage(root) {
        root.innerHTML = `<div class="adm-card" style="max-width:740px;"><div class="adm-card-hdr"><span class="adm-card-title">Create New CMS Page</span></div>
            <form id="cpForm">
                <div class="adm-grid-2">
                    <div class="adm-field"><label>Page Title / Label *</label><input type="text" id="cpLabel" class="adm-input" placeholder="e.g. Instagram Video &amp; Reel Saver" required></div>
                    <div class="adm-field"><label>URL Slug *</label><input type="text" id="cpSlug" class="adm-input" placeholder="instagram-video-saver" required></div>
                    <div class="adm-field"><label>Category</label><select id="cpLegal" class="adm-select"><option value="0">Landing / Guide Page</option><option value="1">Legal Page</option></select></div>
                    <div class="adm-field"><label>Status</label><select id="cpStatus" class="adm-select"><option value="draft">Draft</option><option value="published">Published</option></select></div>
                </div>
                <div class="adm-grid-2">
                    <div class="adm-field"><label>Focus Keyword</label><input type="text" id="cpFk" class="adm-input"></div>
                    <div class="adm-field"><label>Schema Type</label><select id="cpSchema" class="adm-select"><option value="WebPage">WebPage</option><option value="WebApplication">WebApplication</option><option value="Article">Article</option></select></div>
                </div>
                <div class="adm-field"><label>Meta Description</label><textarea id="cpDesc" class="adm-textarea" rows="3"></textarea></div>
                <button type="submit" class="adm-btn adm-btn-primary">Create Page &amp; Edit</button>
            </form></div>`;
        const lbl = document.getElementById('cpLabel'), slg = document.getElementById('cpSlug');
        lbl.oninput = () => { if (!slg.dataset.edited) slg.value = lbl.value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''); };
        slg.oninput = () => slg.dataset.edited = '1';
        document.getElementById('cpForm').onsubmit = async (e) => {
            e.preventDefault();
            const res = await api('/api/admin/pages', 'POST', { action: 'create_page', nav_label: lbl.value.trim(), slug: slg.value.trim(), is_legal: document.getElementById('cpLegal').value === '1', status: document.getElementById('cpStatus').value, focus_keyword: document.getElementById('cpFk').value.trim(), schema_type: document.getElementById('cpSchema').value, description: document.getElementById('cpDesc').value.trim() });
            if (res.success) { toast(res.message); await reloadBootstrap(); navigate('page-editor', { slug: res.slug }); } else toast(res.message || 'Create failed', 'error');
        };
    }

    function renderMenusManager(root) {
        const menus = JSON.parse(JSON.stringify(STATE.menus));
        let selMenuId = menus[0]?.id;
        function draw() {
            const m = menus.find(x => x.id === selMenuId);
            if (!m) { root.innerHTML = '<div class="empty-box">No menus found.</div>'; return; }
            root.innerHTML = `<div class="adm-card"><div class="adm-card-hdr"><div class="adm-tabs">${menus.map(x => `<button type="button" class="adm-tab mn-sel ${x.id === m.id ? 'active' : ''}" data-id="${x.id}">${esc(x.name)}</button>`).join('')}</div>
                <div style="display:flex;gap:8px;"><button type="button" class="adm-btn adm-btn-sm" id="mnAddBtn">+ Add Link</button><button type="button" class="adm-btn adm-btn-primary adm-btn-sm" id="mnSaveBtn">Save Menu</button></div></div><div id="mnItemsList"></div></div>`;
            root.querySelectorAll('.mn-sel').forEach(b => b.onclick = () => { selMenuId = Number(b.dataset.id); draw(); });
            const box = document.getElementById('mnItemsList');
            m.items.forEach((it, idx) => {
                const row = document.createElement('div'); row.className = 'rep-box';
                row.innerHTML = `<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;"><input type="text" class="adm-input m-l" style="width:180px;" value="${esc(it.label)}"><input type="text" class="adm-input m-u" style="flex:1;min-width:180px;" value="${esc(it.url)}"><label style="font-size:12px;"><input type="checkbox" class="m-v" ${it.is_visible ? 'checked' : ''}> Visible</label><label style="font-size:12px;"><input type="checkbox" class="m-t" ${it.open_new_tab ? 'checked' : ''}> New Tab</label><button type="button" class="adm-btn adm-btn-sm m-up">↑</button><button type="button" class="adm-btn adm-btn-sm m-dn">↓</button><button type="button" class="adm-btn adm-btn-sm adm-btn-danger m-rm">✕</button></div>`;
                row.querySelector('.m-l').oninput = e => { it.label = e.target.value; markDirty(); };
                row.querySelector('.m-u').oninput = e => { it.url = e.target.value; markDirty(); };
                row.querySelector('.m-v').onchange = e => { it.is_visible = e.target.checked ? 1 : 0; markDirty(); };
                row.querySelector('.m-t').onchange = e => { it.open_new_tab = e.target.checked ? 1 : 0; markDirty(); };
                row.querySelector('.m-up').onclick = () => { if (!idx) return; [m.items[idx - 1], m.items[idx]] = [m.items[idx], m.items[idx - 1]]; draw(); markDirty(); };
                row.querySelector('.m-dn').onclick = () => { if (idx === m.items.length - 1) return; [m.items[idx + 1], m.items[idx]] = [m.items[idx], m.items[idx + 1]]; draw(); markDirty(); };
                row.querySelector('.m-rm').onclick = () => { m.items.splice(idx, 1); draw(); markDirty(); };
                box.appendChild(row);
            });
            document.getElementById('mnAddBtn').onclick = () => { m.items.push({ label: 'New Link', url: 'index.html', is_visible: 1, open_new_tab: 0 }); draw(); markDirty(); };
            document.getElementById('mnSaveBtn').onclick = async () => {
                const res = await api('/api/admin/menus', 'POST', { menu_id: m.id, items: m.items });
                if (res.success) { clearDirty(); toast(res.message); await reloadBootstrap(); } else toast(res.message || 'Error', 'error');
            };
        }
        draw();
    }

    function renderLegalPagesHub(root) {
        const legals = STATE.pages.filter(p => p.is_legal || ['privacy', 'terms', 'disclaimer', 'cookie-policy', 'about', 'contact'].includes(p.slug));
        root.innerHTML = `<div class="adm-card"><div class="adm-card-hdr"><span class="adm-card-title">Legal &amp; Compliance Pages</span><button type="button" class="adm-btn adm-btn-primary adm-btn-sm" onclick="ADM.navigate('create-page')">+ New Legal Page</button></div>
            <div class="adm-table-wrap"><table class="adm-table"><thead><tr><th>Document</th><th>URL</th><th>Status</th><th>Last Updated</th><th style="text-align:right;">Edit</th></tr></thead>
            <tbody>${legals.map(p => `<tr><td><strong>${esc(p.nav_label)}</strong></td><td><code>${esc(p.url_path)}</code></td><td><span class="pill ${p.status === 'published' ? 'pill-green' : 'pill-amber'}">${esc(p.status)}</span></td><td>${esc((p.updated_at || '').slice(0, 10))}</td>
            <td style="text-align:right;"><button type="button" class="adm-btn adm-btn-sm adm-btn-primary" onclick="ADM.navigate('page-editor',{slug:'${esc(p.slug)}'})">Edit Document</button> <button type="button" class="adm-btn adm-btn-sm" onclick="ADM.navigate('page-seo',{slug:'${esc(p.slug)}'})">SEO</button> <a href="${esc(p.url_path || '/' + p.file_path)}" target="_blank" class="adm-btn adm-btn-sm">View ↗</a></td></tr>`).join('')}</tbody></table></div></div>`;
    }

    // GLOBAL SEARCH, NOTIFICATIONS & TOPBAR EVENTS
    const topSearch = document.getElementById('topGlobalSearch');
    const topDrop = document.getElementById('topSearchDropdown');
    topSearch.addEventListener('input', () => {
        const q = topSearch.value.trim().toLowerCase();
        if (!q) { topDrop.style.display = 'none'; return; }
        const hits = [];
        STATE.pages.forEach(p => { if (p.nav_label.toLowerCase().includes(q) || p.slug.includes(q)) hits.push({ type: 'Page', title: p.nav_label, sub: p.url_path, fn: () => navigate('page-editor', { slug: p.slug }) }); });
        STATE.keywords.forEach(k => { if (k.keyword.toLowerCase().includes(q)) hits.push({ type: 'Keyword', title: k.keyword, sub: k.page_name || '', fn: () => navigate('keywords') }); });
        STATE.blog_posts.forEach(b => { if (b.title.toLowerCase().includes(q)) hits.push({ type: 'Blog', title: b.title, sub: '/blog/' + b.slug, fn: () => navigate('blog-posts') }); });
        NAV_GROUPS.flatMap(g => g.items).forEach(([rt, lb]) => { if (lb.toLowerCase().includes(q)) hits.push({ type: 'Section', title: lb, sub: 'Admin route', fn: () => navigate(rt) }); });
        topDrop.innerHTML = hits.length ? hits.slice(0, 8).map((h, i) => `<button type="button" class="adm-search-opt" data-idx="${i}"><span><strong>${esc(h.title)}</strong> <span style="color:#6B7280;margin-left:6px;">${esc(h.sub)}</span></span><span class="pill pill-slate">${esc(h.type)}</span></button>`).join('') : '<div style="padding:12px;font-size:12.5px;color:#6B7280;">No matching results.</div>';
        topDrop.style.display = 'block';
        topDrop.querySelectorAll('.adm-search-opt').forEach(btn => btn.onclick = () => { topDrop.style.display = 'none'; topSearch.value = ''; hits[Number(btn.dataset.idx)].fn(); });
    });
    document.addEventListener('click', (e) => {
        if (!e.target.closest('.adm-top-search-wrap')) topDrop.style.display = 'none';
        if (!e.target.closest('#topNotifBtn') && !e.target.closest('#topNotifPopover')) document.getElementById('topNotifPopover').style.display = 'none';
    });
    document.getElementById('topNotifBtn').onclick = () => {
        const p = document.getElementById('topNotifPopover');
        p.style.display = p.style.display === 'block' ? 'none' : 'block';
    };
    document.getElementById('topSettingsBtn').onclick = () => navigate('settings-general');

    // AUTH & INIT
    let authMode = 'token';
    function showLogin() { document.getElementById('admAppShell').style.display = 'none'; document.getElementById('admAuthOverlay').style.display = 'flex'; }
    document.getElementById('authModeTabs').addEventListener('click', (e) => {
        const b = e.target.closest('.adm-tab'); if (!b) return;
        authMode = b.dataset.auth;
        document.querySelectorAll('#authModeTabs .adm-tab').forEach(x => x.classList.remove('active')); b.classList.add('active');
        document.getElementById('authTokenWrap').style.display = authMode === 'token' ? 'block' : 'none';
        document.getElementById('authUserWrap').style.display = authMode === 'password' ? 'block' : 'none';
    });
    document.getElementById('admLoginForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        const errEl = document.getElementById('loginErrorMsg'); errEl.style.display = 'none';
        const payload = authMode === 'token' ? { token: document.getElementById('loginTokenInput').value.trim() } : { username: document.getElementById('loginUserInput').value.trim(), password: document.getElementById('loginPassInput').value };
        try {
            const res = await api('/api/admin/auth/login', 'POST', payload);
            if (!res.success) { errEl.textContent = res.message || 'Login failed'; errEl.style.display = 'block'; return; }
            sessionStorage.setItem(STORAGE_KEY, res.token);
            if (res.csrf_token) sessionStorage.setItem(CSRF_KEY, res.csrf_token);
            document.getElementById('admAuthOverlay').style.display = 'none';
            document.getElementById('admAppShell').style.display = 'flex';
            await reloadBootstrap();
        } catch (err) { errEl.textContent = err.message || 'Authentication error'; errEl.style.display = 'block'; }
    });
    document.getElementById('logoutBtn').onclick = async () => {
        try { await api('/api/admin/auth/logout', 'POST', {}); } catch (_) {}
        sessionStorage.removeItem(STORAGE_KEY); sessionStorage.removeItem(CSRF_KEY); localStorage.removeItem(STORAGE_KEY); location.reload();
    };
    document.getElementById('sidebarToggleBtn').onclick = () => {
        if (window.innerWidth <= 960) {
            document.getElementById('admSidebar').classList.toggle('open');
        } else {
            document.getElementById('admAppShell').classList.toggle('sidebar-collapsed');
        }
    };
    document.getElementById('topSyncAllBtn').onclick = async () => {
        const res = await api('/api/admin/pages', 'POST', { action: 'rebuild_all' });
        if (res.success) { toast(res.message); await reloadBootstrap(); } else toast(res.message || 'Sync error', 'error');
    };

    (async () => {
        if (!getToken()) { showLogin(); return; }
        document.getElementById('admAuthOverlay').style.display = 'none';
        document.getElementById('admAppShell').style.display = 'flex';
        try { await reloadBootstrap(); } catch (_) { showLogin(); }
    })();
})();
