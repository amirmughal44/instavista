/**
 * INSTAVISTA — Frontend Controller, Motion Choreography & Crash-Proof Tool Engine
 * Handles staged vector logo splash, navigation dropdowns, GPU scroll reveals, sliding
 * segmented tabs, interactive 9:19.3 device showcase, extraction cards, Lightbox & feedback.
 */

if ('IntersectionObserver' in window && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    document.documentElement.classList.add('js-anim');
}

document.addEventListener('DOMContentLoaded', () => {
    // 1. INSTAVISTA PIECE-BY-PIECE STAGED VECTOR SPLASH SCREEN
    const splashScreen = document.getElementById('splashScreen');
    if (splashScreen) {
        const noSplash = document.documentElement.classList.contains('iv-no-splash')
            || window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (noSplash) {
            splashScreen.style.display = 'none';
            document.body.classList.remove('splash-active');
        } else {
            document.body.classList.add('splash-active');
            let dismissed = false;
            const dismissSplash = () => {
                if (dismissed) return;
                dismissed = true;
                splashScreen.classList.add('fade-out');
                document.body.classList.remove('splash-active');
                setTimeout(() => { splashScreen.style.display = 'none'; }, 380);
            };
            const mainTimer = setTimeout(dismissSplash, 1780);
            splashScreen.addEventListener('click', () => {
                clearTimeout(mainTimer);
                dismissSplash();
            });
            document.addEventListener('keydown', function onSplashEsc(e) {
                if (e.key === 'Escape' && !dismissed) {
                    clearTimeout(mainTimer);
                    dismissSplash();
                    document.removeEventListener('keydown', onSplashEsc);
                }
            });
        }
    }

    // Mark internal page navigations so returning to Home via header/footer links skips splash
    document.addEventListener('click', (e) => {
        const a = e.target.closest('a[href]');
        if (!a) return;
        const href = a.getAttribute('href') || '';
        if (href && !href.startsWith('#') && !href.startsWith('http') && !href.startsWith('mailto:')) {
            try { sessionStorage.setItem('iv_skip_once', String(Date.now())); } catch (_) { }
        }
    });

    // 2. PROGRESSIVE SCROLL REVEAL CHOREOGRAPHY
    const revealEls = document.querySelectorAll('[data-reveal]');
    if (revealEls.length > 0 && 'IntersectionObserver' in window && document.documentElement.classList.contains('js-anim')) {
        const io = new IntersectionObserver((entries, obs) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add('is-visible');
                    obs.unobserve(entry.target);
                }
            });
        }, { threshold: 0.08, rootMargin: '0px 0px -24px 0px' });
        revealEls.forEach(el => io.observe(el));
    } else {
        revealEls.forEach(el => el.classList.add('is-visible'));
    }

    // Ensure FAQ answers always have inner overflow wrapper for smooth grid animation
    document.querySelectorAll('.faq-answer').forEach(ans => {
        if (!ans.querySelector('.faq-answer-inner')) {
            const inner = document.createElement('div');
            inner.className = 'faq-answer-inner';
            while (ans.firstChild) inner.appendChild(ans.firstChild);
            ans.appendChild(inner);
        }
    });

    // 3. STICKY HEADER ELEVATION, DESKTOP TOOLS DROPDOWN & MOBILE SHEET
    const siteHeader = document.querySelector('.site-header');
    if (siteHeader) {
        const handleHeaderScroll = () => {
            siteHeader.classList.toggle('header-scrolled', window.scrollY > 10);
        };
        window.addEventListener('scroll', handleHeaderScroll, { passive: true });
        handleHeaderScroll();
    }

    document.querySelectorAll('.nav-item-dropdown').forEach(dd => {
        const trigger = dd.querySelector('.nav-dropdown-trigger');
        if (!trigger) return;
        trigger.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
            const isOpen = dd.classList.toggle('open');
            trigger.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
        });
        document.addEventListener('click', (e) => {
            if (!dd.contains(e.target)) {
                dd.classList.remove('open');
                trigger.setAttribute('aria-expanded', 'false');
            }
        });
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && dd.classList.contains('open')) {
                dd.classList.remove('open');
                trigger.setAttribute('aria-expanded', 'false');
                trigger.focus();
            }
        });
    });

    const mobileMenuBtn = document.getElementById('mobileMenuBtn');
    const mobileDrawer = document.getElementById('mobileDrawer');
    const drawerBackdrop = document.getElementById('drawerBackdrop');

    function closeMobileMenu() {
        if (!mobileDrawer) return;
        mobileDrawer.classList.remove('active');
        if (mobileMenuBtn) {
            mobileMenuBtn.classList.remove('active');
            mobileMenuBtn.setAttribute('aria-expanded', 'false');
        }
        if (drawerBackdrop) drawerBackdrop.classList.remove('active');
        document.body.classList.remove('menu-open');
    }

    function openMobileMenu() {
        if (!mobileDrawer) return;
        mobileDrawer.classList.add('active');
        if (mobileMenuBtn) {
            mobileMenuBtn.classList.add('active');
            mobileMenuBtn.setAttribute('aria-expanded', 'true');
        }
        if (drawerBackdrop) drawerBackdrop.classList.add('active');
        document.body.classList.add('menu-open');
    }

    if (mobileMenuBtn && mobileDrawer) {
        mobileMenuBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            if (mobileDrawer.classList.contains('active')) closeMobileMenu();
            else openMobileMenu();
        });
        mobileDrawer.querySelectorAll('a').forEach(a => a.addEventListener('click', closeMobileMenu));
        document.addEventListener('click', (e) => {
            if (mobileDrawer.classList.contains('active') && !mobileDrawer.contains(e.target) && !mobileMenuBtn.contains(e.target)) {
                closeMobileMenu();
            }
        });
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && mobileDrawer.classList.contains('active')) {
                closeMobileMenu();
                mobileMenuBtn.focus();
            }
        });
        window.addEventListener('resize', () => {
            if (window.innerWidth > 1024 && mobileDrawer.classList.contains('active')) closeMobileMenu();
        }, { passive: true });
    }
    if (drawerBackdrop) drawerBackdrop.addEventListener('click', closeMobileMenu);

    // 4. INTERACTIVE 9:19.3 DEVICE FRAME PREVIEW CONTROLLER
    const deviceModes = {
        reel: {
            badge: '1080P · MP4',
            stageMeta: 'Reels Stream • 0:24',
            specRes: '1080 × 1920',
            specFmt: 'MP4 AUDIO',
            handle: '@studio_motion',
            caption: 'Raw uncompressed MP4 stream • Zero watermark',
            monogram: 'SM',
            ctaText: 'Try Reels Downloader',
            progress: '62%',
            sampleUrl: 'https://www.instagram.com/reel/',
            modeTarget: 'video'
        },
        story: {
            badge: 'ANONYMOUS',
            stageMeta: '24h Story Frame • Silent',
            specRes: '1080 × 1920',
            specFmt: 'NO RECEIPT',
            handle: '@atelier_arch',
            caption: 'Server-relayed 24h frame • Zero seen receipt',
            monogram: 'AA',
            ctaText: 'Try Story Viewer',
            progress: '38%',
            sampleUrl: '@cristiano',
            modeTarget: 'story'
        },
        profile: {
            badge: '1080PX DP',
            stageMeta: 'Profile Feed • Public',
            specRes: '1080 × 1080',
            specFmt: 'ORIG JPEG',
            handle: '@minimal_notes',
            caption: 'Posts, active stories & master profile photo',
            monogram: 'MN',
            ctaText: 'Try Profile Inspector',
            progress: '84%',
            sampleUrl: '@natgeo',
            modeTarget: 'profile'
        }
    };

    document.querySelectorAll('.device-frame').forEach(frame => {
        const modeBtns = frame.querySelectorAll('.device-mode-btn');
        const sceneEls = frame.querySelectorAll('.device-scene');
        const badgeEl = frame.querySelector('.device-badge-hd');
        const stageMetaEl = frame.querySelector('.device-stage-meta');
        const specResEl = frame.querySelector('.device-specs-strip span:first-child');
        const specFmtEl = frame.querySelector('.device-specs-strip span:last-child');
        const progressEl = frame.querySelector('.device-progress-fill');
        const handleEl = frame.querySelector('.device-creator-handle');
        const capEl = frame.querySelector('.device-creator-caption');
        const monoEl = frame.querySelector('.device-creator-monogram');
        const ctaBtn = frame.querySelector('.device-action-pill');
        const playTrigger = frame.querySelector('.device-stage-play');
        let currentKey = frame.dataset.defaultMode || 'reel';
        let playTimer = null;

        function stopDevicePlayback() {
            if (playTimer) {
                clearInterval(playTimer);
                playTimer = null;
            }
            frame.classList.remove('is-playing');
            if (playTrigger) {
                playTrigger.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><polygon points="6 3 20 12 6 21 6 3"/></svg>';
            }
        }

        function applyDeviceState(key) {
            stopDevicePlayback();
            const cfg = deviceModes[key] || deviceModes.reel;
            currentKey = key;
            frame.dataset.activeMode = key;
            modeBtns.forEach(b => b.classList.toggle('active', b.dataset.devMode === key));
            sceneEls.forEach(s => s.classList.toggle('is-active', s.dataset.scene === key));
            if (badgeEl) badgeEl.textContent = cfg.badge;
            if (stageMetaEl) stageMetaEl.textContent = cfg.stageMeta;
            if (specResEl) specResEl.textContent = cfg.specRes;
            if (specFmtEl) specFmtEl.textContent = cfg.specFmt;
            if (handleEl) handleEl.textContent = cfg.handle;
            if (capEl) capEl.textContent = cfg.caption;
            if (monoEl) monoEl.textContent = cfg.monogram;
            if (progressEl) progressEl.style.width = cfg.progress;
            if (ctaBtn) {
                const span = ctaBtn.querySelector('span');
                if (span) span.textContent = cfg.ctaText;
                else ctaBtn.textContent = cfg.ctaText;
            }
        }

        modeBtns.forEach(btn => {
            btn.addEventListener('click', () => applyDeviceState(btn.dataset.devMode));
        });
        applyDeviceState(currentKey);

        if (playTrigger && progressEl) {
            playTrigger.addEventListener('click', () => {
                if (playTimer) {
                    stopDevicePlayback();
                    return;
                }
                let pct = 15;
                progressEl.style.width = pct + '%';
                frame.classList.add('is-playing');
                playTrigger.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg>';
                playTimer = setInterval(() => {
                    pct = pct >= 100 ? 10 : pct + 7;
                    progressEl.style.width = pct + '%';
                }, 260);
            });
        }

        if (ctaBtn) {
            ctaBtn.addEventListener('click', () => {
                const cfg = deviceModes[currentKey] || deviceModes.reel;
                const input = document.getElementById('urlInput');
                const tabMatch = document.querySelector(`.tab-btn[data-type="${cfg.modeTarget}"]`);
                if (tabMatch && getComputedStyle(tabMatch.parentElement).display !== 'none') {
                    tabMatch.click();
                }
                if (input) {
                    input.focus();
                    if (!input.value) input.placeholder = `Try e.g. ${cfg.sampleUrl}`;
                    window.scrollTo({ top: 0, behavior: 'smooth' });
                }
            });
        }
    });

    // Quick capability strip anchor jump / mode focus
    document.querySelectorAll('.iv-tool-tile[data-switch-mode]').forEach(tile => {
        tile.addEventListener('click', (e) => {
            const targetMode = tile.dataset.switchMode;
            const tab = document.querySelector(`.tab-btn[data-type="${targetMode}"]`);
            if (tab) {
                e.preventDefault();
                tab.click();
                const input = document.getElementById('urlInput');
                if (input) {
                    input.focus();
                    window.scrollTo({ top: 0, behavior: 'smooth' });
                }
            }
        });
    });

    // 5. CRASH-PROOF SHARED RESULT CONTAINERS & LIGHTBOX HYDRATION
    function ensureToastContainer() {
        let el = document.getElementById('toastContainer');
        if (!el) {
            el = document.createElement('div');
            el.id = 'toastContainer';
            el.className = 'toast-container';
            el.setAttribute('aria-live', 'polite');
            document.body.appendChild(el);
        }
        return el;
    }

    function ensureFeedbackBanner(form) {
        if (!form) return null;
        let banner = document.getElementById('feedbackSuccessBanner');
        if (!banner) {
            banner = document.createElement('div');
            banner.id = 'feedbackSuccessBanner';
            banner.className = 'feedback-success-banner';
            banner.style.display = 'none';
            banner.setAttribute('role', 'alert');
            banner.innerHTML = `
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
                    <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path>
                    <polyline points="22 4 12 14.01 9 11.01"></polyline>
                </svg>
                <span id="feedbackSuccessMsg">Thank you! Your message has been received.</span>
            `;
            form.parentElement.insertBefore(banner, form);
        }
        return banner;
    }

    function ensureHydratedResultTemplates() {
        const mediaCard = document.getElementById('mediaCard');
        if (mediaCard && !mediaCard.querySelector('#posterImg')) {
            mediaCard.className = 'media-card';
            mediaCard.innerHTML = `
                <div class="media-grid">
                    <div class="media-poster-wrap">
                        <img id="posterImg" alt="Instagram Media" class="media-poster-img" referrerpolicy="no-referrer" style="display:none;">
                        <div class="media-quality-badge"><span>1080p Full HD</span></div>
                        <div id="durationBadge" class="media-duration-badge">HD MP4</div>
                    </div>
                    <div class="media-meta">
                        <div class="media-author"><span id="authorText">@creator</span><span class="media-author-badge">Public Media</span></div>
                        <p id="captionText" class="media-caption">Instagram Media</p>
                        <div class="download-actions">
                            <a href="#" id="downloadVideoBtn" class="btn-download-primary" download="instavista_video.mp4">
                                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
                                <span>Download Media (1080p)</span>
                            </a>
                            <div class="action-row">
                                <a href="#" id="downloadAudioBtn" class="btn-action-secondary" download="instavista_audio.mp3"><span>Audio (MP3)</span></a>
                                <button type="button" id="copyLinkBtn" class="btn-action-secondary"><span>Copy Link</span></button>
                            </div>
                            <div class="reset-action"><button type="button" class="btn-reset reset-trigger">Try another link</button></div>
                        </div>
                    </div>
                </div>`;
        }

        const dpCard = document.getElementById('dpCard');
        if (dpCard && !dpCard.querySelector('#dpImg')) {
            dpCard.className = 'media-card dp-card';
            dpCard.innerHTML = `
                <div class="dp-grid">
                    <div class="dp-avatar-wrap">
                        <img id="dpImg" alt="Profile Picture" class="dp-avatar-img" referrerpolicy="no-referrer" style="display:none;">
                        <div class="dp-badge">1080p HD</div>
                    </div>
                    <div class="dp-meta">
                        <div class="media-author"><span id="dpUsernameText">@username</span><span class="media-author-badge">Public Profile</span></div>
                        <p id="dpTitleText" class="media-caption">Full HD Uncompressed Profile Picture</p>
                        <div class="download-actions">
                            <a href="#" id="downloadDpBtn" class="btn-download-primary" download="instavista_dp_1080p.jpg"><span>Download HD Profile Picture (1080p)</span></a>
                            <div class="action-row">
                                <a href="#" id="viewFullDpBtn" class="btn-action-secondary" target="_blank" rel="noopener noreferrer"><span>Open Full HD Image</span></a>
                                <button type="button" id="copyDpLinkBtn" class="btn-action-secondary"><span>Copy Link</span></button>
                            </div>
                            <div class="reset-action"><button type="button" class="btn-reset reset-trigger">Check another profile</button></div>
                        </div>
                    </div>
                </div>`;
        }

        const storyCard = document.getElementById('storyCard');
        if (storyCard && !storyCard.querySelector('#storyItemsContainer')) {
            storyCard.className = 'media-card story-card';
            storyCard.innerHTML = `
                <div class="story-header-wrap">
                    <div class="story-user-meta"><span id="storyUsernameText">@username</span><span id="storyCountBadge" class="media-author-badge">Active Stories</span></div>
                    <button type="button" id="playStoryModalBtn" class="btn-play-story-all"><span>Play in Full Viewer</span></button>
                </div>
                <div class="story-anon-banner"><span>Anonymous Mode: Viewed silently without account login</span></div>
                <div id="storyItemsContainer" class="story-items-grid"></div>
                <div class="reset-action" style="margin-top:20px;"><button type="button" class="btn-reset reset-trigger">Search another story</button></div>`;
        }

        const profileCard = document.getElementById('profileCard');
        if (profileCard && !profileCard.querySelector('#profileAvatarImg')) {
            profileCard.className = 'media-card profile-card';
            profileCard.innerHTML = `
                <div class="profile-grid">
                    <div class="profile-avatar-wrap">
                        <img id="profileAvatarImg" alt="Avatar" class="profile-avatar-img" referrerpolicy="no-referrer" style="display:none;">
                        <div class="profile-avatar-badge">1080p HD</div>
                    </div>
                    <div class="profile-details">
                        <div class="profile-header-line"><h3 id="profileFullName" class="profile-name">Full Name</h3></div>
                        <div class="profile-handle-row"><span id="profileUsername" class="profile-handle">@username</span><span id="profileStatusBadge" class="media-author-badge">Public Account</span></div>
                        <p class="profile-subtext">Public Profile • Zero Login Required</p>
                        <div class="profile-actions-grid">
                            <button type="button" id="profileViewStoriesBtn" class="btn-download-primary"><span>View Stories Anonymously</span></button>
                            <a href="#" id="profileDownloadDpBtn" class="btn-action-secondary" download="profile_dp_1080p.jpg"><span>Download HD DP</span></a>
                            <button type="button" id="profileCopyLinkBtn" class="btn-action-secondary"><span>Copy Profile Link</span></button>
                            <a href="#" id="profileOpenIgBtn" class="btn-action-secondary" target="_blank" rel="noopener noreferrer"><span>Open on Instagram</span></a>
                        </div>
                    </div>
                </div>
                <div class="profile-feed-section">
                    <div class="profile-feed-nav" role="tablist">
                        <button type="button" class="feed-tab-btn active" data-tab="overview"><span>Overview</span></button>
                        <button type="button" class="feed-tab-btn" data-tab="posts"><span>Posts (<span id="profilePostsCount">0</span>)</span></button>
                        <button type="button" class="feed-tab-btn" data-tab="stories"><span>Stories (<span id="profileStoriesCount">0</span>)</span></button>
                        <button type="button" class="feed-tab-btn" data-tab="reels"><span>Reels (<span id="profileReelsCount">0</span>)</span></button>
                    </div>
                    <div id="feedPanel_overview" class="feed-panel active"><div class="feed-empty-state"><p>Anonymous Ghost Browsing Active. Select Stories or HD DP actions above.</p></div></div>
                    <div id="feedPanel_posts" class="feed-panel"><div id="feedPostsContainer" class="feed-media-grid"></div></div>
                    <div id="feedPanel_stories" class="feed-panel"><div id="feedStoriesContainer" class="feed-media-grid"></div></div>
                    <div id="feedPanel_reels" class="feed-panel"><div id="feedReelsContainer" class="feed-media-grid"></div></div>
                </div>
                <div class="reset-action" style="margin-top:20px;"><button type="button" class="btn-reset reset-trigger">Inspect another profile</button></div>`;
        }

        const alertCard = document.getElementById('privateAlertCard');
        if (alertCard && !alertCard.querySelector('#alertMessage')) {
            alertCard.className = 'media-card alert-card';
            alertCard.innerHTML = `
                <div class="alert-box">
                    <h3 id="alertTitle" class="alert-title">Private Instagram Account</h3>
                    <p id="alertMessage" class="alert-desc">This account is private. You can still download their Full HD Profile Picture (DP).</p>
                    <button type="button" id="alertViewDpBtn" class="btn-download-primary" style="margin:16px auto 0;display:inline-flex;padding:10px 20px;"><span>View Full HD DP</span></button>
                </div>`;
        }

        if (!document.getElementById('storyLightboxModal')) {
            const modal = document.createElement('div');
            modal.id = 'storyLightboxModal';
            modal.className = 'story-modal-overlay';
            modal.style.display = 'none';
            modal.setAttribute('aria-hidden', 'true');
            modal.innerHTML = `
                <div class="story-modal-container">
                    <div id="storyProgressBars" class="story-progress-bars"></div>
                    <div class="story-modal-header">
                        <div class="story-creator-info">
                            <img id="storyModalAvatar" src="assets/images/favicon.svg" width="32" height="32" alt="Creator avatar" class="story-modal-avatar">
                            <div class="story-creator-text">
                                <span id="storyModalUser" class="story-modal-username">@username</span>
                                <span id="storyModalIndex" class="story-modal-index">1 / 1 • Anonymous</span>
                            </div>
                        </div>
                        <div class="story-modal-controls">
                            <button type="button" id="storyModalMuteBtn" class="story-icon-btn" title="Toggle Audio" style="display:none;">
                                <svg id="storySoundOnIcon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>
                                <svg id="storySoundOffIcon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="display:none;"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/></svg>
                            </button>
                            <button type="button" id="storyModalCloseBtn" class="story-icon-btn close-btn" title="Close Viewer">×</button>
                        </div>
                    </div>
                    <div class="story-media-stage">
                        <img id="storyModalImg" alt="Story" class="story-modal-media" referrerpolicy="no-referrer" style="display:none;">
                        <video id="storyModalVid" src="" class="story-modal-media" playsinline controls style="display:none;"></video>
                        <button type="button" id="storyPrevBtn" class="story-nav-btn prev" aria-label="Previous story">‹</button>
                        <button type="button" id="storyNextBtn" class="story-nav-btn next" aria-label="Next story">›</button>
                    </div>
                    <div class="story-modal-footer">
                        <a href="#" id="storyModalDownloadBtn" class="btn-story-modal-dl" download="instagram_story"><span>Download Story</span></a>
                    </div>
                </div>`;
            document.body.appendChild(modal);
        }
    }

    // 6. MULTI-MODE EXTRACTION CONTROLLER + SEGMENTED TAB GLIDER
    const urlInput = document.getElementById('urlInput');
    const submitBtn = document.getElementById('submitBtn');
    const pasteBtn = document.getElementById('pasteBtn');
    const clearBtn = document.getElementById('clearBtn');
    const skeletonCard = document.getElementById('skeletonCard');
    const formatTabsWrap = document.querySelector('.format-tabs');
    const formatTabs = document.querySelectorAll('.tab-btn');
    const hashtagPillsBar = document.getElementById('hashtagPillsBar');

    let hideAllCardsFn = null;

    if (urlInput && submitBtn) {
        ensureHydratedResultTemplates();

        const mediaCard = document.getElementById('mediaCard');
        const dpCard = document.getElementById('dpCard');
        const storyCard = document.getElementById('storyCard');
        const profileCard = document.getElementById('profileCard');
        const hashtagCard = document.getElementById('hashtagCard');
        const privateAlertCard = document.getElementById('privateAlertCard');

        const posterImg = document.getElementById('posterImg');
        const authorText = document.getElementById('authorText');
        const captionText = document.getElementById('captionText');
        const downloadVideo = document.getElementById('downloadVideoBtn');
        const downloadAudio = document.getElementById('downloadAudioBtn');
        const copyLinkBtn = document.getElementById('copyLinkBtn');

        const dpImg = document.getElementById('dpImg');
        const dpUsernameText = document.getElementById('dpUsernameText');
        const dpTitleText = document.getElementById('dpTitleText');
        const downloadDpBtn = document.getElementById('downloadDpBtn');
        const viewFullDpBtn = document.getElementById('viewFullDpBtn');
        const copyDpLinkBtn = document.getElementById('copyDpLinkBtn');

        const storyUsernameText = document.getElementById('storyUsernameText');
        const storyCountBadge = document.getElementById('storyCountBadge');
        const storyItemsContainer = document.getElementById('storyItemsContainer');
        const playStoryModalBtn = document.getElementById('playStoryModalBtn');

        const profileAvatarImg = document.getElementById('profileAvatarImg');
        const profileFullName = document.getElementById('profileFullName');
        const profileUsername = document.getElementById('profileUsername');
        const profileStatusBadge = document.getElementById('profileStatusBadge');
        const profileViewStories = document.getElementById('profileViewStoriesBtn');
        const profileDownloadDp = document.getElementById('profileDownloadDpBtn');
        const profileCopyLink = document.getElementById('profileCopyLinkBtn');
        const profileOpenIg = document.getElementById('profileOpenIgBtn');

        const hashtagKeywordTitle = document.getElementById('hashtagKeywordTitle');
        const copyAllHashtagsBtn = document.getElementById('copyAllHashtagsBtn');
        const copyTop10Btn = document.getElementById('copyTop10Btn');
        const topTagsContainer = document.getElementById('topTagsContainer');
        const trendingTagsContainer = document.getElementById('trendingTagsContainer');
        const nicheTagsContainer = document.getElementById('nicheTagsContainer');
        const hashtagCountText = document.getElementById('hashtagCountText');
        const copySelectedBtn = document.getElementById('copySelectedBtn');
        const selCountNum = document.getElementById('selCountNum');

        const alertMessage = document.getElementById('alertMessage');
        const alertViewDpBtn = document.getElementById('alertViewDpBtn');

        const storyModal = document.getElementById('storyLightboxModal');
        const storyProgressBars = document.getElementById('storyProgressBars');
        const storyModalUser = document.getElementById('storyModalUser');
        const storyModalIndex = document.getElementById('storyModalIndex');
        const storyModalCloseBtn = document.getElementById('storyModalCloseBtn');
        const storyModalMuteBtn = document.getElementById('storyModalMuteBtn');
        const storySoundOnIcon = document.getElementById('storySoundOnIcon');
        const storySoundOffIcon = document.getElementById('storySoundOffIcon');
        const storyModalImg = document.getElementById('storyModalImg');
        const storyModalVid = document.getElementById('storyModalVid');
        const storyPrevBtn = document.getElementById('storyPrevBtn');
        const storyNextBtn = document.getElementById('storyNextBtn');
        const storyModalDownloadBtn = document.getElementById('storyModalDownloadBtn');

        // Initial mode from body[data-tool-mode] or active tab (without overwriting CMS copy on initial load)
        const initialTab = document.querySelector('.tab-btn.active');
        let currentMode = document.body.dataset.toolMode || initialTab?.dataset.type || 'video';
        let currentData = null;
        let activeStories = [];
        let currentStoryIdx = 0;
        let selectedHashtags = new Set();

        function hideAllCards() {
            [mediaCard, dpCard, storyCard, profileCard, hashtagCard, privateAlertCard, skeletonCard].forEach(el => {
                if (el) el.style.display = 'none';
            });
        }
        hideAllCardsFn = hideAllCards;

        // Animated Sliding Segmented Glider
        const glider = formatTabsWrap ? formatTabsWrap.querySelector('.tab-glider') : null;
        function syncTabGlider(activeBtn) {
            if (!formatTabsWrap || !glider || !activeBtn || getComputedStyle(formatTabsWrap).display === 'none') return;
            formatTabsWrap.classList.add('has-glider');
            const w = activeBtn.offsetWidth;
            const x = activeBtn.offsetLeft;
            if (w > 0) {
                glider.style.width = `${w}px`;
                glider.style.transform = `translate3d(${x}px, 0, 0)`;
                glider.classList.add('ready');
            }
        }

        if (initialTab) {
            requestAnimationFrame(() => syncTabGlider(initialTab));
            document.fonts?.ready.then(() => syncTabGlider(document.querySelector('.tab-btn.active')));
            window.addEventListener('resize', () => syncTabGlider(document.querySelector('.tab-btn.active')), { passive: true });
        }

        const heroDynamicTitle = document.getElementById('heroDynamicTitle');
        const initialMode = currentMode;
        const initialCmsHero = {
            html: heroDynamicTitle ? heroDynamicTitle.innerHTML : '',
            placeholder: urlInput ? urlInput.placeholder : '',
            cta: submitBtn && submitBtn.querySelector('span') ? submitBtn.querySelector('span').textContent : ''
        };
        formatTabs.forEach(tab => {
            tab.addEventListener('click', () => {
                formatTabs.forEach(t => t.classList.remove('active'));
                tab.classList.add('active');
                currentMode = tab.dataset.type || 'video';
                syncTabGlider(tab);
                hideAllCards();

                if (currentMode === initialMode) {
                    if (hashtagPillsBar) hashtagPillsBar.style.display = currentMode === 'hashtag' ? 'flex' : 'none';
                    if (urlInput && initialCmsHero.placeholder) urlInput.placeholder = initialCmsHero.placeholder;
                    if (submitBtn && submitBtn.querySelector('span') && initialCmsHero.cta) submitBtn.querySelector('span').textContent = initialCmsHero.cta;
                    if (heroDynamicTitle && initialCmsHero.html) heroDynamicTitle.innerHTML = initialCmsHero.html;
                } else if (currentMode === 'story') {
                    if (hashtagPillsBar) hashtagPillsBar.style.display = 'none';
                    urlInput.placeholder = 'Enter Instagram @username (e.g. @cristiano) to view stories...';
                    submitBtn.querySelector('span').textContent = 'View Stories Anonymously';
                    if (heroDynamicTitle) heroDynamicTitle.innerHTML = 'Anonymous <span class="brand-purple-text">Instagram Story</span> Viewer';
                } else if (currentMode === 'post') {
                    if (hashtagPillsBar) hashtagPillsBar.style.display = 'none';
                    urlInput.placeholder = 'Paste Instagram Post URL or enter @username to view posts...';
                    submitBtn.querySelector('span').textContent = 'Download Photo / Post';
                    if (heroDynamicTitle) heroDynamicTitle.innerHTML = 'Download Instagram <span class="brand-purple-text">Photos &amp; Posts</span> in High-Res';
                } else if (currentMode === 'profile') {
                    if (hashtagPillsBar) hashtagPillsBar.style.display = 'none';
                    urlInput.placeholder = 'Enter Instagram @username (e.g. @cristiano) to inspect profile...';
                    submitBtn.querySelector('span').textContent = 'Inspect Instagram Profile';
                    if (heroDynamicTitle) heroDynamicTitle.innerHTML = 'Instagram <span class="brand-purple-text">Profile Inspector</span> &amp; Downloader';
                } else if (currentMode === 'dp') {
                    if (hashtagPillsBar) hashtagPillsBar.style.display = 'none';
                    urlInput.placeholder = 'Enter Instagram @username (e.g. @cristiano) to view 1080p DP...';
                    submitBtn.querySelector('span').textContent = 'View Full HD DP';
                    if (heroDynamicTitle) heroDynamicTitle.innerHTML = 'Instagram <span class="brand-purple-text">Full HD DP</span> Zoomer &amp; Saver';
                } else if (currentMode === 'hashtag') {
                    if (hashtagPillsBar) hashtagPillsBar.style.display = 'flex';
                    urlInput.placeholder = 'Enter keyword or topic for hashtags (e.g. reels, fitness)...';
                    submitBtn.querySelector('span').textContent = 'Generate 30 Hashtags';
                    if (heroDynamicTitle) heroDynamicTitle.innerHTML = 'Instagram <span class="brand-purple-text">Viral AI Hashtag</span> Generator';
                } else {
                    if (hashtagPillsBar) hashtagPillsBar.style.display = 'none';
                    urlInput.placeholder = 'Paste Instagram Reel link or Video URL (e.g. instagram.com/reel/...)...';
                    submitBtn.querySelector('span').textContent = 'Download Instagram Reel';
                    if (heroDynamicTitle) heroDynamicTitle.innerHTML = 'Download Instagram <span class="brand-purple-text">Reels &amp; Videos</span> in 1080p HD';
                }
                urlInput.focus();
            });
        });

        if (hashtagPillsBar) {
            hashtagPillsBar.querySelectorAll('.niche-pill').forEach(pill => {
                pill.addEventListener('click', () => {
                    hashtagPillsBar.querySelectorAll('.niche-pill').forEach(p => p.classList.remove('active'));
                    pill.classList.add('active');
                    urlInput.value = pill.dataset.niche;
                    if (clearBtn) clearBtn.style.display = 'inline-flex';
                    handleExtraction();
                });
            });
        }

        if (clearBtn) {
            urlInput.addEventListener('input', () => {
                clearBtn.style.display = urlInput.value.trim().length > 0 ? 'inline-flex' : 'none';
            });
            clearBtn.addEventListener('click', () => {
                urlInput.value = '';
                clearBtn.style.display = 'none';
                urlInput.focus();
            });
        }

        if (pasteBtn) {
            pasteBtn.addEventListener('click', async () => {
                try {
                    if (navigator.clipboard && navigator.clipboard.readText) {
                        const text = await navigator.clipboard.readText();
                        if (text && text.trim()) {
                            urlInput.value = text.trim();
                            if (clearBtn) clearBtn.style.display = 'inline-flex';
                            showToast('Pasted from clipboard', 'success');
                            handleExtraction();
                        } else {
                            showToast('Clipboard is empty', 'error');
                        }
                    } else {
                        urlInput.focus();
                        showToast('Press Ctrl+V to paste', 'info');
                    }
                } catch (_) {
                    urlInput.focus();
                    showToast('Press Ctrl+V to paste manually', 'info');
                }
            });
        }

        urlInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                handleExtraction();
            }
        });
        submitBtn.addEventListener('click', handleExtraction);

        async function handleExtraction() {
            const rawInput = urlInput.value.trim();
            if (!rawInput) {
                showToast('Please enter an Instagram link, username, or keyword', 'error');
                urlInput.focus();
                return;
            }

            let mode = currentMode;
            if (rawInput.includes('/stories/')) mode = 'story';
            else if (/^https?:\/\/(?:www\.)?instagram\.com\/[A-Za-z0-9._]+\/?(?:\?.*)?$/i.test(rawInput) && !/\/(?:p|reel|reels|tv|stories|explore|accounts)\/?$/i.test(rawInput)) mode = 'profile';
            else if (!rawInput.startsWith('http') && mode === 'video') mode = 'profile';

            submitBtn.disabled = true;
            const originalBtnHtml = submitBtn.innerHTML;
            submitBtn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" style="animation:spin 0.8s linear infinite;"><circle cx="12" cy="12" r="10" stroke-opacity="0.25"/><path d="M12 2a10 10 0 0 1 10 10"/></svg><span>Fetching...</span>`;

            hideAllCards();
            if (skeletonCard) {
                skeletonCard.style.display = 'flex';
                skeletonCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            }

            const cacheKey = `iv_ext_${mode}_${rawInput.toLowerCase()}`;
            try {
                const rawCached = sessionStorage.getItem(cacheKey);
                if (rawCached) {
                    const parsed = JSON.parse(rawCached);
                    const ttl = (mode === 'story' || mode === 'profile') ? 300000 : 1800000;
                    if (parsed && parsed.ts && (Date.now() - parsed.ts < ttl) && parsed.payload && parsed.payload.success) {
                        const res = parsed.payload;
                        currentData = res.data;
                        const rm = res.mode || mode;
                        if (rm === 'hashtag') { renderHashtagCard(res.data); showToast('30 optimized hashtags ready!', 'success'); }
                        else if (rm === 'profile') { renderProfileCard(res.data); showToast(`Profile @${res.data.username.replace('@', '')} loaded`, 'success'); }
                        else if (rm === 'dp') { renderDpCard(res.data); showToast('Full HD Profile Picture ready', 'success'); }
                        else if (rm === 'stories') { renderStoryCard(res.data); showToast(`${res.data.count || 0} active stories loaded`, 'success'); }
                        else { renderMediaCard(res.data); showToast('Media ready for download', 'success'); }
                        if (skeletonCard) skeletonCard.style.display = 'none';
                        submitBtn.disabled = false;
                        submitBtn.innerHTML = originalBtnHtml;
                        return;
                    }
                }
            } catch (_) {}

            try {
                const response = await fetch('api/extract.php', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
                    body: JSON.stringify({ url: rawInput, type: mode })
                });
                const result = await response.json();
                if (result.success && result.data) {
                    try {
                        const skipCache = result.data.stories_rate_limited || (result.data.has_public_story === true && (!result.data.stories || !result.data.stories.length));
                        if (!skipCache) sessionStorage.setItem(cacheKey, JSON.stringify({ ts: Date.now(), payload: result }));
                    } catch (_) {}
                    currentData = result.data;
                    const resultMode = result.mode || mode;
                    if (resultMode === 'hashtag') {
                        renderHashtagCard(result.data);
                        showToast('30 optimized hashtags generated!', 'success');
                    } else if (resultMode === 'profile') {
                        renderProfileCard(result.data);
                        showToast(`Profile @${result.data.username.replace('@', '')} inspected`, 'success');
                    } else if (resultMode === 'dp') {
                        renderDpCard(result.data);
                        showToast('Full HD Profile Picture ready', 'success');
                    } else if (resultMode === 'stories') {
                        renderStoryCard(result.data);
                        showToast(`${result.data.count || 0} active stories loaded`, 'success');
                    } else if (resultMode === 'stories_private') {
                        renderPrivateAlert(result.data);
                    } else if (resultMode === 'stories_empty') {
                        showToast(result.data.message || 'No active stories in the last 24 hours.', 'info');
                    } else {
                        renderMediaCard(result.data);
                        showToast('Media ready for download', 'success');
                    }
                } else {
                    showToast(result.message || 'Unable to retrieve media. Please check the URL or handle.', 'error');
                }
            } catch (_) {
                showToast('Network error. Please try again.', 'error');
            } finally {
                if (skeletonCard) skeletonCard.style.display = 'none';
                submitBtn.disabled = false;
                submitBtn.innerHTML = originalBtnHtml;
            }
        }

        function renderMediaCard(data) {
            if (!mediaCard || !posterImg) return;
            posterImg.referrerPolicy = 'no-referrer';
            const initialThumb = data.thumbnail || data.thumbnail_proxy || data.thumbnail_raw || 'assets/images/favicon.svg';
            posterImg.src = initialThumb;
            posterImg.style.display = 'block';
            posterImg.alt = data.title || 'Instagram Media';
            posterImg.onerror = () => {
                posterImg.src = (data.thumbnail_raw && posterImg.src !== data.thumbnail_raw) ? data.thumbnail_raw : 'assets/images/favicon.svg';
            };
            if (authorText) authorText.textContent = data.author || '@instagram_creator';
            if (captionText) captionText.textContent = data.caption || data.title || 'High quality Instagram media';

            const isPhoto = (data.media_mode === 'photo' || data.type === 'photo');
            const durationBadge = document.getElementById('durationBadge');
            if (durationBadge) durationBadge.textContent = isPhoto ? '1080p Photo' : '1080p MP4';

            if (isPhoto) {
                const photoUrl = data.photo_url || initialThumb;
                const dlPhoto = data.download_stream_url || photoUrl;
                downloadVideo.href = dlPhoto;
                downloadVideo.querySelector('span').textContent = 'Download Photo (1080p Full HD)';
                downloadVideo.setAttribute('download', `${data.id || 'instagram'}_photo_1080p.jpg`);
                downloadVideo.onclick = (e) => { e.preventDefault(); downloadDirectBlob(dlPhoto, photoUrl, `${data.id || 'instagram'}_photo_1080p.jpg`, downloadVideo); };
                if (downloadAudio) downloadAudio.style.display = 'none';
            } else {
                const streamUrl = data.download_stream_url || ('api/download.php?v=' + encodeURIComponent(btoa(data.video_url || '')));
                downloadVideo.href = streamUrl;
                downloadVideo.querySelector('span').textContent = 'Download Video (1080p MP4)';
                downloadVideo.setAttribute('download', 'instavista_instagram_video.mp4');
                downloadVideo.onclick = (e) => { e.preventDefault(); downloadDirectBlob(streamUrl, data.direct_download_url || data.video_url, 'instavista_instagram_video.mp4', downloadVideo); };
                if (downloadAudio) {
                    downloadAudio.style.display = 'inline-flex';
                    downloadAudio.href = streamUrl + '&type=audio';
                    downloadAudio.onclick = (e) => { e.preventDefault(); downloadDirectBlob(streamUrl + '&type=audio', null, 'instavista_audio.mp3', downloadAudio); };
                }
            }
            mediaCard.style.display = 'block';
            mediaCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }

        function renderDpCard(data) {
            if (!dpCard || !dpImg) return;
            dpImg.referrerPolicy = 'no-referrer';
            const dpSrc = data.thumbnail || data.dp_url;
            const dlUrl = data.download_url || dpSrc;
            dpImg.src = dpSrc;
            dpImg.style.display = 'block';
            if (dpUsernameText) dpUsernameText.textContent = data.username || '@user';
            if (dpTitleText) dpTitleText.textContent = data.title || 'Full HD Uncompressed Profile Picture';
            if (downloadDpBtn) {
                downloadDpBtn.href = dlUrl;
                downloadDpBtn.setAttribute('download', `${data.username.replace('@', '') || 'instagram'}_dp_1080p.jpg`);
                downloadDpBtn.onclick = (e) => { e.preventDefault(); downloadDirectBlob(dlUrl, data.dp_url, `${data.username.replace('@', '') || 'instagram'}_dp_1080p.jpg`, downloadDpBtn); };
            }
            if (viewFullDpBtn) viewFullDpBtn.href = data.dp_url || dpSrc;
            if (copyDpLinkBtn) {
                copyDpLinkBtn.onclick = async () => {
                    try { await navigator.clipboard.writeText(data.dp_url || dpSrc); showToast('Full HD image link copied', 'success'); }
                    catch (_) { showToast('Could not copy link', 'error'); }
                };
            }
            dpCard.style.display = 'block';
            dpCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }

        function renderProfileCard(data) {
            if (!profileCard || !profileAvatarImg) return;
            const cleanHandle = (data.username || '@user').replace('@', '');
            const storiesCount = (data.stories || []).length;
            profileAvatarImg.referrerPolicy = 'no-referrer';
            profileAvatarImg.src = data.thumbnail || data.dp_url || 'assets/images/favicon.svg';
            profileAvatarImg.style.display = 'block';

            const avWrap = profileAvatarImg.closest('.profile-avatar-wrap');
            if (avWrap) {
                avWrap.classList.toggle('has-stories', storiesCount > 0 && !data.is_private);
                avWrap.title = storiesCount > 0 ? 'Click to watch active stories anonymously' : '1080p Profile Picture';
                avWrap.onclick = () => {
                    if (storiesCount > 0) {
                        activeStories = data.stories;
                        openStoryLightbox(0, data.username);
                    }
                };
            }

            if (profileFullName) {
                const verIcon = data.is_verified ? ' <svg class="ig-verified-badge" width="17" height="17" viewBox="0 0 24 24" fill="#3B82F6" aria-label="Verified"><circle cx="12" cy="12" r="10"/><path d="M9 12.2l2 2 4.5-4.5" stroke="#fff" stroke-width="2.2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>' : '';
                profileFullName.innerHTML = `${escText(data.full_name || cleanHandle)}${verIcon}`;
            }
            if (profileUsername) profileUsername.textContent = data.username || `@${cleanHandle}`;
            if (profileStatusBadge) {
                profileStatusBadge.textContent = data.is_private ? 'Private Account' : 'Public Account';
                profileStatusBadge.className = 'media-author-badge ' + (data.is_private ? 'is-private' : 'is-public');
            }

            // Inject or update Instagram 3-Stat Bar & Bio cleanly inside .profile-details
            const detailsBox = profileCard.querySelector('.profile-details');
            if (detailsBox) {
                let statsBar = detailsBox.querySelector('.ig-profile-stats');
                if (!statsBar) {
                    statsBar = document.createElement('div');
                    statsBar.className = 'ig-profile-stats';
                    const subEl = detailsBox.querySelector('.profile-subtext');
                    if (subEl) subEl.replaceWith(statsBar);
                    else detailsBox.insertBefore(statsBar, detailsBox.querySelector('.profile-actions-grid'));
                }
                const folDisplay = data.followers_display || (data.is_private ? 'Private' : 'Public');
                const followingDisp = data.following_display || '—';
                const postsDisp = data.posts_display || '—';
                const hasFoll = data.followers_count !== null && data.followers_count !== undefined;
                statsBar.innerHTML = `
                    <div class="ig-stat-cell"><strong>${escText(postsDisp)}</strong><span>Posts</span></div>
                    <div class="ig-stat-cell"><strong>${escText(folDisplay)}</strong><span>${hasFoll ? 'Followers' : 'Visibility'}</span></div>
                    <div class="ig-stat-cell"><strong>${escText(followingDisp)}</strong><span>Following</span></div>
                    <div class="ig-stat-cell ${storiesCount > 0 ? 'has-live' : ''}"><strong>${storiesCount}</strong><span>Stories</span></div>`;

                let bioEl = detailsBox.querySelector('.ig-profile-bio');
                if (data.biography) {
                    if (!bioEl) {
                        bioEl = document.createElement('p');
                        bioEl.className = 'ig-profile-bio';
                        statsBar.insertAdjacentElement('afterend', bioEl);
                    }
                    bioEl.textContent = data.biography;
                } else if (bioEl) {
                    bioEl.remove();
                }
            }

            if (profileDownloadDp) {
                const dpDl = data.dp_url || data.thumbnail || '#';
                profileDownloadDp.href = dpDl;
                profileDownloadDp.setAttribute('download', `${cleanHandle}_dp_1080p.jpg`);
                profileDownloadDp.onclick = (e) => {
                    e.preventDefault();
                    downloadDirectBlob(dpDl, data.direct_dp_url || data.dp_url, `${cleanHandle}_dp_1080p.jpg`, profileDownloadDp);
                };
            }
            if (profileCopyLink) {
                profileCopyLink.onclick = async () => {
                    try { await navigator.clipboard.writeText(`https://www.instagram.com/${cleanHandle}/`); showToast('Profile URL copied', 'success'); }
                    catch (_) { showToast('Could not copy link', 'error'); }
                };
            }
            if (profileOpenIg) profileOpenIg.href = `https://www.instagram.com/${cleanHandle}/`;
            if (profileViewStories) {
                const btnSpan = profileViewStories.querySelector('span');
                if (btnSpan) {
                    if (storiesCount > 0) btnSpan.textContent = `Watch Stories (${storiesCount})`;
                    else if (data.stories_rate_limited) btnSpan.textContent = 'Stories (Cooldown)';
                    else if (data.has_public_story === true) btnSpan.textContent = 'Retry Live Story';
                    else btnSpan.textContent = 'Check Stories';
                }
                profileViewStories.onclick = () => {
                    if (storiesCount > 0) {
                        activeStories = data.stories;
                        openStoryLightbox(0, data.username);
                    } else {
                        const storiesBtn = document.querySelector('.feed-tab-btn[data-tab="stories"]');
                        if (storiesBtn) storiesBtn.click();
                    }
                };
            }
            setupProfileFeedTabs(data);
            profileCard.style.display = 'block';
            profileCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }

        function escText(str) {
            return String(str || '').replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
        }

        function buildInlineAnonExtractor(tabLabel, placeholder, cleanHandle, modeHint) {
            const wrap = document.createElement('div');
            wrap.className = 'feed-empty-state iv-inline-extractor';
            const isHl = tabLabel.toLowerCase().includes('highlight');
            wrap.innerHTML = `
                <h4>${isHl ? `Highlight Albums Require Server Session / API` : `No Public ${escText(tabLabel)} Loaded Yet`}</h4>
                <p>${isHl ? `Instagram blocks highlight-folder listing for logged-out visitors by username alone. Connect an <code>IG_SESSION_COOKIE</code> or <code>RAPIDAPI_KEY</code> on the server to auto-load @${escText(cleanHandle)}'s Highlight bubbles anonymously — or paste a direct Highlight link below if you already have one:` : `@${escText(cleanHandle)} has no unauthenticated ${escText(tabLabel.toLowerCase())} items visible right now. Connect a server session/API for full timeline history, or paste an optional direct link below:`}</p>
                <div class="iv-inline-form">
                    <input type="url" class="iv-inline-input" placeholder="${escText(placeholder)}" autocomplete="off">
                    <button type="button" class="btn-submit iv-inline-btn"><span>Fetch Anonymously</span></button>
                </div>
                <div class="iv-inline-results"></div>`;
            const inp = wrap.querySelector('.iv-inline-input');
            const btn = wrap.querySelector('.iv-inline-btn');
            const resBox = wrap.querySelector('.iv-inline-results');
            btn.onclick = async () => {
                const u = inp.value.trim();
                if (!u) { showToast('Please paste an Instagram link first', 'error'); inp.focus(); return; }
                const orig = btn.innerHTML;
                btn.disabled = true;
                btn.innerHTML = '<span>Fetching...</span>';
                resBox.innerHTML = '';
                try {
                    const r = await fetch('/api/extract', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ url: u, type: modeHint })
                    });
                    const payload = await r.json();
                    if (!payload.success || !payload.data) {
                        resBox.innerHTML = `<p class="iv-inline-err">${escText(payload.message || 'Unable to extract link.')}</p>`;
                        return;
                    }
                    const d = payload.data;
                    if (payload.mode === 'stories' && Array.isArray(d.stories)) {
                        activeStories = d.stories;
                        openStoryLightbox(0, d.username || `@${cleanHandle}`);
                        resBox.innerHTML = `<div class="story-items-grid" style="margin-top:14px;"></div>`;
                        const g = resBox.querySelector('.story-items-grid');
                        d.stories.forEach((st, idx) => {
                            const c = document.createElement('div');
                            c.className = 'story-item-card';
                            const isVid = st.type === 'video';
                            const fname = `instavista_${cleanHandle}_highlight_${idx + 1}.${isVid ? 'mp4' : 'jpg'}`;
                            c.innerHTML = `
                                <div class="story-media-preview">${isVid ? `<video src="${st.preview_proxy || st.url}" controls class="story-preview-video" preload="metadata"></video>` : `<img src="${st.preview_proxy || st.url}" class="story-preview-img" referrerpolicy="no-referrer">`}<div class="story-type-badge">${isVid ? 'Video' : 'Photo'}</div></div>
                                <div class="story-card-actions"><a href="${st.download_url}" class="btn-story-download" download="${fname}"><span>Download ${isVid ? 'MP4' : 'JPG'}</span></a></div>`;
                            c.querySelector('.story-media-preview').onclick = (ev) => { if (ev.target.tagName !== 'VIDEO') openStoryLightbox(idx, d.username || `@${cleanHandle}`); };
                            const dl = c.querySelector('.btn-story-download');
                            dl.onclick = (ev) => { ev.preventDefault(); downloadDirectBlob(st.download_url, st.direct_url || st.url, fname, dl); };
                            g.appendChild(c);
                        });
                    } else {
                        const isVid = d.media_mode === 'video';
                        const fname = `instavista_${cleanHandle}_${d.id || 'media'}.${isVid ? 'mp4' : 'jpg'}`;
                        const dlUrl = d.download_stream_url || d.video_url || d.photo_url;
                        const imgThumb = d.thumbnail || d.photo_url || 'assets/images/favicon.svg';
                        resBox.innerHTML = `
                            <div class="iv-inline-media-row">
                                <img src="${imgThumb}" alt="Extracted media" referrerpolicy="no-referrer">
                                <div style="flex:1;min-width:0;text-align:left;">
                                    <div style="font-weight:700;font-size:13.5px;color:var(--ink-primary);margin-bottom:4px;">${escText(d.author || `@${cleanHandle}`)}</div>
                                    <div style="font-size:12.5px;color:var(--ink-secondary);margin-bottom:10px;line-height:1.45;">${escText((d.caption || d.title || 'Instagram Media').slice(0, 110))}</div>
                                    <button type="button" class="btn-download-primary iv-inl-dl" style="width:auto;padding:8px 14px;"><span>Download 1080p ${isVid ? 'MP4' : 'JPG'}</span></button>
                                </div>
                            </div>`;
                        const dlBtn = resBox.querySelector('.iv-inl-dl');
                        dlBtn.onclick = () => downloadDirectBlob(dlUrl, d.direct_download_url || dlUrl, fname, dlBtn);
                    }
                } catch (_) {
                    resBox.innerHTML = `<p class="iv-inline-err">Network error while extracting link.</p>`;
                } finally {
                    btn.disabled = false;
                    btn.innerHTML = orig;
                }
            };
            return wrap;
        }

        async function extractProfileItemOnDemand(permalink, modeHint, btnEl, handleLabel, fileName, playInModal) {
            if (!permalink) return;
            const orig = btnEl ? btnEl.innerHTML : '';
            if (btnEl) {
                btnEl.disabled = true;
                btnEl.innerHTML = '<span>Loading...</span>';
            }
            try {
                const r = await fetch('/api/extract', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ url: permalink, type: modeHint || 'video' })
                });
                const payload = await r.json();
                if (!payload.success || !payload.data) {
                    showToast(payload.message || 'Could not extract media stream.', 'error');
                    return;
                }
                const d = payload.data;
                const dlUrl = d.download_stream_url || d.video_url || d.photo_url;
                if (playInModal && d.video_url) {
                    const inlineProxy = d.download_stream_url ? `${d.download_stream_url}&inline=1` : d.video_url;
                    activeStories = [{ type: 'video', url: d.video_url, direct_url: d.video_url, preview_proxy: inlineProxy, download_url: d.download_stream_url || d.video_url }];
                    openStoryLightbox(0, `${handleLabel} · Reel`);
                } else if (playInModal && d.photo_url) {
                    activeStories = [{ type: 'image', url: d.photo_url, preview_proxy: d.thumbnail_proxy || d.thumbnail || d.photo_url, download_url: d.download_stream_url || d.photo_url }];
                    openStoryLightbox(0, `${handleLabel} · Post`);
                } else if (dlUrl) {
                    await downloadDirectBlob(dlUrl, d.direct_download_url || d.video_url || d.photo_url || dlUrl, fileName, btnEl);
                }
            } catch (_) {
                showToast('Network error extracting media item.', 'error');
            } finally {
                if (btnEl) {
                    btnEl.disabled = false;
                    btnEl.innerHTML = orig;
                }
            }
        }

        function renderFeedMediaCard(item, idx, cleanHandle, fullHandle, forceAspect) {
            const card = document.createElement('div');
            card.className = 'feed-media-card';
            const isVid = Boolean(item.is_video);
            const fname = `instavista_${cleanHandle}_${isVid ? 'reel' : 'post'}_${idx + 1}.${isVid ? 'mp4' : 'jpg'}`;
            const hasDirectVid = isVid && item.video_url && item.download_url && item.download_url !== '#';
            const hasDirectImg = !isVid && item.download_url && item.download_url !== '#';
            const wrapStyle = `cursor:pointer;${forceAspect ? `aspect-ratio:${forceAspect};` : ''}`;
            const pillLabel = isVid ? (item.duration || 'Reel') : 'Photo';
            const btnLabel = isVid ? (hasDirectVid ? 'Watch Reel' : 'Extract & Play Reel') : (hasDirectImg ? 'View Photo' : 'Extract Photo');
            const statsHtml = isVid
                ? `<span>Views: ${escText(item.views || '-')}</span><span>♥ ${escText(item.likes || '0')}</span>`
                : `<span>♥ ${escText(item.likes || '0')}</span><span>💬 ${escText(item.comments || '0')}</span>`;

            card.innerHTML = `
                <div class="feed-thumb-wrap" style="${wrapStyle}"><img src="${item.thumbnail}" alt="${isVid ? 'Reel' : 'Post'} ${idx + 1}" class="feed-thumb-img" referrerpolicy="no-referrer" onload="this.closest('.feed-thumb-wrap')?.classList.add('is-loaded')" onerror="this.closest('.feed-thumb-wrap')?.classList.add('is-loaded')"><span class="feed-type-pill">${escText(pillLabel)}</span></div>
                <div class="feed-card-info"><p class="feed-caption">${escText(item.caption || `Instagram ${isVid ? 'Reel' : 'Post'} (${item.shortcode || idx + 1})`)}</p><div class="feed-metrics">${statsHtml}</div></div>
                <div class="feed-card-actions">
                    <button type="button" class="btn-feed-play"><span>${btnLabel}</span></button>
                    <a href="${(hasDirectVid || hasDirectImg) ? item.download_url : (item.permalink || '#')}" download="${fname}" class="btn-feed-download" title="Download 1080p">↓</a>
                </div>`;

            const playBtn = card.querySelector('.btn-feed-play');
            const thumbWrap = card.querySelector('.feed-thumb-wrap');
            const dlBtn = card.querySelector('.btn-feed-download');

            if (isVid) {
                if (hasDirectVid) {
                    const playDirect = () => {
                        activeStories = [{ type: 'video', url: item.video_url, direct_url: item.video_url, preview_proxy: `${item.download_url}&inline=1`, download_url: item.download_url }];
                        openStoryLightbox(0, `${fullHandle} · Reel`);
                    };
                    playBtn.onclick = playDirect;
                    thumbWrap.onclick = playDirect;
                    dlBtn.onclick = (e) => { e.preventDefault(); downloadDirectBlob(item.download_url, item.video_url, fname, dlBtn); };
                } else {
                    playBtn.onclick = () => extractProfileItemOnDemand(item.permalink, 'video', playBtn, fullHandle, fname, true);
                    thumbWrap.onclick = () => extractProfileItemOnDemand(item.permalink, 'video', playBtn, fullHandle, fname, true);
                    dlBtn.onclick = (e) => { e.preventDefault(); extractProfileItemOnDemand(item.permalink, 'video', dlBtn, fullHandle, fname, false); };
                }
            } else {
                const openPhoto = () => {
                    activeStories = [{ type: 'image', url: item.thumbnail_raw || item.thumbnail, preview_proxy: item.thumbnail, download_url: item.download_url || item.thumbnail }];
                    openStoryLightbox(0, `${fullHandle} · Post`);
                };
                thumbWrap.onclick = openPhoto;
                if (hasDirectImg) {
                    playBtn.onclick = openPhoto;
                    dlBtn.onclick = (e) => { e.preventDefault(); downloadDirectBlob(item.download_url, item.thumbnail_raw || item.thumbnail, fname, dlBtn); };
                } else {
                    playBtn.onclick = () => extractProfileItemOnDemand(item.permalink, 'auto', playBtn, fullHandle, fname, true);
                    dlBtn.onclick = (e) => { e.preventDefault(); extractProfileItemOnDemand(item.permalink, 'auto', dlBtn, fullHandle, fname, false); };
                }
            }
            return card;
        }

        function renderProfileStoryGrid(storiesList, storiesContainer, cleanHandle, fullHandle) {
            storiesContainer.innerHTML = '';
            storiesList.forEach((story, idx) => {
                const card = document.createElement('div');
                card.className = 'feed-media-card';
                const isVid = story.type === 'video';
                const fname = `instavista_${cleanHandle}_story_${idx + 1}.${isVid ? 'mp4' : 'jpg'}`;
                card.innerHTML = `
                    <div class="feed-thumb-wrap">${isVid ? `<video src="${story.preview_proxy || story.url}" class="feed-thumb-img" muted playsinline preload="metadata" onloadeddata="this.closest('.feed-thumb-wrap')?.classList.add('is-loaded')"></video>` : `<img src="${story.preview_proxy || story.url}" alt="Story ${idx + 1}" class="feed-thumb-img" referrerpolicy="no-referrer" onload="this.closest('.feed-thumb-wrap')?.classList.add('is-loaded')" onerror="this.closest('.feed-thumb-wrap')?.classList.add('is-loaded')">`}<span class="feed-type-pill">${isVid ? 'Video' : 'Photo'}</span></div>
                    <div class="feed-card-actions">
                        <button type="button" class="btn-feed-play"><span>Watch Story</span></button>
                        <a href="${story.download_url}" download="${fname}" class="btn-feed-download" title="Download HD">↓</a>
                    </div>`;
                card.querySelector('.btn-feed-play').onclick = () => { activeStories = storiesList; openStoryLightbox(idx, fullHandle); };
                card.querySelector('.feed-thumb-wrap').onclick = () => { activeStories = storiesList; openStoryLightbox(idx, fullHandle); };
                const dlBtn = card.querySelector('.btn-feed-download');
                dlBtn.onclick = (e) => { e.preventDefault(); downloadDirectBlob(story.download_url, story.direct_url || story.url, fname, dlBtn); };
                storiesContainer.appendChild(card);
            });
        }

        function setupProfileFeedTabs(data) {
            const cleanHandle = (data.username || '@user').replace('@', '');
            const storiesCount = data.stories ? data.stories.length : 0;
            const postsList = data.posts || [];
            const reelsList = data.reels || [];
            const seenFeed = new Set();
            const combinedFeed = [...postsList, ...reelsList].filter(it => {
                const k = it.shortcode || it.id || it.thumbnail;
                if (!k || seenFeed.has(k)) return false;
                seenFeed.add(k);
                return true;
            });

            const sb = document.getElementById('profileStoriesCount'); if (sb) sb.textContent = storiesCount;
            const pb = document.getElementById('profilePostsCount'); if (pb) pb.textContent = combinedFeed.length || (data.posts_display !== '—' ? data.posts_display : '0');
            const rb = document.getElementById('profileReelsCount'); if (rb) rb.textContent = reelsList.length || '0';

            const storiesContainer = document.getElementById('feedStoriesContainer');
            if (storiesContainer) {
                storiesContainer.innerHTML = '';
                if (data.is_private) {
                    storiesContainer.innerHTML = `<div class="feed-empty-state"><h4>Private Account Stories Protected</h4><p>Instagram protects active stories for private accounts. You can still inspect and download their uncompressed 1080p DP above.</p></div>`;
                } else if (storiesCount === 0 && (data.stories_rate_limited || data.has_public_story === true)) {
                    const isQuota = Boolean(data.stories_rate_limited);
                    storiesContainer.innerHTML = `<div class="feed-empty-state"><h4>${isQuota ? 'Story Relay Cooldown Active' : 'Active Public Story Detected'}</h4><p>${isQuota ? `The unauthenticated story relay reached its hourly IP limit (20 requests/hour). @${escText(cleanHandle)} may have live stories — retry shortly or add an IG Session / RapidAPI key on your server.` : `Instagram confirms @${escText(cleanHandle)} has a live public story right now, but the upstream relay did not return the slide on this attempt.`}</p><button type="button" class="btn-download-primary iv-retry-stories" style="width:auto;display:inline-flex;padding:9px 18px;margin-top:6px;"><span>Retry Story Fetch</span></button></div>`;
                    const retryBtn = storiesContainer.querySelector('.iv-retry-stories');
                    if (retryBtn) {
                        retryBtn.onclick = async () => {
                            const orig = retryBtn.innerHTML;
                            retryBtn.disabled = true;
                            retryBtn.innerHTML = '<span>Retrying...</span>';
                            try {
                                const rr = await fetch('/api/extract', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url: cleanHandle, type: 'story', refresh: true }) });
                                const rp = await rr.json();
                                if (rp.success && rp.data && Array.isArray(rp.data.stories) && rp.data.stories.length) {
                                    data.stories = rp.data.stories;
                                    data.stories_rate_limited = false;
                                    activeStories = rp.data.stories;
                                    if (sb) sb.textContent = rp.data.stories.length;
                                    if (profileViewStories) {
                                        const sp = profileViewStories.querySelector('span');
                                        if (sp) sp.textContent = `Watch Stories (${rp.data.stories.length})`;
                                    }
                                    renderProfileStoryGrid(rp.data.stories, storiesContainer, cleanHandle, data.username);
                                    showToast(`${rp.data.stories.length} active stories loaded!`, 'success');
                                } else {
                                    showToast(rp.message || 'Upstream relay still cooling down. Try again shortly.', 'error');
                                }
                            } catch (_) {
                                showToast('Network error retrying story fetch.', 'error');
                            } finally {
                                if (retryBtn.isConnected) {
                                    retryBtn.disabled = false;
                                    retryBtn.innerHTML = orig;
                                }
                            }
                        };
                    }
                } else if (storiesCount === 0) {
                    storiesContainer.innerHTML = `<div class="feed-empty-state"><h4>No Active 24h Stories</h4><p>@${escText(cleanHandle)} hasn't posted any public story in the last 24 hours.</p></div>`;
                } else {
                    renderProfileStoryGrid(data.stories, storiesContainer, cleanHandle, data.username);
                }
            }

            const postsContainer = document.getElementById('feedPostsContainer');
            if (postsContainer) {
                postsContainer.innerHTML = '';
                if (combinedFeed.length) {
                    combinedFeed.forEach((post, idx) => {
                        postsContainer.appendChild(renderFeedMediaCard(post, idx, cleanHandle, data.username, post.is_video ? '9/14' : ''));
                    });
                } else {
                    postsContainer.appendChild(buildInlineAnonExtractor('Post / Photo', `https://www.instagram.com/p/...`, cleanHandle, 'auto'));
                }
            }

            const reelsContainer = document.getElementById('feedReelsContainer');
            if (reelsContainer) {
                reelsContainer.innerHTML = '';
                if (reelsList.length) {
                    reelsList.forEach((reel, idx) => {
                        reelsContainer.appendChild(renderFeedMediaCard(reel, idx, cleanHandle, data.username, '9/14'));
                    });
                } else {
                    reelsContainer.appendChild(buildInlineAnonExtractor('Reel / Video', `https://www.instagram.com/reel/...`, cleanHandle, 'video'));
                }
            }

            const ovPanel = document.getElementById('feedPanel_overview');
            if (ovPanel) {
                const stPill = storiesCount > 0
                    ? `<button type="button" class="btn-download-primary iv-ov-watch" style="margin-top:12px;width:auto;display:inline-flex;padding:9px 18px;"><span>Watch ${storiesCount} Active Story${storiesCount > 1 ? 's' : ''} in Lightbox</span></button>`
                    : `<p style="margin-top:6px;font-size:13px;color:var(--ink-muted);">Switch tabs above to inspect active <strong>Stories</strong>, <strong>Posts</strong>, and <strong>Reels</strong> anonymously.</p>`;
                ovPanel.innerHTML = `
                    <div class="feed-empty-state">
                        <h4>Anonymous Session Active for @${escText(cleanHandle)}</h4>
                        <p>Profile metadata, 1080p avatar, and active 24h stories are routed through InstaVista edge proxies with zero Instagram login or view tracking.</p>
                        ${stPill}
                    </div>`;
                const ovWatch = ovPanel.querySelector('.iv-ov-watch');
                if (ovWatch) ovWatch.onclick = () => { activeStories = data.stories; openStoryLightbox(0, data.username); };
            }

            const tabBtns = document.querySelectorAll('.feed-tab-btn');
            const panels = document.querySelectorAll('.feed-panel');
            tabBtns.forEach(btn => {
                btn.onclick = () => {
                    tabBtns.forEach(b => b.classList.remove('active'));
                    panels.forEach(p => p.classList.remove('active'));
                    btn.classList.add('active');
                    const activePanel = document.getElementById(`feedPanel_${btn.dataset.tab}`);
                    if (activePanel) activePanel.classList.add('active');
                };
            });
            const defaultTab = data.active_tab || (storiesCount > 0 ? 'stories' : 'overview');
            const targetBtn = document.querySelector(`.feed-tab-btn[data-tab="${defaultTab}"]`);
            if (targetBtn) targetBtn.click();
        }

        function renderHashtagCard(data) {
            if (!hashtagCard) return;
            selectedHashtags = new Set(data.all_30 || []);
            if (hashtagKeywordTitle) hashtagKeywordTitle.textContent = `30 Targeted Hashtags for #${data.query || 'Instagram'}`;

            const buildTagPills = (list, box) => {
                if (!box) return;
                box.innerHTML = '';
                list.forEach(tag => {
                    const pill = document.createElement('span');
                    pill.className = 'tag-pill selected';
                    pill.textContent = tag;
                    pill.title = 'Click to toggle & copy';
                    pill.onclick = async () => {
                        if (selectedHashtags.has(tag)) { selectedHashtags.delete(tag); pill.classList.remove('selected'); }
                        else { selectedHashtags.add(tag); pill.classList.add('selected'); }
                        updateSelectionBar();
                        try {
                            await navigator.clipboard.writeText(tag);
                            pill.classList.add('copied');
                            setTimeout(() => pill.classList.remove('copied'), 1000);
                            showToast(`Copied ${tag}`, 'info');
                        } catch (_) { }
                    };
                    box.appendChild(pill);
                });
            };

            function updateSelectionBar() {
                const count = selectedHashtags.size;
                if (selCountNum) selCountNum.textContent = count;
                if (copySelectedBtn) copySelectedBtn.style.display = (count > 0 && count < 30) ? 'inline-block' : 'none';
                if (hashtagCountText) {
                    hashtagCountText.textContent = count === 30 ? 'All 30 tags ready. Click "Copy All".' : (count > 0 ? `${count} of 30 tags selected.` : '0 tags selected. Click tags to select.');
                }
            }

            buildTagPills(data.top || [], topTagsContainer);
            buildTagPills(data.trending || [], trendingTagsContainer);
            buildTagPills(data.niche || [], nicheTagsContainer);
            updateSelectionBar();

            if (copyAllHashtagsBtn) copyAllHashtagsBtn.onclick = async () => {
                try { await navigator.clipboard.writeText((data.all_30 || []).join(' ')); showToast('All 30 hashtags copied', 'success'); }
                catch (_) { showToast('Could not copy tags', 'error'); }
            };
            if (copyTop10Btn) copyTop10Btn.onclick = async () => {
                try { await navigator.clipboard.writeText((data.top || []).slice(0, 10).join(' ')); showToast('Top 10 hashtags copied', 'success'); }
                catch (_) { showToast('Could not copy tags', 'error'); }
            };
            if (copySelectedBtn) copySelectedBtn.onclick = async () => {
                try { await navigator.clipboard.writeText(Array.from(selectedHashtags).join(' ')); showToast(`Copied ${selectedHashtags.size} hashtags`, 'success'); }
                catch (_) { showToast('Could not copy tags', 'error'); }
            };

            hashtagCard.style.display = 'block';
            hashtagCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }

        function renderStoryCard(data) {
            if (!storyCard || !storyItemsContainer) return;
            activeStories = data.stories || [];
            if (storyUsernameText) storyUsernameText.textContent = data.username || '@user';
            if (storyCountBadge) storyCountBadge.textContent = `${activeStories.length} Active Stories`;
            storyItemsContainer.innerHTML = '';

            activeStories.forEach((story, idx) => {
                const card = document.createElement('div');
                card.className = 'story-item-card';
                const isVideo = story.type === 'video';
                const mediaTag = isVideo
                    ? `<video src="${story.preview_proxy || story.url}" controls class="story-preview-video" preload="metadata"></video>`
                    : `<img src="${story.preview_proxy || story.url}" alt="Story ${idx + 1}" class="story-preview-img" referrerpolicy="no-referrer">`;
                const fileName = `instavista_${data.username.replace('@', '')}_story_${idx + 1}.${isVideo ? 'mp4' : 'jpg'}`;
                card.innerHTML = `
                    <div class="story-media-preview" title="Open in full viewer">${mediaTag}<div class="story-type-badge">${isVideo ? 'Video' : 'Photo'}</div></div>
                    <div class="story-card-actions"><a href="${story.download_url}" class="btn-story-download" download="${fileName}"><span>Download ${isVideo ? 'MP4' : 'JPG'}</span></a></div>`;
                card.querySelector('.story-media-preview').onclick = (e) => {
                    if (e.target.tagName !== 'VIDEO') openStoryLightbox(idx, data.username);
                };
                const dlBtn = card.querySelector('.btn-story-download');
                dlBtn.onclick = (e) => { e.preventDefault(); downloadDirectBlob(story.download_url, story.url, fileName, dlBtn); };
                storyItemsContainer.appendChild(card);
            });

            if (playStoryModalBtn) {
                playStoryModalBtn.onclick = () => { if (activeStories.length > 0) openStoryLightbox(0, data.username); };
            }
            storyCard.style.display = 'block';
            storyCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }

        function openStoryLightbox(index, username) {
            if (!storyModal || !activeStories.length) return;
            currentStoryIdx = index;
            if (storyModalUser) storyModalUser.textContent = username || '@instagram_user';
            if (storyProgressBars) {
                storyProgressBars.innerHTML = activeStories.map(() => '<div class="story-progress-segment"><div class="story-progress-fill"></div></div>').join('');
            }
            loadCurrentStoryMedia();
            storyModal.style.display = 'flex';
            storyModal.setAttribute('aria-hidden', 'false');
            document.body.classList.add('modal-open');
        }

        function loadCurrentStoryMedia() {
            const story = activeStories[currentStoryIdx];
            if (!story) return;
            const isVideo = story.type === 'video';
            if (storyModalIndex) storyModalIndex.textContent = `${currentStoryIdx + 1} / ${activeStories.length} • Anonymous`;
            if (storyProgressBars) {
                storyProgressBars.querySelectorAll('.story-progress-fill').forEach((f, i) => {
                    f.className = 'story-progress-fill' + (i < currentStoryIdx ? ' completed' : '');
                    f.style.width = i <= currentStoryIdx ? '100%' : '0%';
                });
            }
            if (isVideo) {
                storyModalImg.style.display = 'none';
                storyModalVid.style.display = 'block';
                storyModalVid.src = story.preview_proxy || story.url;
                storyModalVid.muted = false;
                if (storyModalMuteBtn) storyModalMuteBtn.style.display = 'inline-flex';
                storyModalVid.play().catch(() => {
                    storyModalVid.muted = true;
                    if (storySoundOnIcon) storySoundOnIcon.style.display = 'none';
                    if (storySoundOffIcon) storySoundOffIcon.style.display = 'block';
                    storyModalVid.play();
                });
            } else {
                storyModalVid.pause();
                storyModalVid.style.display = 'none';
                if (storyModalMuteBtn) storyModalMuteBtn.style.display = 'none';
                storyModalImg.style.display = 'block';
                storyModalImg.referrerPolicy = 'no-referrer';
                storyModalImg.onerror = () => {
                    if (story.url && storyModalImg.src !== story.url) storyModalImg.src = story.url;
                };
                storyModalImg.src = story.preview_proxy || story.url;
            }
            const fileName = `instavista_story_${currentStoryIdx + 1}.${isVideo ? 'mp4' : 'jpg'}`;
            storyModalDownloadBtn.href = story.download_url;
            storyModalDownloadBtn.onclick = (e) => { e.preventDefault(); downloadDirectBlob(story.download_url, story.url, fileName, storyModalDownloadBtn); };
        }

        function closeStoryLightbox() {
            if (!storyModal) return;
            storyModal.style.display = 'none';
            storyModal.setAttribute('aria-hidden', 'true');
            document.body.classList.remove('modal-open');
            if (storyModalVid) { storyModalVid.pause(); storyModalVid.src = ''; }
        }

        if (storyModalCloseBtn) storyModalCloseBtn.addEventListener('click', closeStoryLightbox);
        if (storyPrevBtn) storyPrevBtn.addEventListener('click', () => { if (currentStoryIdx > 0) { currentStoryIdx--; loadCurrentStoryMedia(); } });
        if (storyNextBtn) storyNextBtn.addEventListener('click', () => { if (currentStoryIdx < activeStories.length - 1) { currentStoryIdx++; loadCurrentStoryMedia(); } else closeStoryLightbox(); });
        if (storyModalMuteBtn) {
            storyModalMuteBtn.addEventListener('click', () => {
                if (!storyModalVid) return;
                storyModalVid.muted = !storyModalVid.muted;
                if (storySoundOnIcon) storySoundOnIcon.style.display = storyModalVid.muted ? 'none' : 'block';
                if (storySoundOffIcon) storySoundOffIcon.style.display = storyModalVid.muted ? 'block' : 'none';
            });
        }
        document.addEventListener('keydown', (e) => {
            if (storyModal && storyModal.style.display === 'flex') {
                if (e.key === 'Escape') closeStoryLightbox();
                if (e.key === 'ArrowLeft' && storyPrevBtn) storyPrevBtn.click();
                if (e.key === 'ArrowRight' && storyNextBtn) storyNextBtn.click();
            }
        });

        function renderPrivateAlert(data) {
            if (!privateAlertCard) return;
            if (alertMessage) alertMessage.innerHTML = `This account <strong>(${data.username})</strong> is private. You can still inspect and download their uncompressed <strong>Full HD Profile Picture (DP)</strong>.`;
            if (alertViewDpBtn) {
                alertViewDpBtn.querySelector('span').textContent = `View ${data.username}'s Full HD DP`;
                alertViewDpBtn.onclick = () => {
                    urlInput.value = data.username.replace('@', '');
                    currentMode = 'dp';
                    const dpTab = document.getElementById('tabDp');
                    if (dpTab && getComputedStyle(dpTab.parentElement).display !== 'none') dpTab.click();
                    handleExtraction();
                };
            }
            privateAlertCard.style.display = 'block';
            privateAlertCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }

        async function downloadDirectBlob(url, fallbackUrl, fileName, btnEl) {
            const orig = btnEl.innerHTML;
            btnEl.style.pointerEvents = 'none';
            btnEl.innerHTML = '<span>Saving...</span>';
            showToast('Preparing high-speed download...', 'info');
            try {
                const res = await fetch(url);
                if (!res.ok) throw new Error('Fetch failed');
                const blob = await res.blob();
                const blobUrl = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.style.display = 'none';
                a.href = blobUrl;
                a.download = fileName;
                document.body.appendChild(a);
                a.click();
                setTimeout(() => { window.URL.revokeObjectURL(blobUrl); a.remove(); }, 2000);
                showToast('Downloaded successfully', 'success');
            } catch (_) {
                window.location.href = fallbackUrl || url;
            } finally {
                btnEl.style.pointerEvents = 'auto';
                btnEl.innerHTML = orig;
            }
        }

        if (copyLinkBtn) {
            copyLinkBtn.addEventListener('click', async () => {
                if (!currentData || !currentData.video_url) return;
                try { await navigator.clipboard.writeText(currentData.video_url); showToast('Direct video link copied', 'success'); }
                catch (_) { showToast('Could not copy link', 'error'); }
            });
        }
    }

    // 7. FAQ SMOOTH ACCORDION & REVIEWS CAROUSEL
    document.querySelectorAll('.faq-item .faq-question').forEach(btn => {
        btn.addEventListener('click', () => {
            const item = btn.closest('.faq-item');
            const isActive = item.classList.contains('active');
            const parent = item.parentElement;
            if (parent) parent.querySelectorAll('.faq-item').forEach(i => i.classList.remove('active'));
            if (!isActive) item.classList.add('active');
        });
    });

    const reviewsTrack = document.getElementById('reviewsCarouselTrack');
    const reviewsNextBtn = document.getElementById('reviewsNextBtn');
    if (reviewsNextBtn && reviewsTrack) {
        reviewsNextBtn.addEventListener('click', () => reviewsTrack.scrollBy({ left: 290, behavior: 'smooth' }));
    }
    document.querySelectorAll('.review-quote-card, .review-video-card').forEach(card => {
        card.addEventListener('click', () => {
            const quote = card.dataset.quote || card.querySelector('.review-quote-body')?.textContent?.trim();
            const author = card.dataset.author || card.querySelector('.review-author-name')?.textContent?.trim() || 'InstaVista User';
            if (quote) showToast(`${author}: ${quote}`, 'info');
        });
    });

    // 8. SHARED ASYNC /api/feedback HANDLER (WORKS ON FEEDBACK SECTION & CONTACT PAGE)
    const feedbackForm = document.getElementById('feedbackForm');
    const starBtns = document.querySelectorAll('.star-svg-btn, .star-rating-btn, .rating-pill');
    const starReadoutEl = document.getElementById('starRatingReadout');
    const feedbackMsgInput = document.getElementById('feedbackMessage');
    const charCountEl = document.getElementById('feedbackCharCount');
    let selectedFeedbackRating = 5;

    function applyStarRatingUI(rating) {
        selectedFeedbackRating = rating;
        starBtns.forEach(b => {
            const val = parseInt(b.dataset.rating || '0', 10);
            if (b.classList.contains('star-svg-btn')) {
                b.classList.toggle('is-filled', val > 0 && val <= rating);
                b.setAttribute('aria-pressed', val === rating ? 'true' : 'false');
            } else {
                b.classList.toggle('active', val === rating);
            }
        });
        if (starReadoutEl) starReadoutEl.textContent = `${rating} / 5`;
        const hidden = document.getElementById('feedbackRatingVal');
        if (hidden) hidden.value = String(rating);
    }

    if (starBtns.length > 0) {
        starBtns.forEach(btn => {
            btn.addEventListener('click', () => {
                applyStarRatingUI(parseInt(btn.dataset.rating || '5', 10));
            });
            if (btn.classList.contains('star-svg-btn')) {
                btn.addEventListener('mouseenter', () => {
                    const hoverVal = parseInt(btn.dataset.rating || '5', 10);
                    starBtns.forEach(b => {
                        if (b.classList.contains('star-svg-btn')) {
                            b.classList.toggle('is-filled', parseInt(b.dataset.rating || '0', 10) <= hoverVal);
                        }
                    });
                });
            }
        });
        const starBar = document.getElementById('starRatingWrap');
        if (starBar) {
            starBar.addEventListener('mouseleave', () => applyStarRatingUI(selectedFeedbackRating));
        }
        applyStarRatingUI(selectedFeedbackRating);
    }

    if (feedbackMsgInput && charCountEl) {
        feedbackMsgInput.addEventListener('input', () => {
            const len = feedbackMsgInput.value.length;
            charCountEl.textContent = `${len} / 1000 characters`;
            charCountEl.style.color = len > 900 ? '#DC2626' : 'var(--ink-muted)';
        });
    }

    async function postFeedbackPayload(payload) {
        let res = await fetch('/api/feedback', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (!res.ok) {
            res = await fetch('/api/feedback.php', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
        }
        return res.json();
    }

    if (feedbackForm) {
        feedbackForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const nameEl = document.getElementById('feedbackName');
            const emailEl = document.getElementById('feedbackEmail');
            const subEl = document.getElementById('feedbackSubject');
            const catEl = document.getElementById('feedbackCategory');
            const msgEl = document.getElementById('feedbackMessage');
            const btnEl = document.getElementById('feedbackSubmitBtn');
            const message = msgEl ? msgEl.value.trim() : '';

            if (!message || message.length < 5) {
                showToast('Please enter at least 5 characters.', 'error');
                if (msgEl) msgEl.focus();
                return;
            }

            const origHtml = btnEl ? btnEl.innerHTML : '';
            if (btnEl) { btnEl.disabled = true; btnEl.innerHTML = '<span>Sending...</span>'; }

            const banner = ensureFeedbackBanner(feedbackForm);
            const fallbackMsg = 'Thank you for helping improve InstaVista. Your submission has been received.';

            try {
                const data = await postFeedbackPayload({
                    name: nameEl ? nameEl.value.trim() : 'Visitor',
                    email: emailEl ? emailEl.value.trim() : '',
                    subject: subEl && subEl.value.trim() ? subEl.value.trim() : 'InstaVista Feedback',
                    category: catEl ? catEl.value : 'improvement',
                    rating: selectedFeedbackRating,
                    message
                });
                const msg = (data && data.message) ? data.message : fallbackMsg;
                if (banner) {
                    const span = banner.querySelector('#feedbackSuccessMsg');
                    if (span) span.textContent = msg;
                    banner.style.display = 'flex';
                    banner.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                    setTimeout(() => { banner.style.display = 'none'; }, 9000);
                }
                showToast(msg, 'success');
                feedbackForm.reset();
                if (charCountEl) charCountEl.textContent = '0 / 1000 characters';
                applyStarRatingUI(5);
            } catch (_) {
                showToast('Unable to send right now. Please try emailing directly.', 'error');
            } finally {
                if (btnEl) { btnEl.disabled = false; btnEl.innerHTML = origHtml; }
            }
        });
    }

    // Contact Us page form -> persist to /api/feedback cleanly without alert()
    const contactForm = document.getElementById('contactForm');
    if (contactForm) {
        contactForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const n = document.getElementById('name')?.value.trim() || 'Contact Visitor';
            const em = document.getElementById('email')?.value.trim() || '';
            const sub = document.getElementById('subject')?.value.trim() || 'Contact Inquiry';
            const msg = document.getElementById('message')?.value.trim() || '';
            if (msg.length < 5) { showToast('Please enter a brief message (min 5 characters).', 'error'); return; }
            const btn = contactForm.querySelector('button[type="submit"]');
            const orig = btn ? btn.innerHTML : '';
            if (btn) { btn.disabled = true; btn.innerHTML = '<span>Sending...</span>'; }
            const banner = ensureFeedbackBanner(contactForm);
            try {
                const data = await postFeedbackPayload({ name: n, email: em, subject: sub, category: 'contact', rating: 5, message: msg });
                const text = (data && data.message) ? data.message : 'Message delivered to Adeel Ahmad.';
                if (banner) {
                    banner.querySelector('#feedbackSuccessMsg').textContent = text;
                    banner.style.display = 'flex';
                }
                showToast(text, 'success');
                contactForm.reset();
            } catch (_) {
                showToast('Failed to send message. Email adeelahmed3376@gmail.com directly.', 'error');
            } finally {
                if (btn) { btn.disabled = false; btn.innerHTML = orig; }
            }
        });
    }

    // 9. RESET TRIGGERS & TOAST NOTIFICATION HELPER
    document.querySelectorAll('.btn-reset, .reset-trigger').forEach(btn => {
        btn.addEventListener('click', () => {
            if (typeof hideAllCardsFn === 'function') hideAllCardsFn();
            if (urlInput) { urlInput.value = ''; urlInput.focus(); }
            if (clearBtn) clearBtn.style.display = 'none';
            window.scrollTo({ top: 0, behavior: 'smooth' });
        });
    });

    function showToast(message, type = 'info') {
        const container = ensureToastContainer();
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        const iconSvg = type === 'error'
            ? '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#F87171" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>'
            : '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>';
        toast.innerHTML = `${iconSvg}<span></span>`;
        toast.querySelector('span').textContent = message;
        container.appendChild(toast);
        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transform = 'translate3d(16px, 0, 0)';
            toast.style.transition = 'opacity 0.22s ease, transform 0.22s ease';
            setTimeout(() => toast.remove(), 220);
        }, 3200);
    }
});
