// Tacit — Second Brain Canvas
console.log('[Tacit] app.js v3 loaded (canvas)');

const API_BASE = '/api';

// ==================== FEATURE FLAGS ====================

let featureFlags = { notes_enabled: false, people_enabled: false, usage_v2_enabled: false, billing_enabled: false };

async function loadFeatureFlags() {
    try {
        const res = await fetch(`${API_BASE}/features`);
        featureFlags = await res.json();
    } catch (e) {
        console.warn('[Tacit] failed to load feature flags:', e);
    }
    applyFeatureFlags();
}

function applyFeatureFlags() {
    document.getElementById('notesBtn').style.display =
        featureFlags.notes_enabled ? '' : 'none';
    document.getElementById('peopleBtn').style.display =
        featureFlags.people_enabled ? '' : 'none';
    document.getElementById('notesModeHeader').style.display =
        featureFlags.notes_enabled ? '' : 'none';
    document.getElementById('peopleModeHeader').style.display =
        featureFlags.people_enabled ? '' : 'none';
}

// ==================== CLERK AUTH ====================

let clerkInstance = null;
let getAuthToken = async () => null; // overridden after Clerk loads

async function initAuth() {
    document.querySelector('.app-root').style.visibility = 'hidden';
    try {
        // Clerk loads async from clerk.trytacit.app — wait for window load then use global Clerk
        await new Promise(resolve => {
            if (document.readyState === 'complete') resolve();
            else window.addEventListener('load', resolve, { once: true });
        });
        // Poll briefly for Clerk global (set by the async script after load)
        let attempts = 0;
        while (!window.Clerk && attempts++ < 50) {
            await new Promise(r => setTimeout(r, 100));
        }
        if (!window.Clerk) throw new Error('Clerk JS failed to load from clerk.trytacit.app');
        // Clay theme values -- kept in sync with sign-in.html/sign-up.html's
        // tacitAppearance object and handoff 2/clay/clerk-appearance-clay.js.
        // Literal hex here (not cssVar()) because --tacit-blue/--tacit-auth-bg/
        // --tacit-ember were never redefined by tacit-clay.css -- reading them
        // is what produced a dark-navy card with invisible dark-on-dark text.
        await window.Clerk.load({
            signInUrl: '/sign-in',
            signUpUrl: '/sign-up',
            afterSignOutUrl: '/sign-in',
            appearance: {
                variables: {
                    colorPrimary: '#BC4128',
                    colorBackground: '#FAF3E8',
                    colorText: '#1F1A1B',
                    colorTextSecondary: '#6B5F60',
                    colorInputBackground: '#F0E8E3',
                    colorInputText: '#2E2627',
                    colorDanger: '#8C1D18',
                    colorSuccess: '#2E7D32',
                    borderRadius: '3px',
                    fontFamily: '"Hanken Grotesk", system-ui, sans-serif',
                    fontFamilyButtons: '"IBM Plex Mono", ui-monospace, monospace',
                },
                elements: {
                    rootBox: { width: '100%' },
                    card: {
                        backgroundColor: '#FAF3E8',
                        border: '1px solid rgba(31,26,27,0.14)',
                        borderRadius: '8px',
                        boxShadow: '0 20px 44px rgba(31,26,27,0.18)',
                    },
                    headerTitle: {
                        fontFamily: '"Newsreader", Georgia, serif',
                        fontWeight: '500',
                        fontStyle: 'normal',
                        color: '#1F1A1B',
                        fontSize: '27px',
                    },
                    headerSubtitle: { color: '#6B5F60' },
                    socialButtonsBlockButton: {
                        backgroundColor: 'transparent',
                        border: '1px solid rgba(31,26,27,0.20)',
                        color: '#2E2627',
                    },
                    dividerLine: { backgroundColor: 'rgba(31,26,27,0.14)' },
                    dividerText: {
                        fontFamily: '"IBM Plex Mono", monospace',
                        textTransform: 'uppercase',
                        letterSpacing: '0.1em',
                        color: '#6B5F60',
                        fontSize: '11px',
                    },
                    formFieldLabel: {
                        fontFamily: '"IBM Plex Mono", monospace',
                        textTransform: 'uppercase',
                        letterSpacing: '0.1em',
                        fontSize: '11px',
                        color: '#544748',
                    },
                    formFieldInput: {
                        backgroundColor: '#F0E8E3',
                        border: '1px solid rgba(31,26,27,0.18)',
                        color: '#2E2627',
                    },
                    formButtonPrimary: {
                        backgroundColor: '#BC4128',
                        color: '#FDF4EE',
                        fontFamily: '"IBM Plex Mono", monospace',
                        letterSpacing: '0.03em',
                        border: 'none',
                    },
                    footer: { backgroundColor: '#FAF3E8' },
                    footerActionText: { color: '#6B5F60' },
                    footerActionLink: { color: '#A5341F', fontWeight: '600', fontStyle: 'normal' },

                    // My Profile: UserButton trigger + popover
                    userButtonAvatarBox: {
                        width: '28px',
                        height: '28px',
                        borderRadius: '3px',
                        border: '1px solid rgba(31,26,27,0.18)',
                    },
                    userButtonAvatarImage: { borderRadius: '2px' },
                    userButtonTrigger: {
                        borderRadius: '3px',
                        '&:focus': { boxShadow: '0 0 0 2px rgba(188,65,40,0.35)' },
                    },
                    userButtonPopoverCard: {
                        backgroundColor: '#FAF3E8',
                        border: '1px solid rgba(31,26,27,0.14)',
                        borderRadius: '8px',
                        boxShadow: '0 20px 44px rgba(31,26,27,0.18)',
                    },
                    userButtonPopoverMain: { backgroundColor: '#FAF3E8' },
                    userButtonPopoverActions: { backgroundColor: '#FAF3E8' },
                    userButtonPopoverActionButton: {
                        color: '#2E2627',
                        borderTopColor: 'rgba(31,26,27,0.10)',
                        '&:hover': { backgroundColor: '#E6DAD3', color: '#1F1A1B' },
                    },
                    userButtonPopoverActionButtonText: { color: 'inherit' },
                    userButtonPopoverActionButtonIcon: { color: '#A5341F' },
                    userPreviewMainIdentifier: { color: '#1F1A1B', fontWeight: '600' },
                    userPreviewSecondaryIdentifier: { color: '#6B5F60' },
                    userButtonPopoverFooter: { display: 'none' },

                    // My Profile: full profile page / modal
                    modalBackdrop: { backgroundColor: 'rgba(31,26,27,0.45)' },
                    modalContent: { borderRadius: '8px' },
                    navbar: {
                        backgroundColor: '#EDE4DE',
                        borderRight: '1px solid rgba(31,26,27,0.14)',
                    },
                    navbarButton: {
                        color: '#6B5F60',
                        fontFamily: '"IBM Plex Mono", monospace',
                        textTransform: 'uppercase',
                        letterSpacing: '0.1em',
                        fontSize: '11px',
                        borderRadius: '3px',
                        '&:hover': { color: '#1F1A1B', backgroundColor: '#E6DAD3' },
                    },
                    navbarButtonIcon: { color: '#A5341F' },
                    navbarMobileMenuButton: { color: '#2E2627' },
                    headerBackLink: { color: '#A5341F' },
                    pageScrollBox: { backgroundColor: '#FAF3E8' },
                    profileSectionTitleText: {
                        fontFamily: '"Newsreader", Georgia, serif',
                        fontWeight: '500',
                        fontStyle: 'normal',
                        color: '#1F1A1B',
                    },
                    profileSectionPrimaryButton: { color: '#A5341F' },
                    profileSection: { borderBottomColor: 'rgba(31,26,27,0.10)' },
                    accordionTriggerButton: {
                        color: '#2E2627',
                        '&:hover': { backgroundColor: '#E6DAD3' },
                    },
                    formFieldSuccessText: { color: '#2E7D32' },
                    formFieldErrorText: { color: '#8C1D18' },
                    badge: {
                        backgroundColor: 'rgba(188,65,40,0.12)',
                        color: '#A5341F',
                        border: '1px solid rgba(188,65,40,0.28)',
                        borderRadius: '2px',
                        fontFamily: '"IBM Plex Mono", monospace',
                        textTransform: 'uppercase',
                        letterSpacing: '0.08em',
                    },
                    avatarImageActionsUpload: { color: '#A5341F' },
                    fileDropAreaBox: {
                        backgroundColor: '#F0E8E3',
                        borderColor: 'rgba(31,26,27,0.18)',
                    },
                    fileDropAreaButtonPrimary: { color: '#A5341F' },
                },
                layout: {
                    socialButtonsPlacement: 'top',
                    logoImageUrl: '/static/tacit-mark.svg',
                },
            },
        });
        const clerk = window.Clerk;
        clerkInstance = clerk;

        if (!clerk.user) {
            window.location.href = '/sign-in?redirect_url=' + encodeURIComponent(window.location.href);
            return false;
        }

        document.querySelector('.app-root').style.visibility = 'visible';
        getAuthToken = () => clerk.session.getToken();
        localStorage.removeItem('tacit_session_id'); // clear legacy unscoped key
        addUserMenuToHeader(clerk);
        return true;
    } catch (e) {
        // Show error — don't fail open in production
        document.body.style.visibility = 'visible';
        document.body.innerHTML = `<div style="color:#e6edf3;padding:60px;font-family:system-ui;background:#0f1419;min-height:100vh">
            <h2 style="color:#8C1D18">Authentication error</h2>
            <p style="color:#8b949e">${e.message}</p>
            <p style="color:#6e7681;font-size:12px">${e.stack || ''}</p>
        </div>`;
        return false;
    }
}

function addUserMenuToHeader(clerk) {
    const actions = document.querySelector('.header-actions');
    if (!actions) return;

    // Sync Clerk name to Tacit settings
    const firstName = clerk.user.firstName || '';
    const lastName = clerk.user.lastName || '';
    const fullName = [firstName, lastName].filter(Boolean).join(' ') || clerk.user.primaryEmailAddress?.emailAddress?.split('@')[0] || 'User';
    apiFetch('/api/settings', {
        method: 'PUT',
        body: JSON.stringify({ user_name: fullName })
    }).catch(() => {});

    // User avatar button
    const userBtn = document.createElement('button');
    userBtn.className = 'icon-btn user-avatar-btn';
    userBtn.title = fullName;
    userBtn.textContent = (firstName || fullName || '?')[0].toUpperCase();
    userBtn.addEventListener('click', () => clerk.openUserProfile());
    actions.appendChild(userBtn);

    // Mobile profile icon — personalize with user initial
    const mobileIcon = document.getElementById('mobileProfileIcon');
    if (mobileIcon) {
        mobileIcon.textContent = (firstName || fullName || '?')[0].toUpperCase();
        mobileIcon.style.fontWeight = '700';
    }

    // Inject items into Clerk's UserProfile modal sidebar when it opens
    const observer = new MutationObserver(async () => {
        const navbar = document.querySelector('.cl-navbar');
        if (!navbar || navbar.querySelector('.tacit-signout-item')) return;

        const btnStyle = 'display:flex;align-items:center;gap:8px;width:100%;padding:8px 12px;background:none;border:none;cursor:pointer;color:var(--text-secondary);font-size:14px;font-family:inherit;border-radius:6px;';

        // iOS quick-add shortcut button
        const mobileItem = document.createElement('button');
        mobileItem.className = 'tacit-mobile-item cl-navbarButton';
        mobileItem.setAttribute('type', 'button');
        mobileItem.style.cssText = btnStyle;
        mobileItem.innerHTML = '<svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-mobile"></use></svg> iOS Shortcut';
        mobileItem.addEventListener('click', async () => {
            try {
                const res = await apiFetch(`${API_BASE}/quickadd/token`);
                const data = await res.json();
                showIOSShortcutModal(data.token);
            } catch (e) {
                showToast('Could not load token. Try again.', 'error');
            }
        });
        navbar.appendChild(mobileItem);

        // Browser extension setup button (X Articles + other login-gated saves)
        const extItem = document.createElement('button');
        extItem.className = 'tacit-mobile-item cl-navbarButton';
        extItem.setAttribute('type', 'button');
        extItem.style.cssText = btnStyle;
        extItem.innerHTML = '<svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-extension"></use></svg> Browser Extension';
        extItem.addEventListener('click', async () => {
            try {
                const res = await apiFetch(`${API_BASE}/quickadd/token`);
                const data = await res.json();
                showExtensionSetupModal(data.token);
            } catch (e) {
                showToast('Could not load token. Try again.', 'error');
            }
        });
        navbar.appendChild(extItem);

        // Sign out button
        const item = document.createElement('button');
        item.className = 'tacit-signout-item cl-navbarButton';
        item.setAttribute('type', 'button');
        item.style.cssText = 'display:flex;align-items:center;gap:8px;width:100%;padding:8px 12px;background:none;border:none;cursor:pointer;color:#8C1D18;font-size:14px;font-family:inherit;border-radius:6px;margin-top:auto;';
        item.innerHTML = '<svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-sign-out"></use></svg> Sign out';
        item.addEventListener('mouseenter', () => item.style.background = 'rgba(140,29,24,0.08)');
        item.addEventListener('mouseleave', () => item.style.background = 'none');
        item.addEventListener('click', async () => {
            if (confirm('Sign out?')) await clerk.signOut();
        });
        navbar.appendChild(item);
    });
    observer.observe(document.body, { childList: true, subtree: true });
}

// Authenticated fetch — wraps all API calls with Bearer token
async function apiFetch(url, opts = {}) {
    const token = await getAuthToken();
    return fetch(url, {
        ...opts,
        headers: {
            ...(opts.headers || {}),
            ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
            'Content-Type': opts.body && typeof opts.body === 'string' ? 'application/json' : (opts.headers?.['Content-Type'] || 'application/json'),
        }
    });
}

// ==================== USER-SCOPED STORAGE ====================

function sessionStorageKey() {
    const uid = clerkInstance?.user?.id || 'anon';
    return `tacit_session_id_${uid}`;
}

// ==================== CANVAS STATE ====================

let canvasX = 0, canvasY = 0, canvasScale = 1;
let lastMouseClientX = null, lastMouseClientY = null;
let isPanning = false, panStartX = 0, panStartY = 0;
let panMouseDownX = 0, panMouseDownY = 0;
let isDraggingCard = false;
let dragCard = null, dragOffsetX = 0, dragOffsetY = 0;
const nodeElements = {};  // nodeId → DOM card element
let graphData = { nodes: [], edges: [] };
let activeCategory = null;
let activeSearch = '';

// ==================== CHAT STATE ====================

let currentSessionId = null;

// ==================== CATEGORY COLORS ====================

function categoryColor(name) {
    if (!name) return '#6e7681';
    let hash = 0;
    for (let i = 0; i < name.length; i++) hash = name.charCodeAt(i) + ((hash << 5) - hash);
    const h = ((hash % 360) + 360) % 360;
    return `hsl(${h}, 55%, 55%)`;
}

function normalizeUrl(url) {
    try {
        const u = new URL(url);
        if (u.hostname.includes('youtube.com') && u.searchParams.has('v')) {
            return `https://www.youtube.com/watch?v=${u.searchParams.get('v')}`;
        }
        if (u.hostname.includes('youtu.be')) {
            const vid = u.pathname.slice(1).split('/')[0];
            return `https://www.youtube.com/watch?v=${vid}`;
        }
        return (u.origin + u.pathname).toLowerCase().replace(/\/$/, '');
    } catch {
        return url.toLowerCase().replace(/\/$/, '');
    }
}

function flagDuplicates() {
    const urlMap = {};
    graphData.nodes.forEach(n => {
        if (!n.url) return;
        const k = normalizeUrl(n.url);
        if (!urlMap[k]) urlMap[k] = [];
        urlMap[k].push(n.id);
    });
    Object.values(nodeElements).forEach(el => el.classList.remove('card-duplicate'));
    Object.values(urlMap).filter(ids => ids.length > 1).forEach(ids => {
        ids.forEach(id => {
            if (nodeElements[id]) nodeElements[id].classList.add('card-duplicate');
        });
    });
}

// ==================== INIT ====================

document.addEventListener('DOMContentLoaded', async () => {
    const authed = await initAuth();
    if (!authed) return; // waiting for sign-in redirect

    await loadFeatureFlags();
    initCanvas();
    initIngestion();
    initPaste();
    initChat();
    initChatResize();
    initUI();
    initCategorySidebar();
    await loadUsageMeter();
    await restoreOrStartSession();
    await loadGraph();
    await loadCategories();
    await loadInsights();
    if (featureFlags.notes_enabled) {
        loadNotesList();
    }

    // Handle PWA share target — Android shares URL via ?share_url=
    const sharedUrl = new URLSearchParams(window.location.search).get('share_url');
    if (sharedUrl && sharedUrl.startsWith('http')) {
        window.history.replaceState({}, '', '/');
        document.getElementById('urlInput').value = sharedUrl;
        await submitUrl();
    }
});

// ==================== CANVAS ENGINE ====================

function initCanvas() {
    const viewport = document.getElementById('canvasViewport');
    const surface = document.getElementById('canvasSurface');

    // Pan: drag on empty canvas (desktop only — mobile uses scroll)
    viewport.addEventListener('mousedown', (e) => {
        if (isMobile()) return;
        if (e.target === viewport || e.target === surface || e.target.id === 'edgesLayer') {
            isPanning = true;
            panStartX = e.clientX - canvasX;
            panStartY = e.clientY - canvasY;
            panMouseDownX = e.clientX;
            panMouseDownY = e.clientY;
            viewport.style.cursor = 'grabbing';
            e.preventDefault();
        }
    });

    // Mobile equivalent of desktop's click-on-empty-canvas dehighlight
    // (below, in the mouseup handler) — mobile has no drag-to-pan to
    // disambiguate from, so a plain tap on empty background is enough.
    viewport.addEventListener('click', (e) => {
        if (!isMobile()) return;
        if (e.target === viewport || e.target === surface || e.target.id === 'edgesLayer') {
            clearCategoryFilter();
        }
    });

    document.addEventListener('mousemove', (e) => {
        lastMouseClientX = e.clientX;
        lastMouseClientY = e.clientY;
        if (isPanning) {
            canvasX = e.clientX - panStartX;
            canvasY = e.clientY - panStartY;
            applyTransform();
        }
        if (isDraggingCard && dragCard && !isMobile()) {
            const rect = document.getElementById('canvasViewport').getBoundingClientRect();
            const x = (e.clientX - rect.left - canvasX) / canvasScale - dragOffsetX;
            const y = (e.clientY - rect.top - canvasY) / canvasScale - dragOffsetY;
            dragCard.style.left = x + 'px';
            dragCard.style.top = y + 'px';
            drawEdges(graphData.edges);
        }
    });

    document.addEventListener('mouseup', (e) => {
        if (isPanning) {
            isPanning = false;
            viewport.style.cursor = 'grab';
            // A real click (not a pan-drag) on empty canvas clears any active
            // category/chat-focus highlight — the only other way to do this
            // is buried in the Tags sidebar's "Show All" button.
            const moved = Math.hypot(e.clientX - panMouseDownX, e.clientY - panMouseDownY);
            if (moved < 4) {
                clearCategoryFilter();
            }
        }
        if (isDraggingCard && dragCard) {
            const nodeId = dragCard.dataset.nodeId;
            const x = parseFloat(dragCard.style.left);
            const y = parseFloat(dragCard.style.top);
            if (!isNaN(x) && !isNaN(y)) saveNodePosition(nodeId, x, y);
            isDraggingCard = false;
            dragCard.style.cursor = 'grab';
            dragCard = null;
        }
    });

    // Zoom: scroll wheel
    viewport.addEventListener('wheel', (e) => {
        e.preventDefault();
        const rect = viewport.getBoundingClientRect();
        const mouseX = e.clientX - rect.left;
        const mouseY = e.clientY - rect.top;

        const delta = e.deltaY > 0 ? 0.9 : 1.1;
        const newScale = Math.min(3, Math.max(0.15, canvasScale * delta));

        // Zoom toward mouse position
        canvasX = mouseX - (mouseX - canvasX) * (newScale / canvasScale);
        canvasY = mouseY - (mouseY - canvasY) * (newScale / canvasScale);
        canvasScale = newScale;
        applyTransform();
    }, { passive: false });
}

function applyTransform() {
    if (isMobile()) {
        document.getElementById('canvasSurface').style.transform = '';
        return;
    }
    document.getElementById('canvasSurface').style.transform =
        `translate(${canvasX}px, ${canvasY}px) scale(${canvasScale})`;
}

function resetView() {
    canvasX = 60;
    canvasY = 60;
    canvasScale = 1;
    applyTransform();
}

function scrollToNode(node) {
    if (isMobile()) {
        // Mobile: scroll the viewport to the card element
        const card = nodeElements[node.id];
        if (card) card.scrollIntoView({ behavior: 'smooth', block: 'center' });
        return;
    }
    const viewport = document.getElementById('canvasViewport');
    canvasX = -node.canvas_x * canvasScale + viewport.clientWidth / 2;
    canvasY = -node.canvas_y * canvasScale + viewport.clientHeight / 2;
    applyTransform();
}

// Brief visual "here it is" cue -- pans/scrolls to the node then pulses its
// card for 1.5s. Shared by both the duplicate-detection flow (an existing
// node) and new-node creation (so a card landing off the current viewport,
// or just lost among many others, is never invisible to the user).
function pulseToNode(nodeId) {
    const node = graphData.nodes.find(n => n.id === nodeId);
    if (!node) return;
    scrollToNode(node);
    const card = nodeElements[nodeId];
    if (card) {
        card.classList.add('card-highlight-pulse');
        setTimeout(() => card.classList.remove('card-highlight-pulse'), 1500);
    }
}

function flagDuplicateOnCanvas(nodeId) {
    showToast('Already on your canvas', 'error');
    pulseToNode(nodeId);
}

// ==================== GRAPH LOADING ====================
//
// Three-state load machine (see design_handoff_canvas_loading/README.md for
// the full spec). This replaces the old boolean "nodes.length === 0" check,
// which showed the "Your canvas is empty" onboarding whenever it ran before
// the fetch resolved — a false "ghost town" flash for returning users with
// real saves. #emptyState now starts hidden in the HTML itself; only
// renderCanvasLoadStatus() below is allowed to reveal it, and only once a
// fetch has genuinely resolved with zero nodes.
//
//   loading — fetch in flight / not started  -> show the loader
//   empty   — fetch resolved, zero nodes     -> show onboarding
//   ready   — fetch resolved, >=1 node       -> show the canvas
//   error   — fetch failed                    -> never the empty state
let canvasLoadStatus = 'loading';
let canvasLoaderRevealTimer = null;
let canvasLoaderVisibleSince = null;
let canvasLoaderRotationTimers = { verb: null, insight: null, count: null };
let canvasLoaderVerbIndex = 0;
let canvasLoaderInsightIndex = 0;
let canvasSummary = null; // {nodeCount, categories, topCategory} from /canvas/summary
let canvasLoaderProgress = { count: 0, total: 0 };

const CANVAS_LOADER_VERBS = ['Untangling', 'Reconnecting', 'Reweaving', 'Resurfacing', 'Threading', 'Retracing', 'Rehydrating', 'Rekindling', 'Reassembling'];

// No {} placeholders — always safe to show, even before summary data lands.
const CANVAS_LOADER_GENERIC_INSIGHTS = [
    `Dusting off that article you starred, read half of, and swore you'd finish.`,
    `Your "someday" pile has quietly become an actual library.`,
    `Two ideas that never met are about to be introduced.`,
    `That 40-minute video? Already transcribed. You're welcome.`,
    `Pulling your oldest save back to the surface — it has aged well.`,
    `Almost there. Straightening the cards you left at a slight angle.`,
];

function canvasLoaderInsightLines() {
    // Personalized lines only join the rotation once real numbers are in —
    // never render a fake nodeCount/categories/topCategory.
    if (!canvasSummary) return CANVAS_LOADER_GENERIC_INSIGHTS;
    const { nodeCount, categories, topCategory } = canvasSummary;
    const lines = [...CANVAS_LOADER_GENERIC_INSIGHTS];
    if (nodeCount != null && categories != null) {
        lines.push(`Reweaving ${nodeCount} nodes across ${categories} categories.`);
    }
    if (categories) {
        lines.push(`${categories} categories, and not one of them is named "misc." Respectable.`);
    }
    if (topCategory) {
        lines.push(`Found a suspicious little thread between "${topCategory}" and a tweet you forgot you saved.`);
        lines.push(`Retracing where "${topCategory}" quietly leaked into everything else you kept.`);
    }
    return lines;
}

function renderCanvasLoaderVerb() {
    const el = document.getElementById('canvasLoaderVerb');
    if (!el) return;
    el.textContent = CANVAS_LOADER_VERBS[canvasLoaderVerbIndex];
    el.style.animation = 'none';
    void el.offsetWidth; // force reflow so the fade replays on every change
    el.style.animation = '';
}

function renderCanvasLoaderInsight() {
    const el = document.getElementById('canvasLoaderInsight');
    if (!el) return;
    const lines = canvasLoaderInsightLines();
    el.textContent = lines[canvasLoaderInsightIndex % lines.length];
    el.style.animation = 'none';
    void el.offsetWidth;
    el.style.animation = '';
}

function renderCanvasLoaderProgress() {
    const fill = document.getElementById('canvasLoaderFill');
    const countEl = document.getElementById('canvasLoaderCount');
    const catsEl = document.getElementById('canvasLoaderCategories');
    const { count, total } = canvasLoaderProgress;
    if (fill) fill.style.width = total ? `${Math.round((count / total) * 100)}%` : '0%';
    if (countEl) countEl.textContent = total ? `${count} / ${total} nodes` : '';
    if (catsEl) catsEl.textContent = (canvasSummary && canvasSummary.categories != null) ? `${canvasSummary.categories} categories` : '';
}

function startCanvasLoaderRotations() {
    stopCanvasLoaderRotations();
    canvasLoaderVerbIndex = 0;
    canvasLoaderInsightIndex = 0;
    renderCanvasLoaderVerb();
    renderCanvasLoaderInsight();
    renderCanvasLoaderProgress();
    canvasLoaderRotationTimers.verb = setInterval(() => {
        canvasLoaderVerbIndex = (canvasLoaderVerbIndex + 1) % CANVAS_LOADER_VERBS.length;
        renderCanvasLoaderVerb();
    }, 1500);
    canvasLoaderRotationTimers.insight = setInterval(() => {
        canvasLoaderInsightIndex++;
        renderCanvasLoaderInsight();
    }, 3400);
    // Real total (from /canvas/summary) once available; count eases toward
    // it and is capped at 90% until the actual /graph fetch resolves, which
    // snaps it to 100% in finishCanvasLoading() — never a fabricated total.
    canvasLoaderRotationTimers.count = setInterval(() => {
        const { total } = canvasLoaderProgress;
        if (!total) return;
        const cap = Math.floor(total * 0.9);
        if (canvasLoaderProgress.count >= cap) return;
        const step = Math.max(1, Math.ceil((cap - canvasLoaderProgress.count) / 10));
        canvasLoaderProgress.count = Math.min(cap, canvasLoaderProgress.count + step);
        renderCanvasLoaderProgress();
    }, 110);
}

function stopCanvasLoaderRotations() {
    Object.values(canvasLoaderRotationTimers).forEach(t => t && clearInterval(t));
    canvasLoaderRotationTimers = { verb: null, insight: null, count: null };
}

function renderCanvasLoadStatus() {
    const empty = document.getElementById('emptyState');
    if (empty) empty.style.display = (canvasLoadStatus === 'empty') ? 'flex' : 'none';
}

function beginCanvasLoading() {
    canvasLoadStatus = 'loading';
    canvasLoaderProgress = { count: 0, total: 0 };
    canvasSummary = null;
    clearTimeout(canvasLoaderRevealTimer);
    // Anti-flicker: only reveal the loader if still loading after 250ms, so
    // fast loads never see it at all.
    canvasLoaderRevealTimer = setTimeout(() => {
        if (canvasLoadStatus === 'loading') revealCanvasLoader();
    }, 250);
}

function revealCanvasLoader() {
    const loader = document.getElementById('canvasLoader');
    if (!loader) return;
    loader.style.display = 'block';
    canvasLoaderVisibleSince = Date.now();
    startCanvasLoaderRotations();
}

function finishCanvasLoading(nextStatus) {
    clearTimeout(canvasLoaderRevealTimer);
    const loader = document.getElementById('canvasLoader');
    const isVisible = loader && loader.style.display !== 'none' && loader.style.display !== '';

    const applyFinalState = () => {
        if (loader) loader.style.display = 'none';
        stopCanvasLoaderRotations();
        canvasLoaderVisibleSince = null;
        canvasLoadStatus = nextStatus;
        renderCanvasLoadStatus();
    };

    if (isVisible) {
        canvasLoaderProgress.count = canvasLoaderProgress.total;
        renderCanvasLoaderProgress();
        // Anti-flicker: enforce a 600ms minimum display once shown, so it
        // never strobes on a load that finishes right after the reveal —
        // most noticeable on near-instant mobile tab switches.
        const elapsed = Date.now() - canvasLoaderVisibleSince;
        setTimeout(applyFinalState, Math.max(0, 600 - elapsed));
    } else {
        applyFinalState();
    }
}

async function fetchCanvasSummary() {
    try {
        const res = await apiFetch(`${API_BASE}/canvas/summary`);
        if (!res.ok) return;
        const data = await res.json();
        canvasSummary = data;
        canvasLoaderProgress.total = data.nodeCount || 0;
        // Reflect the newly-available data immediately rather than waiting
        // for the next rotation tick.
        renderCanvasLoaderInsight();
        renderCanvasLoaderProgress();
    } catch (e) {
        // Best-effort — the loader falls back to generic insight lines and
        // an indeterminate-only progress bar if this never resolves.
    }
}

let graphLoadAttempts = 0;
async function loadGraph() {
    beginCanvasLoading();
    fetchCanvasSummary(); // fire-and-forget; personalizes the loader early

    try {
        const res = await apiFetch(`${API_BASE}/graph`);
        // A 502/503 from Render (restart / OOM) comes back as HTML — surface it
        // as a clear failure instead of a JSON parse error.
        if (!res.ok) throw new Error(`graph HTTP ${res.status}`);
        const data = await res.json();
        graphLoadAttempts = 0;
        graphData = data;
        renderGraph(data);
        flagDuplicates();
        finishCanvasLoading(data.nodes.length === 0 ? 'empty' : 'ready');
    } catch (e) {
        console.error('[Tacit] loadGraph error:', e);
        finishCanvasLoading('error');
        showToast('Could not load your canvas — retrying…', 'error');
        // Exponential backoff (2s, 4s, 8s ... capped at 30s) so a struggling
        // server isn't hammered every 2s forever.
        graphLoadAttempts++;
        const delay = Math.min(30000, 2000 * 2 ** (graphLoadAttempts - 1));
        setTimeout(() => { if (canvasLoadStatus === 'error') loadGraph(); }, delay);
    }
}

function renderGraph(data) {
    // Create cards for all nodes
    data.nodes.forEach(node => {
        if (!nodeElements[node.id]) {
            // append: true -- the API now guarantees newest-first order (see
            // graph_service.get_graph()'s order_by), so appending each card in
            // that order naturally lands newest-at-top on mobile. Single
            // live-add call sites (ingest, image upload, chat actions, etc.)
            // don't pass this -- each of those really is the one newest node,
            // not part of a pre-sorted batch, so they still need to prepend.
            createCard(node, { append: true });
        } else {
            updateCardContent(node.id, node);
        }
        // Resume polling for any nodes still processing
        if (node.status === 'processing' || node.status === 'pending') {
            pollNodeStatus(node.id);
        }
    });

    // Draw edges
    drawEdges(data.edges);

    // Land at the top (= newest, since the API returns newest-first and we
    // append in that order) instead of wherever the browser happened to
    // leave scroll position.
    if (isMobile()) document.getElementById('canvasViewport').scrollTop = 0;
}

// ==================== CARDS ====================

function createCard(node, { append = false } = {}) {
    const card = document.createElement('div');
    card.className = `canvas-card card-${node.type}`;
    card.dataset.nodeId = node.id;
    const cat = (node.metadata && node.metadata.category) || 'Uncategorized';
    card.dataset.category = cat;
    if (cat) card.style.borderLeftColor = categoryColor(cat);
    if (isMobile()) {
        card.style.left = '';
        card.style.top = '';
    } else {
        card.style.left = (node.canvas_x || 100) + 'px';
        card.style.top = (node.canvas_y || 100) + 'px';
    }

    card.innerHTML = buildCardHTML(node);

    // Drag events
    card.addEventListener('mousedown', (e) => {
        // .closest(), not classList.contains(e.target) -- a click can land on
        // a descendant of the button (e.g. an icon), not just the button
        // element itself, and classList.contains() only ever checked the
        // exact element clicked. That mismatch silently broke delete: a
        // mousedown that should have been ignored here instead started a
        // drag, and the paired click handler below never called deleteNode.
        if (e.target.closest('.card-delete-btn')) return;
        isDraggingCard = true;
        dragCard = card;
        const rect = card.getBoundingClientRect();
        const vpRect = document.getElementById('canvasViewport').getBoundingClientRect();
        dragOffsetX = (e.clientX - rect.left) / canvasScale;
        dragOffsetY = (e.clientY - rect.top) / canvasScale;
        card.style.cursor = 'grabbing';
        e.stopPropagation();
    });

    // Click to open detail (only if not dragged)
    card.addEventListener('click', (e) => {
        if (e.target.closest('.card-delete-btn')) {
            deleteNode(node.id, card);
            return;
        }
        if (!isDraggingCard) {
            openDetail(node.id);
        }
    });

    // Mobile is a real DOM-ordered flex list (see the max-width:768px CSS
    // rules on #canvasSurface), not the desktop free-form canvas — insertion
    // order IS visual order there. renderGraph()'s bulk load passes
    // append:true and relies on the API's newest-first order; every other
    // (single new node) call site prepends, since that one node is always
    // the newest thing on the canvas regardless of API order.
    const surface = document.getElementById('canvasSurface');
    if (isMobile()) {
        append ? surface.appendChild(card) : surface.prepend(card);
    } else {
        surface.appendChild(card);
    }
    nodeElements[node.id] = card;
}

function buildCardHTML(node) {
    const isProcessing = node.status === 'processing' || node.status === 'pending';
    const isError = node.status === 'error';
    const typeIcon = getTypeIcon(node.type);
    const typeLabel = node.type.charAt(0).toUpperCase() + node.type.slice(1);

    const category = (node.metadata && node.metadata.category) ? node.metadata.category : '';

    let thumbHTML = '';
    if (node.thumbnail_url) {
        thumbHTML = `<img class="card-thumb" src="${escapeHtml(node.thumbnail_url)}" alt="" onerror="this.style.display='none'" />`;
    }

    let bodyHTML = '';
    if (isProcessing) {
        bodyHTML = `<div class="card-processing-indicator"><div class="spinner-small"></div><span>Processing…</span></div>`;
    } else if (isError) {
        // A tweet/Article that's genuinely gone, or gated behind an X login,
        // isn't a Tacit failure — don't show either as one. Markers set
        // server-side, see ingestion_service.py's TWEET_NOT_FOUND_MARKER and
        // X_LOGIN_REQUIRED_MARKER.
        const msg = node.error_message || '';
        const isUnavailable = msg.startsWith('TWEET_NOT_FOUND:');
        const needsLogin = msg.startsWith('X_LOGIN_REQUIRED:');
        bodyHTML = isUnavailable
            ? `<div class="card-unavailable">No longer available on X</div>`
            : needsLogin
            ? `<div class="card-unavailable">Requires an X login to read — ask your admin to configure this</div>`
            : `<div class="card-error">⚠ Processing failed</div>`;
    } else {
        // TikTok's audio→transcript path can be bot-blocked; when that happens
        // ingestion_service.py degrades to a title/author-only oEmbed result
        // rather than a hard error (see transcript_unavailable in metadata) —
        // flag it so this doesn't read as a full transcript that's just short.
        const transcriptUnavailable = node.metadata && node.metadata.transcript_unavailable;
        const notice = transcriptUnavailable
            ? `<div class="card-notice">⚠ Transcript unavailable — showing caption only</div>`
            : '';
        const summary = node.summary ? `<p class="card-summary">${escapeHtml(node.summary)}</p>` : '';
        const tags = (node.tags || []).slice(0, 4).map(t =>
            `<span class="card-tag">${escapeHtml(t)}</span>`
        ).join('');
        bodyHTML = notice + summary + (tags ? `<div class="card-tags">${tags}</div>` : '');
    }

    return `
        <div class="card-header">
            <span class="card-type-icon">${typeIcon}</span>
            <span class="card-type-label">${typeLabel}</span>
            ${category ? `<span class="card-category" style="background:${categoryColor(category)}22;color:${categoryColor(category)}">${escapeHtml(category)}</span>` : ''}
            <button class="card-delete-btn" title="Delete">✕</button>
        </div>
        ${thumbHTML}
        <div class="card-body">
            <h3 class="card-title">${escapeHtml(node.title || 'Processing…')}</h3>
            ${bodyHTML}
        </div>
        ${node.url ? `<div class="card-footer"><a class="card-url" href="${escapeHtml(node.url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">${escapeHtml(getDomain(node.url))}</a></div>` : ''}
    `;
}

function updateCardContent(nodeId, node) {
    const card = nodeElements[nodeId];
    if (!card) return;
    card.className = `canvas-card card-${node.type}`;
    const cat = (node.metadata && node.metadata.category) || 'Uncategorized';
    card.dataset.category = cat;
    if (cat) card.style.borderLeftColor = categoryColor(cat);
    card.innerHTML = buildCardHTML(node);
}

// ==================== EDGES (SVG) ====================

function drawEdges(edges) {
    const svg = document.getElementById('edgesLayer');
    svg.innerHTML = '';

    edges.forEach(edge => {
        const sourceEl = nodeElements[edge.source_id];
        const targetEl = nodeElements[edge.target_id];
        if (!sourceEl || !targetEl) return;

        const sc = getCardCenter(sourceEl);
        const tc = getCardCenter(targetEl);

        const bothDimmed = sourceEl.classList.contains('dimmed') && targetEl.classList.contains('dimmed');
        const eitherDimmed = sourceEl.classList.contains('dimmed') || targetEl.classList.contains('dimmed');
        const baseOpacity = bothDimmed ? 0.05 : (eitherDimmed ? 0.15 : 0.3 + (edge.strength || 0.5) * 0.4);
        const opacity = baseOpacity;
        const strokeWidth = 1 + (edge.strength || 0.5) * 1.5;

        const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
        line.setAttribute('x1', sc.x);
        line.setAttribute('y1', sc.y);
        line.setAttribute('x2', tc.x);
        line.setAttribute('y2', tc.y);
        line.setAttribute('stroke', '#E0674A');
        line.setAttribute('stroke-width', strokeWidth);
        line.setAttribute('stroke-opacity', opacity);
        line.setAttribute('stroke-dasharray', edge.auto_generated ? '6 4' : 'none');

        svg.appendChild(line);
    });

    // Size SVG to canvas surface
    const surface = document.getElementById('canvasSurface');
    svg.setAttribute('width', surface.scrollWidth + 500);
    svg.setAttribute('height', surface.scrollHeight + 500);
}

function getCardCenter(cardEl) {
    const left = parseFloat(cardEl.style.left);
    const top = parseFloat(cardEl.style.top);
    if (isNaN(left) || isNaN(top)) {
        // Mobile: card has no inline position, use DOM offset
        const surface = document.getElementById('canvasSurface');
        const surfaceRect = surface.getBoundingClientRect();
        const cardRect = cardEl.getBoundingClientRect();
        return {
            x: (cardRect.left - surfaceRect.left) + cardEl.offsetWidth / 2,
            y: (cardRect.top - surfaceRect.top) + cardEl.offsetHeight / 2,
        };
    }
    return {
        x: left + cardEl.offsetWidth / 2,
        y: top + cardEl.offsetHeight / 2,
    };
}

async function saveNodePosition(nodeId, x, y) {
    try {
        await apiFetch(`${API_BASE}/nodes/${nodeId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ canvas_x: x, canvas_y: y }),
        });
    } catch (e) {
        console.error('[Tacit] saveNodePosition error:', e);
    }
}

// Bulk layouts (Arrange / cluster) used to fire one PUT per node at once, which
// hammered the server. Queue positions and flush them as a single request.
const pendingPositions = {};
let positionFlushTimer = null;
function saveNodePositionsBatched(nodeId, x, y) {
    pendingPositions[nodeId] = { id: nodeId, canvas_x: x, canvas_y: y };
    clearTimeout(positionFlushTimer);
    positionFlushTimer = setTimeout(async () => {
        const positions = Object.values(pendingPositions);
        for (const k of Object.keys(pendingPositions)) delete pendingPositions[k];
        if (!positions.length) return;
        try {
            await apiFetch(`${API_BASE}/nodes/positions`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ positions }),
            });
        } catch (e) {
            console.error('[Tacit] saveNodePositionsBatched error:', e);
        }
    }, 300);
}

// ==================== INGESTION ====================

function initIngestion() {
    const input = document.getElementById('urlInput');
    const btn = document.getElementById('ingestBtn');

    btn.addEventListener('click', () => submitUrl());
    input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') submitUrl();
    });

    // Allow dropping URLs and images
    document.addEventListener('dragover', (e) => e.preventDefault());
    document.addEventListener('drop', (e) => {
        e.preventDefault();
        // Check for image files first
        const imageFiles = Array.from(e.dataTransfer.files).filter(f => f.type.startsWith('image/'));
        if (imageFiles.length) {
            imageFiles.forEach(uploadImageFile);
            return;
        }
        // Existing URL handling
        const text = e.dataTransfer.getData('text/plain') || e.dataTransfer.getData('text/uri-list');
        if (text && text.startsWith('http')) {
            document.getElementById('urlInput').value = text;
            submitUrl();
        }
    });
}

// Global paste-on-canvas: Cmd/Ctrl+V while not focused on an editable field
// (urlInput, note fields, chat input, bulk-add textarea, etc.) creates a card
// at the last-known mouse position, mirroring the drop handler above but for
// keyboard paste instead of drag-and-drop.
function initPaste() {
    document.addEventListener('paste', (e) => {
        const target = e.target;
        const isEditable = target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable;
        if (isEditable) return; // let normal paste happen everywhere else

        const text = (e.clipboardData || window.clipboardData)?.getData('text/plain') || '';
        if (!text || !text.trim().startsWith('http')) return; // not a URL — no-op

        e.preventDefault();
        const viewport = document.getElementById('canvasViewport');
        const rect = viewport.getBoundingClientRect();
        const withinViewport = lastMouseClientX != null &&
            lastMouseClientX >= rect.left && lastMouseClientX <= rect.right &&
            lastMouseClientY >= rect.top && lastMouseClientY <= rect.bottom;

        let cx, cy;
        if (withinViewport && !isMobile()) {
            cx = (lastMouseClientX - rect.left - canvasX) / canvasScale;
            cy = (lastMouseClientY - rect.top - canvasY) / canvasScale;
        } else {
            cx = (-canvasX + rect.width / 2) / canvasScale;
            cy = (-canvasY + rect.height / 2) / canvasScale;
        }

        document.getElementById('urlInput').value = text.trim();
        submitUrl(cx, cy);
    });
}

async function submitUrl(overrideX, overrideY) {
    const input = document.getElementById('urlInput');
    const url = input.value.trim();
    if (!url || !url.startsWith('http')) {
        showToast('Please enter a valid URL starting with http', 'error');
        return;
    }

    input.value = '';
    input.disabled = true;
    document.getElementById('ingestBtn').disabled = true;

    // Everything below is wrapped in one try/finally so any exception —
    // including one thrown by the duplicate-check logic below, not just the
    // network call — always re-enables the input/button. A crash here used
    // to leave "Add to Canvas" permanently greyed out until a page refresh.
    try {
        // Layer 1: instant duplicate check against in-memory graph
        const normalizedInput = normalizeUrl(url);
        const existingNode = graphData.nodes.find(n => n.url && normalizeUrl(n.url) === normalizedInput);
        if (existingNode) {
            const isFailed = existingNode.status === 'error' || (existingNode.title && existingNode.title.includes('Content Unavailable'));
            if (!isFailed) {
                flagDuplicateOnCanvas(existingNode.id);
                return;
            }
            // Failed node — silently remove from canvas so it gets re-processed
            try {
                await apiFetch(`${API_BASE}/nodes/${existingNode.id}`, { method: 'DELETE' });
                const card = nodeElements[existingNode.id];
                if (card) card.remove();
                delete nodeElements[existingNode.id];
                graphData.nodes = graphData.nodes.filter(n => n.id !== existingNode.id);
                graphData.edges = graphData.edges.filter(e => e.source_id !== existingNode.id && e.target_id !== existingNode.id);
                drawEdges(graphData.edges);
            } catch (_) {}
        }

        // Place new card near center of current viewport (desktop) or stacked (mobile),
        // unless an explicit position override was passed (e.g. paste-on-canvas).
        const viewport = document.getElementById('canvasViewport');
        const vw = viewport.clientWidth, vh = viewport.clientHeight;
        const cx = (overrideX != null) ? overrideX : (isMobile() ? 100 + graphData.nodes.length * 10 : (-canvasX + vw / 2) / canvasScale + (Math.random() * 200 - 100));
        const cy = (overrideY != null) ? overrideY : (isMobile() ? 100 + graphData.nodes.length * 10 : (-canvasY + vh / 2) / canvasScale + (Math.random() * 200 - 100));

        const res = await apiFetch(`${API_BASE}/ingest`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url, canvas_x: cx, canvas_y: cy }),
        });

        if (res.status === 402) {
            const category = await res.json().then(d => d.detail && d.detail.category).catch(() => null);
            showToast(
                featureFlags.billing_enabled ? 'Usage limit reached. Upgrade to keep going.' : 'Usage limit reached for this period.',
                'error'
            );
            show402Modal(category);
            await loadUsageMeter();
            throw new Error('Usage limit reached');
        }
        if (!res.ok) throw new Error(`Server error: ${res.status}`);
        const data = await res.json();

        // Layer 2: backend safety net — duplicate returned from DB
        if (data.duplicate) {
            flagDuplicateOnCanvas(data.node_id);
            return;
        }

        // Create placeholder card
        const placeholderNode = {
            id: data.node_id,
            type: data.type || 'webpage',
            title: data.title || url,
            summary: null,
            thumbnail_url: data.thumbnail_url || null,
            url,
            canvas_x: cx,
            canvas_y: cy,
            status: 'processing',
            tags: [],
            metadata: {},
        };
        createCard(placeholderNode);
        graphData.nodes.push(placeholderNode);
        updateEmptyState(graphData.nodes.length);
        pulseToNode(placeholderNode.id); // make sure the new card is impossible to miss

        // Poll for completion
        pollNodeStatus(data.node_id);

        showToast('Added to canvas — processing…', 'success');
    } catch (e) {
        showToast('Failed to ingest URL: ' + e.message, 'error');
        console.error('[Tacit] ingest error:', e);
    } finally {
        input.disabled = false;
        document.getElementById('ingestBtn').disabled = false;
        input.focus();
    }
}

function showBulkAddModal() {
    const modal = document.createElement('div');
    modal.className = 'bulk-add-modal';
    modal.innerHTML = `
        <div class="bulk-add-overlay"></div>
        <div class="bulk-add-panel">
            <div class="bulk-add-header">
                <h3>Add Multiple URLs</h3>
                <button class="bulk-add-close" aria-label="Close"><svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-close"></use></svg></button>
            </div>
            <div class="bulk-add-body">
                <p style="font-size:13px;color:var(--text-secondary);margin-bottom:12px">Paste URLs (one per line)</p>
                <textarea id="bulkUrlInput" placeholder="https://example.com&#10;https://youtube.com/watch?v=...&#10;https://..."></textarea>
            </div>
            <div class="bulk-add-footer">
                <button id="bulkSubmitBtn" class="bulk-submit-btn">Add to Canvas</button>
            </div>
        </div>
    `;
    document.body.appendChild(modal);

    const input = modal.querySelector('#bulkUrlInput');
    setTimeout(() => input?.focus(), 100);

    modal.querySelector('.bulk-add-close').addEventListener('click', () => modal.remove());
    modal.querySelector('.bulk-add-overlay').addEventListener('click', () => modal.remove());

    modal.querySelector('#bulkSubmitBtn').addEventListener('click', async () => {
        const urls = input.value
            .split('\n')
            .map(u => u.trim())
            .filter(u => u.startsWith('http'));

        if (!urls.length) {
            showToast('No valid URLs found', 'error');
            return;
        }

        modal.querySelector('#bulkSubmitBtn').disabled = true;
        let added = 0, failed = 0;

        for (const url of urls) {
            try {
                document.getElementById('urlInput').value = url;
                await submitUrl();
                added++;
                await new Promise(r => setTimeout(r, 300)); // small delay between requests
            } catch (e) {
                failed++;
            }
        }

        modal.remove();
        showToast(`Added ${added} URLs${failed ? ` (${failed} failed)` : ''}`, added > 0 ? 'success' : 'error');
    });
}

function showIOSShortcutModal(token) {
    const modal = document.createElement('div');
    modal.className = 'ios-shortcut-modal';
    const addUrl = `https://www.trytacit.app/api/quickadd?token=${token}&url=`;
    modal.innerHTML = `
        <div class="ios-shortcut-overlay"></div>
        <div class="ios-shortcut-panel">
            <div class="ios-shortcut-header">
                <h3>iOS Quick-Add Shortcut</h3>
                <button class="ios-shortcut-close" aria-label="Close"><svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-close"></use></svg></button>
            </div>
            <div class="ios-shortcut-body">
                <p style="font-size:13px;margin-bottom:16px"><strong>Setup Instructions</strong></p>
                <ol style="font-size:13px;margin-bottom:16px;line-height:1.6">
                    <li>Open iOS Shortcuts app</li>
                    <li>Tap "+" to create new shortcut</li>
                    <li>Add "Open URL" action</li>
                    <li>Paste the URL below</li>
                    <li>Add "Ask for Text" for user to paste URL</li>
                    <li>Save as "Add to Tacit"</li>
                </ol>
                <label style="font-size:12px;display:block;margin-bottom:8px">API URL:</label>
                <div style="display:flex;gap:8px">
                    <input type="text" id="iosUrlInput" readonly value="${addUrl}" style="flex:1;padding:8px;background:var(--bg);border:1px solid var(--border);border-radius:4px;font-size:12px;font-family:monospace" />
                    <button id="copyUrlBtn" style="padding:8px 12px;background:var(--primary);color:white;border:none;border-radius:4px;cursor:pointer;white-space:nowrap">Copy</button>
                </div>
                <p style="font-size:12px;color:var(--text-secondary);margin-top:12px">Your API token (keep secret):<br><code style="background:var(--bg);padding:4px;border-radius:2px;word-break:break-all">${token}</code></p>
            </div>
        </div>
    `;
    document.body.appendChild(modal);

    modal.querySelector('.ios-shortcut-close').addEventListener('click', () => modal.remove());
    modal.querySelector('.ios-shortcut-overlay').addEventListener('click', () => modal.remove());

    modal.querySelector('#copyUrlBtn').addEventListener('click', async () => {
        try {
            await navigator.clipboard.writeText(addUrl);
            showToast('URL copied to clipboard!', 'success');
        } catch (e) {
            showToast('Could not copy to clipboard', 'error');
        }
    });
}

// Chrome Web Store listing is live — this swaps the modal's CTA to a real
// "Add to Chrome" link instead of the pending-review placeholder.
const EXTENSION_STORE_URL = 'https://chromewebstore.google.com/detail/save-to-tacit/ipmhnnngmpnafgemmbihpiifpkenpffj';

function showExtensionSetupModal(token) {
    const modal = document.createElement('div');
    modal.className = 'ios-shortcut-modal';
    const installStep = EXTENSION_STORE_URL
        ? `<a href="${EXTENSION_STORE_URL}" target="_blank" rel="noopener" style="display:block;text-align:center;padding:10px;background:var(--primary);color:white;border-radius:4px;text-decoration:none;font-size:13px;font-weight:600;margin-bottom:16px">Add to Chrome</a>`
        : `<p style="font-size:12px;color:var(--text-secondary);margin-bottom:16px">Chrome Web Store listing is pending review — check back shortly.</p>`;
    modal.innerHTML = `
        <div class="ios-shortcut-overlay"></div>
        <div class="ios-shortcut-panel">
            <div class="ios-shortcut-header">
                <h3>Save to Tacit</h3>
                <button class="ios-shortcut-close" aria-label="Close"><svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-close"></use></svg></button>
            </div>
            <div class="ios-shortcut-body">
                <p style="font-size:13px;line-height:1.5;margin-bottom:16px">Clip any page straight to your canvas in one click — like a web clipper. It also handles pages that need you to be logged in to read, since it saves exactly what your browser already sees.</p>
                ${installStep}
                <p style="font-size:13px;line-height:1.5;margin-bottom:8px">After installing: open the extension, go to Settings, and paste in your token.</p>
                <p style="font-size:12px;color:var(--text-secondary);margin-bottom:8px">Your API token (keep secret):</p>
                <div style="display:flex;gap:8px">
                    <input type="text" id="extTokenInput" readonly value="${token}" style="flex:1;padding:8px;background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:4px;font-size:12px;font-family:monospace" />
                    <button id="copyExtTokenBtn" style="padding:8px 12px;background:var(--primary);color:white;border:none;border-radius:4px;cursor:pointer;white-space:nowrap;font-size:13px">Copy</button>
                </div>
            </div>
        </div>
    `;
    document.body.appendChild(modal);

    modal.querySelector('.ios-shortcut-close').addEventListener('click', () => modal.remove());
    modal.querySelector('.ios-shortcut-overlay').addEventListener('click', () => modal.remove());

    modal.querySelector('#copyExtTokenBtn').addEventListener('click', async () => {
        try {
            await navigator.clipboard.writeText(token);
            showToast('Token copied to clipboard!', 'success');
        } catch (e) {
            showToast('Could not copy to clipboard', 'error');
        }
    });
}

async function uploadImageFile(file) {
    try {
        const formData = new FormData();
        formData.append('file', file);
        const token = await window.Clerk.session.getToken();
        const resp = await fetch('/api/images/upload', {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${token}` },
            body: formData,
        });
        if (!resp.ok) {
            const err = await resp.json();
            showToast('Failed to upload image: ' + (err.detail || 'Unknown error'), 'error');
            return;
        }
        const data = await resp.json();
        const canvasNode = {
            id: data.node_id, type: data.type, title: data.title,
            thumbnail_url: data.thumbnail_url, status: data.status,
            canvas_x: data.canvas_x, canvas_y: data.canvas_y,
            tags: [], metadata: {}, summary: null,
        };
        createCard(canvasNode);
        graphData.nodes.push(canvasNode);
        updateEmptyState(graphData.nodes.length);
        showToast('Image added to canvas', 'success');
    } catch (e) {
        showToast('Failed to upload image: ' + e.message, 'error');
        console.error('[Tacit] image upload error:', e);
    }
}

function pollNodeStatus(nodeId, attempts = 0) {
    if (attempts > 60) return; // give up after ~2 minutes

    setTimeout(async () => {
        try {
            const res = await apiFetch(`${API_BASE}/ingest/${nodeId}/status`);
            const data = await res.json();

            if (data.status === 'done') {
                // Reload full graph to get edges too
                const graphRes = await apiFetch(`${API_BASE}/graph`);
                const graph = await graphRes.json();
                graphData = graph;

                // Update this card
                const node = graph.nodes.find(n => n.id === nodeId);
                if (node) updateCardContent(nodeId, node);

                drawEdges(graph.edges);
                loadCategories(); // refresh sidebar
                flagDuplicates();
                showToast('✓ Content processed and linked', 'success');

                // Proactive chat message about the new node
                if (node) {
                    const cat = (node.metadata && node.metadata.category) || '';
                    const purpose = (node.metadata && node.metadata.purpose) || '';
                    const connectedEdges = graph.edges.filter(e => e.source_id === nodeId || e.target_id === nodeId);
                    let msg = `**Processed:** ${escapeHtml(node.title || 'New node')}`;
                    if (cat) msg += `\n**Category:** ${cat}`;
                    if (purpose) msg += `\n**Purpose:** ${purpose}`;
                    if (connectedEdges.length > 0) {
                        const connTitles = connectedEdges.slice(0, 3).map(e => {
                            const otherId = e.source_id === nodeId ? e.target_id : e.source_id;
                            const other = graph.nodes.find(n => n.id === otherId);
                            return other ? other.title : 'Unknown';
                        });
                        msg += `\n**Connected to:** ${connTitles.join(', ')}`;
                    }
                    addMessage('assistant', msg);
                }
            } else if (data.status === 'error') {
                const msg = data.error_message || '';
                const isUnavailable = msg.startsWith('TWEET_NOT_FOUND:');
                const needsLogin = msg.startsWith('X_LOGIN_REQUIRED:');
                const idx = graphData.nodes.findIndex(n => n.id === nodeId);
                if (idx !== -1) {
                    graphData.nodes[idx] = { ...graphData.nodes[idx], status: 'error', error_message: data.error_message };
                    updateCardContent(nodeId, graphData.nodes[idx]);
                } else {
                    updateCardContent(nodeId, { status: 'error', error_message: data.error_message });
                }
                showToast(
                    isUnavailable ? 'This post is no longer available on X'
                    : needsLogin ? 'This Article requires an X login to read'
                    : 'Processing failed for this URL',
                    'error'
                );
            } else {
                pollNodeStatus(nodeId, attempts + 1);
            }
        } catch (e) {
            pollNodeStatus(nodeId, attempts + 1);
        }
    }, 2000);
}

// ==================== NODE DETAIL ====================

async function openDetail(nodeId) {
    document.getElementById('categorySidebar').classList.remove('open');
    const panel = document.getElementById('nodeDetailPanel');
    const content = document.getElementById('detailContent');
    const typeBadge = document.getElementById('detailType');

    content.innerHTML = '<div class="detail-loading"><div class="spinner-small"></div> Loading…</div>';
    panel.classList.add('open');

    try {
        const res = await apiFetch(`${API_BASE}/nodes/${nodeId}`);
        const node = await res.json();

        typeBadge.textContent = node.type;
        typeBadge.className = `detail-type-badge type-${node.type}`;

        let relatedHTML = '';
        try {
            const relRes = await apiFetch(`${API_BASE}/nodes/${nodeId}/related`);
            const relData = await relRes.json();
            if (relData.nodes && relData.nodes.length > 0) {
                relatedHTML = `
                    <div class="detail-section">
                        <h4>Connected Nodes</h4>
                        <div class="related-nodes">
                            ${relData.nodes.map(n => `
                                <div class="related-node" onclick="openDetail('${n.id}')">
                                    <span class="related-icon">${getTypeIcon(n.type)}</span>
                                    <span class="related-title">${escapeHtml(n.title || 'Untitled')}</span>
                                </div>
                            `).join('')}
                        </div>
                    </div>`;
            }
        } catch (e) {}

        const tagsHTML = (node.tags || []).map(t => `<span class="card-tag">${escapeHtml(t)}</span>`).join('');
        const meta = node.metadata || {};
        const isVideo = ['youtube', 'tiktok', 'instagram'].includes(node.type);
        const keyPoints = meta.key_points || [];
        const segments = meta.transcript_segments || [];
        const videoId = meta.video_id || null;

        // Build key points HTML
        const keyPointsHTML = keyPoints.length > 0 ? `
            <div class="detail-section">
                <h4>Key Points</h4>
                <ul class="detail-key-points">
                    ${keyPoints.map(p => `<li>${escapeHtml(p)}</li>`).join('')}
                </ul>
            </div>` : '';

        // Build transcript HTML — timestamped segments or plain text fallback
        let transcriptHTML = '';
        if (segments.length > 0) {
            const segmentsHTML = _groupSegments(segments).map(seg => {
                const secs = Math.floor(seg.start);
                const mins = Math.floor(secs / 60);
                const s = secs % 60;
                const label = `${mins}:${String(s).padStart(2, '0')}`;
                const tsLink = videoId
                    ? `<a class="ts-link" href="https://www.youtube.com/watch?v=${videoId}&t=${secs}s" target="_blank" rel="noopener">${label}</a>`
                    : `<span class="ts-label">${label}</span>`;
                return `<div class="ts-segment">${tsLink}<span class="ts-text">${escapeHtml(seg.text)}</span></div>`;
            }).join('');
            transcriptHTML = `<div class="detail-section"><h4>Transcript</h4><div class="detail-transcript-segments">${segmentsHTML}</div></div>`;
        } else if (node.content) {
            transcriptHTML = `<div class="detail-section"><h4>${isVideo ? 'Transcript' : 'Full Content'}</h4><div class="detail-transcript">${escapeHtml(node.content)}</div></div>`;
        }

        // Action bar — Copy/.md/Share work for any node type (backend routes are
        // type-agnostic); isVideo above is still used for the section label.
        const actionBar = `
            <div class="detail-actions">
                <button class="detail-action-btn" onclick="copyTranscriptText('${node.id}', this)" title="Copy to clipboard">Copy</button>
                <button class="detail-action-btn" onclick="downloadTranscriptMd('${node.id}')" title="Open as markdown page">.md</button>
                <button class="detail-action-btn" onclick="openSharePopover('${node.id}', this)" title="Share to social media">Share</button>
                <button class="detail-action-btn${node.shared ? ' active' : ''}" onclick="toggleLandingShare('${node.id}', this)" title="${node.shared ? 'Remove from the public landing page' : 'Feature on the public landing page'}">${node.shared ? '✓ On landing page' : 'Add to landing page'}</button>
            </div>`;

        content.innerHTML = `
            ${node.thumbnail_url ? `<img class="${node.type === 'image' ? 'detail-thumb-image' : 'detail-thumb'}" src="${escapeHtml(node.thumbnail_url)}" alt="" onerror="this.style.display='none'" />` : ''}
            <div class="detail-section">
                <h2 class="detail-title">${escapeHtml(node.title || 'Untitled')}</h2>
                ${node.url ? `<a class="detail-url" href="${escapeHtml(node.url)}" target="_blank" rel="noopener">${escapeHtml(node.url)}</a>` : ''}
            </div>
            ${node.summary ? `<div class="detail-section"><p class="detail-summary">${escapeHtml(node.summary)}</p></div>` : ''}
            ${keyPointsHTML}
            ${tagsHTML ? `<div class="detail-section"><div class="card-tags">${tagsHTML}</div></div>` : ''}
            ${actionBar}
            ${relatedHTML}
            ${transcriptHTML}
        `;

        // Store node data on panel for action buttons
        panel.dataset.nodeId = node.id;
        panel._nodeData = node;
    } catch (e) {
        content.innerHTML = '<p class="detail-error">Failed to load node details.</p>';
    }
}

function _getDetailNode(nodeId) {
    // Must match the element id openDetail() stores _nodeData on ('nodeDetailPanel').
    const panel = document.getElementById('nodeDetailPanel');
    return panel && panel._nodeData && panel._nodeData.id === nodeId ? panel._nodeData : null;
}

// Group fine-grained transcript segments (~2s each from youtube-transcript-api)
// into readable paragraphs with natural flow — like usetranscribe.io. Primary
// break is the speaker-change marker (">>") that YouTube embeds in multi-speaker
// captions; a sentence-boundary time fallback keeps solo/monologue videos chunked.
function _groupSegments(segments, minPara = 25, maxGap = 60) {
    const paras = [];
    let cur = null;
    for (const seg of segments) {
        const text = (seg.text || '').trim();
        if (!text) continue;
        const elapsed = cur ? (seg.start - cur.start) : Infinity;
        const lastText = cur && cur.texts.length ? cur.texts[cur.texts.length - 1] : '';
        const sentenceEnd = /[.?!"]$/.test(lastText);
        // Break at a speaker change (">>"), but only once the paragraph has enough
        // content, so short back-and-forth turns stay together. Fallback: break at a
        // sentence boundary after maxGap for long monologues / solo videos.
        const speakerBreak = text.includes('>>') && elapsed >= minPara;
        const fallbackBreak = elapsed >= maxGap && sentenceEnd;
        if (!cur || speakerBreak || fallbackBreak) {
            cur = { start: seg.start, texts: [] };
            paras.push(cur);
        }
        cur.texts.push(text);
    }
    return paras.map(p => ({ start: p.start, text: p.texts.join(' ') }));
}

function _buildTranscriptText(node) {
    // Copy button: overview + key points only. Full transcript is available
    // via the .md button (downloadTranscriptMd), not copied to clipboard here.
    const meta = node.metadata || {};
    const keyPoints = meta.key_points || [];
    let out = (node.title || 'Untitled') + '\n';
    if (node.url) out += node.url + '\n';
    out += '\n';
    if (node.summary) out += node.summary + '\n\n';
    if (keyPoints.length) {
        out += 'Key Points:\n' + keyPoints.map(p => '• ' + p).join('\n') + '\n\n';
    }
    out += '\n— Transcribed with Tacit → ' + buildPublicShareUrl(node);
    return out.trim();
}

function _buildTranscriptMd(node) {
    const meta = node.metadata || {};
    const keyPoints = meta.key_points || [];
    const segments = meta.transcript_segments || [];
    const videoId = meta.video_id || null;
    let md = `# ${node.title || 'Untitled'}\n`;
    if (node.url) md += `${node.url}\n`;
    md += '\n';
    if (node.summary) md += `## Summary\n\n${node.summary}\n\n`;
    if (keyPoints.length) {
        md += keyPoints.map(p => `- ${p}`).join('\n') + '\n\n';
    }
    if (segments.length) {
        md += '## Transcript\n\n';
        md += _groupSegments(segments).map(seg => {
            const secs = Math.floor(seg.start);
            const mins = Math.floor(secs / 60);
            const s = secs % 60;
            const label = `${mins}:${String(s).padStart(2, '0')}`;
            const link = videoId
                ? `[${label}](https://www.youtube.com/watch?v=${videoId}&t=${secs}s)`
                : `**${label}**`;
            return `${link} ${seg.text}`;
        }).join('\n\n');
    }
    md += `\n\n---\n*Transcribed with [Tacit](${buildPublicShareUrl(node)})*`;
    return md.trim();
}

// Clipboard write with a fallback for browsers/contexts where the async
// Clipboard API silently rejects (page not focused, stricter permission
// policies) — falls back to the legacy execCommand path instead of failing
// with zero visible feedback.
function _copyToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
        return navigator.clipboard.writeText(text).catch(() => _copyViaExecCommand(text));
    }
    return _copyViaExecCommand(text);
}

function _copyViaExecCommand(text) {
    return new Promise((resolve, reject) => {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        try {
            const ok = document.execCommand('copy');
            document.body.removeChild(ta);
            ok ? resolve() : reject(new Error('execCommand copy failed'));
        } catch (e) {
            document.body.removeChild(ta);
            reject(e);
        }
    });
}

function copyTranscriptText(nodeId, btn) {
    const node = _getDetailNode(nodeId);
    if (!node) {
        showToast('Could not find this node — try reopening it', 'error');
        return;
    }
    _copyToClipboard(_buildTranscriptText(node)).then(() => {
        _flashCopied(btn, 'Copy');
    }).catch(() => {
        showToast('Copy failed — your browser blocked clipboard access', 'error');
    });
}

// Flash "Copied!" on the button the user actually clicked, then restore its
// label. Using the passed element avoids brittle title-attribute selectors
// (the Share button's title is "Copy transcript URL", not "Share").
function _flashCopied(btn, originalLabel) {
    if (!btn) return;
    btn.textContent = 'Copied!';
    setTimeout(() => { btn.textContent = originalLabel; }, 2000);
}

function downloadTranscriptMd(nodeId) {
    const url = `/t/${nodeId}`;
    const win = window.open(url, '_blank');
    if (!win) {
        showToast('Popup blocked — opening in this tab instead', 'error');
        window.location.href = url;
    }
}

// Explicit opt-in for the public "Fresh off the canvas" landing board (see
// GET /api/landing/recent-drops) -- status=="done" alone was never a safe
// signal to publish on, since it just means "finished processing," not
// "safe for the public homepage." Every node defaults to shared=false.
async function toggleLandingShare(nodeId, btn) {
    const node = _getDetailNode(nodeId);
    if (!node) {
        showToast('Could not find this node — try reopening it', 'error');
        return;
    }
    const next = !node.shared;
    btn.disabled = true;
    try {
        const res = await apiFetch(`${API_BASE}/nodes/${nodeId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ shared: next }),
        });
        if (!res.ok) throw new Error('request failed');
        const updated = await res.json();
        node.shared = updated.shared;
        btn.classList.toggle('active', updated.shared);
        btn.title = updated.shared ? 'Remove from the public landing page' : 'Feature on the public landing page';
        btn.textContent = updated.shared ? '✓ On landing page' : 'Add to landing page';
        showToast(updated.shared ? 'Added to the public landing page' : 'Removed from the public landing page', 'success');
    } catch (e) {
        showToast('Could not update sharing — try again', 'error');
    } finally {
        btn.disabled = false;
    }
}

// URL-friendly slug for the pretty share URLs (/yt/{id}/{slug}, /s/{id}/{slug}).
// Mirrors _slugify() in backend/app/main.py — decorative only, routes resolve by id.
function _slugify(title) {
    return (title || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60) || 'video';
}

// Public share URL for a node: YouTube videos get the pretty /yt/{video_id}/{slug}
// page; everything else (TikTok/Instagram/web) gets /s/{node.id}/{slug}.
function buildPublicShareUrl(node) {
    const meta = node.metadata || {};
    const slug = _slugify(node.title);
    const path = (node.type === 'youtube' && meta.video_id)
        ? `/yt/${meta.video_id}/${slug}`
        : `/s/${node.id}/${slug}`;
    return `${window.location.origin}${path}`;
}

// Anchored share popover: native mobile share sheet (when available), social
// network share intents, and copy link. Replaces the old shareTranscript(),
// which just copied the raw markdown /t/ link — this shares the real public
// HTML transcript page instead. Only one popover open at a time; closes on
// outside click or Escape.
function openSharePopover(nodeId, btn) {
    document.querySelector('.share-popover')?.remove();

    const node = _getDetailNode(nodeId);
    if (!node) {
        showToast('Could not find this node — try reopening it', 'error');
        return;
    }

    const url = buildPublicShareUrl(node);
    const title = node.title || 'Untitled';

    const networks = [
        { name: 'X', label: 'X', href: `https://twitter.com/intent/tweet?text=${encodeURIComponent(title)}&url=${encodeURIComponent(url)}` },
        { name: 'LinkedIn', label: 'in', href: `https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(url)}` },
        { name: 'Facebook', label: 'f', href: `https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(url)}` },
        { name: 'WhatsApp', label: 'WA', href: `https://wa.me/?text=${encodeURIComponent(title + ' ' + url)}` },
        { name: 'Reddit', label: 'r/', href: `https://www.reddit.com/submit?url=${encodeURIComponent(url)}&title=${encodeURIComponent(title)}` },
    ];

    const popover = document.createElement('div');
    popover.className = 'share-popover';
    popover.innerHTML = `
        ${navigator.share ? `<button class="share-popover-item share-popover-native" data-action="native" type="button">
            <span class="share-popover-icon">&#8599;</span> Share…
        </button>` : ''}
        ${networks.map(n => `
            <a class="share-popover-item" href="${n.href}" target="_blank" rel="noopener" title="Share on ${escapeHtml(n.name)}">
                <span class="share-popover-icon">${escapeHtml(n.label)}</span> ${escapeHtml(n.name)}
            </a>
        `).join('')}
        <button class="share-popover-item" data-action="copy" type="button">
            <span class="share-popover-icon">&#10697;</span> Copy link
        </button>
    `;
    document.body.appendChild(popover);

    // Anchor to the clicked button, flipping left if it would overflow the viewport.
    const rect = btn.getBoundingClientRect();
    const popRect = popover.getBoundingClientRect();
    let left = rect.left + window.scrollX;
    if (left + popRect.width > window.innerWidth - 8) {
        left = Math.max(8, window.innerWidth - popRect.width - 8);
    }
    popover.style.top = `${rect.bottom + 6 + window.scrollY}px`;
    popover.style.left = `${left}px`;

    popover.querySelector('[data-action="native"]')?.addEventListener('click', () => {
        navigator.share({ title, url }).catch(() => {});
        popover.remove();
    });
    // Unlike X/Reddit/WhatsApp, LinkedIn's share-offsite endpoint only accepts
    // a `url` param — it dropped support for prefilling the post text years
    // ago, so "Share your thoughts" always opens blank. Copy the caption to
    // the clipboard as the best available workaround so the user can paste it.
    popover.querySelector('a[title="Share on LinkedIn"]')?.addEventListener('click', () => {
        _copyToClipboard(title).catch(() => {});
        showToast('LinkedIn doesn’t support prefilled post text — caption copied, paste it in', 'info');
    });
    popover.querySelector('[data-action="copy"]').addEventListener('click', () => {
        _copyToClipboard(url).then(() => {
            showToast('Link copied to clipboard', 'info');
            popover.remove();
        }).catch(() => {
            showToast('Copy failed — your browser blocked clipboard access', 'error');
        });
    });

    const closeOnOutside = (e) => {
        if (!popover.contains(e.target) && e.target !== btn) {
            popover.remove();
            document.removeEventListener('click', closeOnOutside, true);
            document.removeEventListener('keydown', closeOnEscape);
        }
    };
    const closeOnEscape = (e) => {
        if (e.key === 'Escape') {
            popover.remove();
            document.removeEventListener('click', closeOnOutside, true);
            document.removeEventListener('keydown', closeOnEscape);
        }
    };
    // Deferred so the click that opened the popover (still bubbling) doesn't
    // immediately trigger closeOnOutside.
    setTimeout(() => {
        document.addEventListener('click', closeOnOutside, true);
        document.addEventListener('keydown', closeOnEscape);
    }, 0);
}

async function deleteNode(nodeId, cardEl) {
    if (!confirm('Delete this node and its connections?')) return;
    try {
        await apiFetch(`${API_BASE}/nodes/${nodeId}`, { method: 'DELETE' });
        cardEl.remove();
        delete nodeElements[nodeId];
        graphData.nodes = graphData.nodes.filter(n => n.id !== nodeId);
        graphData.edges = graphData.edges.filter(e => e.source_id !== nodeId && e.target_id !== nodeId);
        drawEdges(graphData.edges);
        updateEmptyState(graphData.nodes.length);
        // Close detail panel if showing this node
        document.getElementById('nodeDetailPanel').classList.remove('open');
    } catch (e) {
        showToast('Failed to delete node', 'error');
    }
}

// ==================== MOBILE ====================

function isMobile() {
    return window.innerWidth <= 768;
}

// ==================== BILLING ====================

async function openBillingPanel() {
    const isV2 = featureFlags.usage_v2_enabled;
    const status = await apiFetch(`${API_BASE}/billing/status`).then(r => r.json()).catch(() => (
        isV2 ? { tier: 'free', tier_label: 'Free', usage: {} }
             : { plan: 'free', tokens_used: 0, tokens_limit: 100_000, pct_used: 0 }
    ));

    const currentPlan = isV2 ? status.tier : status.plan;
    const planLabel = isV2
        ? (status.tier_label || 'Free')
        : ({ free: 'Free', pro: 'Pro', premium: 'Premium', superadmin: 'Unlimited' }[status.plan] || status.plan);
    const planPrice = { pro: '$9 / month', premium: '$19 / month', core: '$9 / month', operator: '$19 / month' }[currentPlan] || '';
    const isUnlimited = currentPlan === 'superadmin';

    // v2: one bar per category. v1: single token bar (unchanged).
    const usageSectionV2 = () => {
        const rows = Object.entries(status.usage || {}).map(([category, stats]) => {
            const barPct = Math.min(stats.pct, 100);
            const barColor = stats.pct >= 100 ? '#e53e3e' : stats.pct >= 80 ? '#ed8936' : '#BC4128';
            return `
                <div style="margin-bottom:12px;">
                    <div style="display:flex;justify-content:space-between;font-size:12px;color:var(--text-secondary);margin-bottom:4px;">
                        <span>${USAGE_CATEGORY_LABELS[category] || category}</span>
                        <span>${stats.used} / ${stats.limit}</span>
                    </div>
                    <div style="background:var(--border);height:5px;border-radius:3px;overflow:hidden;">
                        <div style="background:${barColor};height:100%;width:${barPct}%;transition:width 0.3s;"></div>
                    </div>
                </div>`;
        }).join('');
        return isUnlimited
            ? `<div style="color:var(--text-secondary);font-size:14px;">Unlimited</div>`
            : (rows || `<div style="color:var(--text-secondary);font-size:14px;">No usage yet this period.</div>`);
    };

    const usageSectionV1 = () => {
        const barPct = isUnlimited ? 0 : Math.min(status.pct_used, 100);
        const barColor = status.pct_used >= 95 ? '#e53e3e' : status.pct_used >= 80 ? '#ed8936' : '#BC4128';
        return isUnlimited
            ? `<div style="color:var(--text-secondary);font-size:14px;">${status.tokens_used.toLocaleString()} used · unlimited</div>`
            : `<div style="color:var(--text);font-size:14px;margin-bottom:8px;">${status.tokens_used.toLocaleString()} / ${status.tokens_limit.toLocaleString()}</div>
               <div style="background:var(--border);height:6px;border-radius:3px;overflow:hidden;">
                   <div style="background:${barColor};height:100%;width:${barPct}%;transition:width 0.3s;"></div>
               </div>
               <div style="color:var(--text-tertiary);font-size:12px;margin-top:6px;">${status.pct_used}% used</div>`;
    };

    // Subscriptions paused for all users, current and future — see
    // api/features.py's billing_enabled flag.
    const upgradeBtn = !featureFlags.billing_enabled ? '' : currentPlan === 'free'
        ? `<button id="billingUpgradePro" style="display:block;width:100%;padding:10px 14px;margin-bottom:8px;background:var(--primary);color:#fff;border:none;border-radius:8px;font-size:14px;cursor:pointer;text-align:left;font-weight:600;">${isV2 ? 'Upgrade to Core — $9/month' : 'Pro — $9/month · 500K tokens'}</button>
           <button id="billingUpgradePremium" style="display:block;width:100%;padding:10px 14px;background:var(--primary);color:#fff;border:none;border-radius:8px;font-size:14px;cursor:pointer;text-align:left;font-weight:600;">${isV2 ? 'Upgrade to Operator — $19/month' : 'Premium — $19/month · 1M tokens'}</button>`
        : (currentPlan === 'pro' || currentPlan === 'core')
        ? `<button id="billingUpgradePremium" style="display:block;width:100%;padding:10px 14px;background:var(--primary);color:#fff;border:none;border-radius:8px;font-size:14px;cursor:pointer;text-align:left;font-weight:600;">${isV2 ? 'Upgrade to Operator — $19/month' : 'Upgrade to Premium — $19/month · 1M tokens'}</button>`
        : '';

    const portalBtn = featureFlags.billing_enabled && ['pro', 'premium', 'core', 'operator'].includes(currentPlan)
        ? `<button id="billingPortal" style="display:block;width:100%;padding:10px 14px;margin-top:8px;background:transparent;color:var(--text-secondary);border:1px solid var(--border);border-radius:8px;font-size:14px;cursor:pointer;text-align:center;">Manage Subscription</button>`
        : '';

    const modal = document.createElement('div');
    modal.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.6);z-index:99999;display:flex;align-items:center;justify-content:center;';
    modal.innerHTML = `
        <div style="background:var(--bg);border:1px solid var(--border);border-radius:12px;padding:28px;width:400px;max-width:92vw;">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:24px;">
                <h3 style="color:var(--text);font-size:17px;margin:0;">Usage & Subscription</h3>
                <button id="billingClose" aria-label="Close" style="background:none;border:none;color:var(--text-tertiary);cursor:pointer;padding:0 4px;"><svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-close"></use></svg></button>
            </div>

            <div style="margin-bottom:24px;">
                <div style="font-size:22px;font-weight:700;color:var(--text);">${planLabel}</div>
                ${planPrice ? `<div style="color:var(--text-secondary);font-size:14px;margin-top:2px;">${planPrice}</div>` : ''}
            </div>

            <div style="margin-bottom:24px;">
                <div style="color:var(--text-secondary);font-size:11px;letter-spacing:0.05em;margin-bottom:8px;">USAGE THIS ${isV2 ? 'PERIOD' : 'MONTH'}</div>
                ${isV2 ? usageSectionV2() : usageSectionV1()}
            </div>

            ${upgradeBtn || portalBtn ? `<div style="margin-bottom:8px;">${upgradeBtn}${portalBtn}</div>` : ''}

            <button id="billingCloseBottom" style="display:block;width:100%;padding:9px 14px;background:transparent;color:var(--text-tertiary);border:1px solid var(--border);border-radius:8px;font-size:13px;cursor:pointer;margin-top:8px;">Close</button>
        </div>
    `;
    document.body.appendChild(modal);

    modal.querySelector('#billingClose').addEventListener('click', () => modal.remove());
    modal.querySelector('#billingCloseBottom').addEventListener('click', () => modal.remove());
    modal.addEventListener('click', e => { if (e.target === modal) modal.remove(); });

    const proBtn = modal.querySelector('#billingUpgradePro');
    if (proBtn) proBtn.addEventListener('click', () => startCheckout('pro'));

    const premBtn = modal.querySelector('#billingUpgradePremium');
    if (premBtn) premBtn.addEventListener('click', () => startCheckout('premium'));

    const portalBtnEl = modal.querySelector('#billingPortal');
    if (portalBtnEl) {
        portalBtnEl.addEventListener('click', async () => {
            portalBtnEl.textContent = 'Opening...';
            portalBtnEl.disabled = true;
            try {
                const r = await apiFetch(`${API_BASE}/billing/portal`, { method: 'POST' });
                const res = await r.json();
                if (res.url) {
                    window.open(res.url, '_blank');
                } else if (res.detail === 'No active subscription') {
                    showToast('No Stripe subscription found — contact support@trytacit.app', 'error');
                } else {
                    showToast(res.detail || 'Failed to open portal', 'error');
                }
            } catch (e) {
                showToast('Failed to open portal', 'error');
            }
            portalBtnEl.textContent = 'Manage Subscription';
            portalBtnEl.disabled = false;
        });
    }
}

async function startCheckout(plan) {
    try {
        const r = await apiFetch(`${API_BASE}/billing/checkout/${plan}`, { method: 'POST' });
        const res = await r.json();
        if (res.url) {
            window.location.href = res.url;
        } else {
            showToast(res.detail || 'Checkout failed — check Stripe config', 'error');
        }
    } catch (e) {
        showToast('Checkout failed', 'error');
        console.error(e);
    }
}

function mobileTab(tab) {
    if (!isMobile()) return;
    document.querySelectorAll('.mobile-tab').forEach(t => t.classList.remove('active'));
    document.querySelector(`[data-tab="${tab}"]`)?.classList.add('active');

    const chatPanel = document.getElementById('chatPanel');
    if (tab === 'chat') {
        chatPanel.classList.add('mobile-visible');
        // Land at the input, not the top of message history — same
        // scroll-to-bottom idiom addMessage() already uses.
        const messages = document.getElementById('messages');
        if (messages) messages.scrollTop = messages.scrollHeight;
        // Focus input
        setTimeout(() => document.getElementById('messageInput')?.focus(), 100);
    } else {
        chatPanel.classList.remove('mobile-visible');
    }
}

async function mobileOpenProfile() {
    // Fetch billing status to show correct options
    const status = await apiFetch(`${API_BASE}/billing/status`).then(r => r.json()).catch(() => ({
        plan: 'free', tokens_used: 0, tokens_limit: 100_000, pct_used: 0
    }));

    const planLabel = { free: 'Free', pro: 'Pro', premium: 'Premium', superadmin: 'Unlimited' }[status.plan] || status.plan;

    // Subscriptions paused for all users, current and future — see
    // api/features.py's billing_enabled flag.
    const billingButtons = !featureFlags.billing_enabled
        ? ''
        : status.plan === 'free'
        ? `<button class="mobile-add-option" id="mobileUpgradeProBtn">⬆️ Upgrade to Pro — $9/month</button>
           <button class="mobile-add-option" id="mobileUpgradePremiumBtn">⬆️ Upgrade to Premium — $19/month</button>`
        : status.plan === 'pro'
        ? `<button class="mobile-add-option" id="mobileUpgradePremiumBtn">⬆️ Upgrade to Premium — $19/month</button>
           <button class="mobile-add-option" id="mobileManageSubBtn">💳 Manage Subscription</button>`
        : status.plan === 'premium'
        ? `<button class="mobile-add-option" id="mobileManageSubBtn">💳 Manage Subscription</button>`
        : '';

    const modal = document.createElement('div');
    modal.className = 'mobile-add-modal';
    modal.innerHTML = `
        <div class="mobile-add-sheet">
            <p style="font-size:14px;color:var(--text-secondary);margin-bottom:4px">Account</p>
            <p style="font-size:12px;color:var(--text-tertiary);margin-bottom:16px">Plan: ${planLabel} · ${Math.round(status.tokens_used/1000)}k / ${Math.round(status.tokens_limit/1000)}k tokens</p>
            <button class="mobile-add-option" id="mobileAccountBtn"><svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-account"></use></svg> My Profile</button>
            ${billingButtons}
            <button class="mobile-add-option" id="mobileSignOutBtn" style="margin-top:8px"><svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-sign-out"></use></svg> Sign Out</button>
        </div>
    `;
    document.body.appendChild(modal);

    modal.querySelector('#mobileAccountBtn').addEventListener('click', () => {
        modal.remove();
        if (window.Clerk) window.Clerk.openUserProfile();
    });

    const upgradeProBtn = modal.querySelector('#mobileUpgradeProBtn');
    if (upgradeProBtn) upgradeProBtn.addEventListener('click', () => { modal.remove(); startCheckout('pro'); });

    const upgradePremiumBtn = modal.querySelector('#mobileUpgradePremiumBtn');
    if (upgradePremiumBtn) upgradePremiumBtn.addEventListener('click', () => { modal.remove(); startCheckout('premium'); });

    const manageSubBtn = modal.querySelector('#mobileManageSubBtn');
    if (manageSubBtn) {
        manageSubBtn.addEventListener('click', async () => {
            modal.remove();
            try {
                const r = await apiFetch(`${API_BASE}/billing/portal`, { method: 'POST' });
                const res = await r.json();
                if (res.url) window.open(res.url, '_blank');
                else showToast(res.detail || 'Failed to open portal', 'error');
            } catch (e) {
                showToast('Failed to open portal', 'error');
            }
        });
    }

    modal.querySelector('#mobileSignOutBtn').addEventListener('click', async () => {
        modal.remove();
        if (confirm('Sign out?')) {
            if (window.Clerk) {
                await window.Clerk.signOut();
            }
        }
    });

    modal.addEventListener('click', e => {
        if (e.target === modal) modal.remove();
    });
}

function mobileShowAdd() {
    if (!isMobile()) return;
    const modal = document.createElement('div');
    modal.className = 'mobile-add-modal';

    const noteLink = featureFlags.notes_enabled
        ? '<button class="mobile-add-switch" data-mode="note">📝 Write a note instead</button>' : '';
    const urlLink = '<button class="mobile-add-switch" data-mode="url">📎 Add a URL instead</button>';

    // URL is the default view — matches desktop, where the primary quick-add
    // is always a URL bar with no intermediate "what do you want to add?"
    // choice. Notes are reachable via the switch link below instead of
    // costing everyone an extra tap for the common case.
    //
    // Explicit close button: the only way out used to be tapping the dimmed
    // backdrop above the sheet, which isn't discoverable — someone who just
    // wants out has no obvious affordance and is stuck looking at an open
    // sheet with nothing to fill in.
    const closeBtn = '<button class="mobile-add-close" type="button" aria-label="Close"><svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-close"></use></svg></button>';
    const urlUI = `
        <div class="mobile-add-sheet">
            <div class="mobile-add-sheet-header">
                <p style="font-size:14px;color:var(--text-secondary)">Add URL to canvas</p>
                ${closeBtn}
            </div>
            <input id="mobileUrlInput" type="url" placeholder="https://..." inputmode="url" autofocus>
            <button id="mobileAddBtn">Add to Canvas</button>
            ${noteLink}
        </div>
    `;

    const noteUI = `
        <div class="mobile-add-sheet">
            <div class="mobile-add-sheet-header">
                <p style="font-size:14px;color:var(--text-secondary)">Write a note</p>
                ${closeBtn}
            </div>
            <input id="mobileNoteTitle" type="text" placeholder="Title (optional)" style="margin-bottom:8px">
            <textarea id="mobileNoteContent" placeholder="Your note..." style="min-height:120px;margin-bottom:12px"></textarea>
            <button id="mobileAddNoteBtn">Save Note</button>
            ${urlLink}
        </div>
    `;

    modal.innerHTML = '<div class="mobile-add-sheet"></div>';
    document.body.appendChild(modal);

    const updateUI = (newMode) => {
        const sheet = modal.querySelector('.mobile-add-sheet');
        if (newMode === 'url') {
            sheet.innerHTML = urlUI.replace(/id="mobile/g, 'id="new-mobile');
            setTimeout(() => modal.querySelector('#new-mobileUrlInput')?.focus(), 100);
            modal.querySelector('#new-mobileAddBtn')?.addEventListener('click', handleAddUrl);
            modal.querySelector('.mobile-add-switch')?.addEventListener('click', () => updateUI('note'));
            modal.querySelector('.mobile-add-close')?.addEventListener('click', () => modal.remove());

            // Best-effort clipboard prefill — mobile has no keyboard paste gesture,
            // so this is the closest equivalent to desktop's paste-on-canvas. Must
            // never block or show an error; permission denial/empty/non-URL clipboard
            // all silently fall back to today's manual-paste behavior.
            if (navigator.clipboard && navigator.clipboard.readText) {
                navigator.clipboard.readText().then(text => {
                    const trimmed = (text || '').trim();
                    if (trimmed.startsWith('http')) {
                        const field = modal.querySelector('#new-mobileUrlInput');
                        if (field && !field.value) field.value = trimmed;
                    }
                }).catch(() => { /* permission denied or unsupported — leave field empty */ });
            }
        } else if (newMode === 'note') {
            sheet.innerHTML = noteUI.replace(/id="mobile/g, 'id="new-mobile');
            setTimeout(() => modal.querySelector('#new-mobileNoteContent')?.focus(), 100);
            modal.querySelector('#new-mobileAddNoteBtn')?.addEventListener('click', handleAddNote);
            modal.querySelector('.mobile-add-switch')?.addEventListener('click', () => updateUI('url'));
            modal.querySelector('.mobile-add-close')?.addEventListener('click', () => modal.remove());
        }
    };

    const handleAddUrl = async () => {
        const url = modal.querySelector('#new-mobileUrlInput')?.value.trim();
        if (!url) return;
        document.getElementById('urlInput').value = url;
        modal.remove();
        await submitUrl();
        mobileTab('canvas');
    };

    const handleAddNote = async () => {
        const title = modal.querySelector('#new-mobileNoteTitle')?.value.trim() || '';
        const content = modal.querySelector('#new-mobileNoteContent')?.value.trim() || '';
        if (!content) return showToast('Note cannot be empty', 'error');

        try {
            const token = await window.Clerk.session.getToken();
            const resp = await fetch('/api/ingest/note', {
                method: 'POST',
                headers: {
                    'Authorization': `Bearer ${token}`,
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ title, content, canvas_x: 300, canvas_y: 300 }),
            });
            if (!resp.ok) {
                const err = await resp.json();
                showToast('Failed to save note: ' + (err.detail || 'Unknown error'), 'error');
                return;
            }
            const node = await resp.json();
            createCard(node);
            graphData.nodes.push(node);
            updateEmptyState(graphData.nodes.length);
            modal.remove();
            showToast('Note saved', 'success');
            loadNotesList();
            mobileTab('canvas');
        } catch (e) {
            showToast('Failed to save note: ' + e.message, 'error');
            console.error('[Tacit] note creation error:', e);
        }
    };

    updateUI('url');

    modal.addEventListener('click', (e) => {
        if (e.target === modal) modal.remove();
    });
}

// ==================== BILLING ====================

// v2 (human-unit) category labels/copy — v1 (token-based) shape has no categories.
const USAGE_CATEGORY_LABELS = {
    save: 'Saves', query: 'Ask Tacit', synthesis: 'AI enrichment', digest: 'Digests', agent_run: 'Agent runs',
};
const USAGE_CATEGORY_CAP_COPY = {
    save: "You've reached your save limit for this billing period.",
    query: "You've reached your Ask Tacit limit for this billing period.",
    synthesis: "You've reached your AI enrichment limit for this billing period — saves still work, just without automatic AI summaries.",
    digest: "You've reached your digest limit for this billing period.",
    agent_run: "You've reached your agent run limit for this billing period.",
};
// Shown once per session per category — avoid nagging on every poll.
const _usageWarnedCategories = new Set();

async function loadUsageMeter() {
    try {
        const res = await apiFetch(`${API_BASE}/billing/status`);
        if (!res.ok) return;
        const data = await res.json();
        const meter = document.getElementById('usageMeter');
        const text = document.getElementById('usageText');

        if (featureFlags.usage_v2_enabled) {
            if (data.tier === 'superadmin') {
                text.textContent = 'Unlimited';
                meter.style.display = 'block';
                meter.style.cursor = 'pointer';
                meter.onclick = () => openBillingPanel();
                meter.classList.remove('near-limit', 'at-limit');
                return;
            }
            const categories = Object.entries(data.usage || {});
            if (!categories.length) { meter.style.display = 'none'; return; }
            // Header pill is compact — show whichever category is closest to its cap.
            // The full per-category breakdown lives in openBillingPanel().
            const [topCategory, topStats] = categories.reduce((a, b) => (b[1].pct > a[1].pct ? b : a));
            text.textContent = `${USAGE_CATEGORY_LABELS[topCategory] || topCategory}: ${Math.round(topStats.pct)}%`;
            meter.style.display = 'block';
            meter.style.cursor = 'pointer';
            meter.onclick = () => openBillingPanel();

            meter.classList.remove('near-limit', 'at-limit');
            if (topStats.pct >= 100) meter.classList.add('at-limit');
            else if (topStats.pct >= 80) meter.classList.add('near-limit');

            // Server computes the warn threshold (80%) — client only renders it,
            // never recomputes the threshold itself, keeping it server-authoritative.
            for (const [category, stats] of categories) {
                if (stats.warn && stats.pct < 100 && !_usageWarnedCategories.has(category)) {
                    _usageWarnedCategories.add(category);
                    showToast(
                        `You're at ${Math.round(stats.pct)}% of your ${(USAGE_CATEGORY_LABELS[category] || category).toLowerCase()} limit this period.`,
                        'error'
                    );
                }
            }
            return;
        }

        // v1 (token-based) shape — unchanged, active while FEATURE_USAGE_V2 is off.
        const pct = data.pct_used || 0;
        const limit = data.tokens_limit || 100000;
        const used = data.tokens_used || 0;
        const formatted = `${Math.round(used / 1000)}k / ${Math.round(limit / 1000)}k`;
        text.textContent = formatted;
        meter.style.display = 'block';
        meter.style.cursor = 'pointer';
        meter.onclick = () => openBillingPanel();

        meter.classList.remove('near-limit', 'at-limit');
        if (pct >= 95) {
            meter.classList.add('at-limit');
        } else if (pct >= 80) {
            meter.classList.add('near-limit');
        }
    } catch (e) {
        console.error('[Tacit] loadUsageMeter error:', e);
    }
}

function show402Modal(category) {
    const isV2 = featureFlags.usage_v2_enabled;
    const title = isV2 ? 'Usage limit reached' : 'Token limit reached';
    const billingOn = featureFlags.billing_enabled;
    const body = isV2
        ? (USAGE_CATEGORY_CAP_COPY[category] || "You've reached your usage limit for this billing period.")
        : billingOn
        ? "You've used your monthly allowance. Upgrade to keep going."
        : "You've used your monthly allowance. It resets next period.";
    const tier1Label = isV2 ? 'Upgrade to Core' : 'Pro — $9/month · 500K tokens';
    const tier2Label = isV2 ? 'Upgrade to Operator' : 'Premium — $19/month · 1M tokens';

    // Subscriptions paused — see api/features.py's billing_enabled flag.
    const upgradeButtons = billingOn ? `
            <button id="modal402Pro" style="display:block;width:100%;padding:11px 14px;margin-bottom:8px;background:var(--primary);color:#fff;border:none;border-radius:8px;font-size:14px;font-weight:600;cursor:pointer;text-align:left;">
                ${tier1Label}
            </button>
            <button id="modal402Premium" style="display:block;width:100%;padding:11px 14px;margin-bottom:16px;background:var(--primary);color:#fff;border:none;border-radius:8px;font-size:14px;font-weight:600;cursor:pointer;text-align:left;">
                ${tier2Label}
            </button>` : '';

    const modal = document.createElement('div');
    modal.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,0.6);display:flex;align-items:center;justify-content:center;z-index:99999;';
    modal.innerHTML = `
        <div style="background:var(--bg);border:1px solid var(--border);border-radius:12px;padding:28px;width:380px;max-width:92vw;">
            <h3 style="color:var(--text);font-size:17px;margin:0 0 8px 0;">${title}</h3>
            <p style="color:var(--text-secondary);font-size:14px;margin:0 0 24px 0;">
                ${body}
            </p>
            ${upgradeButtons}
            <button id="modal402Close" style="display:block;width:100%;padding:9px 14px;background:transparent;color:var(--text-tertiary);border:1px solid var(--border);border-radius:8px;font-size:13px;cursor:pointer;">
                ${billingOn ? 'Maybe later' : 'Close'}
            </button>
        </div>
    `;
    document.body.appendChild(modal);

    // Checkout endpoint's plan param is still "pro"/"premium" internally (unchanged
    // Stripe price IDs, see core/tiers.py) — only the displayed labels say Core/Operator.
    modal.querySelector('#modal402Pro')?.addEventListener('click', () => { modal.remove(); startCheckout('pro'); });
    modal.querySelector('#modal402Premium')?.addEventListener('click', () => { modal.remove(); startCheckout('premium'); });
    modal.querySelector('#modal402Close').addEventListener('click', () => modal.remove());
    modal.addEventListener('click', e => { if (e.target === modal) modal.remove(); });
}

// ==================== CHAT ====================

function initChat() {
    document.getElementById('sendBtn').addEventListener('click', sendMessage);
    document.getElementById('messageInput').addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
    });
    document.getElementById('newChatBtn').addEventListener('click', startNewChat);
    document.getElementById('historyBtn').addEventListener('click', showHistory);
    document.getElementById('backBtn').addEventListener('click', hideHistory);
    document.getElementById('newChatFromHistoryBtn').addEventListener('click', () => {
        startNewChat();
        hideHistory();
    });
    document.getElementById('peopleBtn').addEventListener('click', showPeople);
    document.getElementById('backFromPeopleBtn').addEventListener('click', hidePeople);
    document.getElementById('notesBtn').addEventListener('click', showNotes);
    document.getElementById('backFromNotesBtn').addEventListener('click', hideNotes);
}

function initChatResize() {
    const handle = document.getElementById('chatResizeHandle');
    const panel  = document.getElementById('chatPanel');
    let startX, startW;

    const saved = localStorage.getItem('tacit_chat_width');
    if (saved) { panel.style.width = saved; panel.style.minWidth = saved; }

    handle.addEventListener('mousedown', (e) => {
        startX = e.clientX;
        startW = panel.offsetWidth;
        handle.classList.add('dragging');
        document.body.style.cursor = 'col-resize';
        document.body.style.userSelect = 'none';

        function onMove(e) {
            const w = Math.max(240, Math.min(520, startW + e.clientX - startX));
            panel.style.width = w + 'px';
            panel.style.minWidth = w + 'px';
        }
        function onUp() {
            handle.classList.remove('dragging');
            document.body.style.cursor = '';
            document.body.style.userSelect = '';
            localStorage.setItem('tacit_chat_width', panel.style.width);
            document.removeEventListener('mousemove', onMove);
            document.removeEventListener('mouseup', onUp);
        }
        document.addEventListener('mousemove', onMove);
        document.addEventListener('mouseup', onUp);
        e.preventDefault();
    });
}


async function restoreOrStartSession() {
    const saved = localStorage.getItem(sessionStorageKey());
    if (saved) {
        currentSessionId = saved;
        try {
            const res = await apiFetch(`${API_BASE}/chat/history/${saved}`);
            const data = await res.json();
            if (data.messages && data.messages.length > 0) {
                data.messages.forEach(msg =>
                    addMessage(msg.role, msg.content, false, msg.sources || [])
                );
                return;
            }
        } catch (e) {
            console.error('[Tacit] restore error:', e);
        }
        addWelcomeMessage();
        return;
    }

    // No local session — fall back to most recent conversation on server (cross-device sync)
    try {
        const histRes = await apiFetch(`${API_BASE}/conversations?limit=1`);
        if (histRes.ok) {
            const histData = await histRes.json();
            const convos = histData.conversations || [];
            if (convos.length > 0 && convos[0].message_count > 0) {
                const sessionId = convos[0].session_id;
                currentSessionId = sessionId;
                localStorage.setItem(sessionStorageKey(), currentSessionId);
                const msgRes = await apiFetch(`${API_BASE}/chat/history/${sessionId}`);
                if (msgRes.ok) {
                    const msgData = await msgRes.json();
                    if (msgData.messages && msgData.messages.length > 0) {
                        msgData.messages.forEach(msg =>
                            addMessage(msg.role, msg.content, false, msg.sources || [])
                        );
                        return;
                    }
                }
            }
        }
    } catch (e) {
        console.error('[Tacit] cross-device restore error:', e);
    }

    currentSessionId = generateSessionId();
    localStorage.setItem(sessionStorageKey(), currentSessionId);
    addWelcomeMessage();
}

function startNewChat() {
    currentSessionId = generateSessionId();
    localStorage.setItem(sessionStorageKey(), currentSessionId);
    document.getElementById('messages').innerHTML = '';
    addWelcomeMessage();
}

// ==================== HISTORY ====================

async function showHistory() {
    document.getElementById('chatPanel').classList.add('history-mode');
    await loadConversationHistory();
}

function hideHistory() {
    document.getElementById('chatPanel').classList.remove('history-mode');
}

// ==================== PEOPLE ====================

function showPeople() {
    const panel = document.getElementById('chatPanel');
    panel.classList.remove('history-mode', 'notes-mode');
    panel.classList.add('people-mode');
    loadPeopleList();
}

function hidePeople() {
    document.getElementById('chatPanel').classList.remove('people-mode');
}

function showNotes() {
    const panel = document.getElementById('chatPanel');
    panel.classList.remove('history-mode', 'people-mode');
    panel.classList.add('notes-mode');
    loadNotesList();
}

function hideNotes() {
    document.getElementById('chatPanel').classList.remove('notes-mode');
}

async function loadNotesList() {
    const list = document.getElementById('notesList');
    list.innerHTML = '<div class="notes-loading">Loading…</div>';
    try {
        const res = await apiFetch('/api/notes');
        const data = await res.json();
        const notes = data.notes || [];
        if (!notes.length) {
            list.innerHTML = '<div class="notes-empty">No notes yet.<br>Paste text in chat to create one.</div>';
            return;
        }
        list.innerHTML = notes.map(buildNoteCard).join('');
        list.querySelectorAll('.note-delete-btn').forEach(btn => {
            btn.addEventListener('click', async e => {
                e.stopPropagation();
                const card = btn.closest('[data-note-id]');
                const id = card.dataset.noteId;
                btn.disabled = true;
                try {
                    const r = await apiFetch(`/api/nodes/${encodeURIComponent(id)}`, { method: 'DELETE' });
                    if (r.ok) {
                        card.remove();
                        if (!list.querySelector('.note-card')) {
                            list.innerHTML = '<div class="notes-empty">No notes yet.<br>Paste text in chat to create one.</div>';
                        }
                    } else {
                        btn.disabled = false;
                        showToast('Could not delete note', 'error');
                    }
                } catch {
                    btn.disabled = false;
                    showToast('Could not delete note', 'error');
                }
            });
        });
    } catch {
        list.innerHTML = '<div class="notes-empty">Failed to load notes.</div>';
    }
}

function buildNoteCard(n) {
    const date = n.created_at ? new Date(n.created_at).toLocaleDateString() : '';
    const isProcessing = n.status === 'processing' || n.status === 'pending';
    const summaryHtml = isProcessing
        ? '<div class="notes-loading" style="padding:4px 0;text-align:left">Processing…</div>'
        : n.summary ? `<div class="note-card-summary">${escapeHtml(n.summary)}</div>` : '';
    const expandHtml = n.content ? `
        <details>
            <summary class="note-card-expand">Show full text</summary>
            <div class="note-card-full">${escapeHtml(n.content)}</div>
        </details>` : '';
    const tags = (n.tags || []).map(t => `<span class="note-card-tag">${escapeHtml(t)}</span>`).join('');
    return `<div class="note-card" data-note-id="${escapeHtml(n.id)}">
        <div class="note-card-header">
            <span class="note-card-title">${escapeHtml(n.title)}</span>
            <button class="note-delete-btn" title="Delete note"><svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-trash"></use></svg></button>
        </div>
        ${date ? `<div class="note-card-date">${date}</div>` : ''}
        ${summaryHtml}
        ${expandHtml}
        ${tags ? `<div class="note-card-tags">${tags}</div>` : ''}
    </div>`;
}

async function loadPeopleList() {
    const list = document.getElementById('peopleList');
    list.innerHTML = '<div class="people-loading">Loading…</div>';
    try {
        const res = await apiFetch(`${API_BASE}/people`);
        const data = await res.json();
        const people = data.people || [];
        if (!people.length) {
            list.innerHTML = '<div class="people-empty">No people recorded yet.<br>Mention someone in chat to add them.</div>';
            return;
        }
        list.innerHTML = people.map(buildPersonCard).join('');
        list.querySelectorAll('.person-delete-btn').forEach(btn => {
            btn.addEventListener('click', async (e) => {
                e.stopPropagation();
                const card = btn.closest('.person-card');
                const personId = card.dataset.personId;
                btn.disabled = true;
                try {
                    const res = await apiFetch(`${API_BASE}/people/${encodeURIComponent(personId)}`, { method: 'DELETE' });
                    if (res.ok) {
                        card.remove();
                        if (!list.querySelector('.person-card')) {
                            list.innerHTML = '<div class="people-empty">No people recorded yet.<br>Mention someone in chat to add them.</div>';
                        }
                    } else {
                        btn.disabled = false;
                        showToast('Could not delete person', 'error');
                    }
                } catch (err) {
                    btn.disabled = false;
                    showToast('Could not delete person', 'error');
                }
            });
        });
    } catch (e) {
        list.innerHTML = '<div class="people-empty">Failed to load people.</div>';
    }
}

function buildPersonCard(p) {
    const meta = [p.role, p.organization].filter(Boolean).join(' · ');
    const relBadge = p.relationship ? `<span class="person-rel">${escapeHtml(p.relationship)}</span>` : '';
    const actions = (p.action_items || []).length
        ? `<div class="person-section-label">Action Items</div>
           <ul class="person-action-items">
             ${p.action_items.map(a => `<li>${escapeHtml(a)}</li>`).join('')}
           </ul>`
        : '';
    const notes = (p.notes || []).slice(-3).reverse().map(n => {
        const text = typeof n === 'string' ? n : (n.text || '');
        const dateStr = (n && n.date) ? new Date(n.date).toLocaleDateString(undefined, {month:'short', day:'numeric'}) : '';
        return `<div class="person-note">
            ${dateStr ? `<div class="person-note-date">${escapeHtml(dateStr)}</div>` : ''}
            ${escapeHtml(text)}
        </div>`;
    }).join('');
    const noteSection = notes ? `<div class="person-section-label">Notes</div>${notes}` : '';
    return `<div class="person-card" data-person-id="${escapeHtml(p.id)}">
        <div class="person-card-header">
            <div class="person-name">${escapeHtml(p.name)}</div>
            <button class="person-delete-btn" title="Remove from memory"><svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-trash"></use></svg></button>
        </div>
        ${meta ? `<div class="person-meta">${escapeHtml(meta)}</div>` : ''}
        ${relBadge}
        ${actions}
        ${noteSection}
    </div>`;
}

async function loadConversationHistory() {
    const list = document.getElementById('historyList');
    list.innerHTML = '<div class="history-loading">Loading…</div>';
    try {
        const res = await apiFetch(`${API_BASE}/conversations`);
        const data = await res.json();
        const convs = data.conversations || [];
        if (convs.length === 0) {
            list.innerHTML = '<div class="history-empty">No conversations yet.<br>Start chatting to build history.</div>';
            return;
        }
        list.innerHTML = buildHistoryHTML(convs);
        list.querySelectorAll('.history-item').forEach(el => {
            el.addEventListener('click', (e) => {
                // Don't load conversation if clicking delete button
                if (e.target.classList.contains('history-item-delete')) return;
                loadConversation(el.dataset.session);
                hideHistory();
            });

            el.querySelector('.history-item-delete').addEventListener('click', async (e) => {
                e.stopPropagation();
                const sessionId = el.dataset.session;
                if (!confirm('Delete this conversation?')) return;

                try {
                    const res = await apiFetch(`${API_BASE}/chat/${encodeURIComponent(sessionId)}`, { method: 'DELETE' });
                    if (res.ok) {
                        el.remove();
                        if (sessionId === currentSessionId) {
                            document.getElementById('messages').innerHTML = '';
                            currentSessionId = null;
                        }
                        // If no conversations left, show empty state
                        if (list.querySelectorAll('.history-item').length === 0) {
                            list.innerHTML = '<div class="history-empty">No conversations yet.<br>Start chatting to build history.</div>';
                        }
                    } else {
                        showToast('Could not delete conversation', 'error');
                    }
                } catch (e) {
                    showToast('Failed to delete conversation: ' + e.message, 'error');
                    console.error('[Tacit] delete conversation error:', e);
                }
            });
        });
    } catch (e) {
        list.innerHTML = '<div class="history-empty">Failed to load history.</div>';
    }
}

function buildHistoryHTML(convs) {
    const startOfToday     = new Date(new Date().setHours(0,0,0,0)).getTime();
    const startOfYesterday = startOfToday - 86400000;
    const startOfWeek      = startOfToday - 6 * 86400000;
    const groups = [
        { label: 'Today',     items: [] },
        { label: 'Yesterday', items: [] },
        { label: 'This week', items: [] },
        { label: 'Older',     items: [] },
    ];
    for (const c of convs) {
        const t = c.last_activity ? new Date(c.last_activity).getTime() : 0;
        if      (t >= startOfToday)     groups[0].items.push(c);
        else if (t >= startOfYesterday) groups[1].items.push(c);
        else if (t >= startOfWeek)      groups[2].items.push(c);
        else                            groups[3].items.push(c);
    }
    return groups.filter(g => g.items.length > 0).map(g => `
        <div class="history-group-label">${g.label}</div>
        ${g.items.map(buildHistoryItem).join('')}
    `).join('');
}

function buildHistoryItem(c) {
    const isActive = c.session_id === currentSessionId;
    const parts = [];
    if (c.last_activity) parts.push(formatRelativeTime(c.last_activity));
    if (c.message_count) parts.push(`${c.message_count} ${c.message_count === 1 ? 'msg' : 'msgs'}`);
    const title = c.title || c.preview || 'Empty conversation';
    return `<div class="history-item${isActive ? ' active' : ''}" data-session="${escapeHtml(c.session_id)}">
        <div class="history-item-content">
            <div class="history-item-title">${escapeHtml(title)}</div>
            <div class="history-item-meta">${parts.join(' · ')}</div>
        </div>
        <button class="history-item-delete" title="Delete conversation"><svg class="tacit-icon" width="16" height="16" aria-hidden="true"><use href="/static/icons.svg#tacit-trash"></use></svg></button>
    </div>`;
}

async function loadConversation(sessionId) {
    currentSessionId = sessionId;
    localStorage.setItem(sessionStorageKey(), sessionId);
    document.getElementById('messages').innerHTML = '';
    try {
        const res = await apiFetch(`${API_BASE}/chat/history/${sessionId}`);
        const data = await res.json();
        if (data.messages && data.messages.length > 0) {
            data.messages.forEach(msg => addMessage(msg.role, msg.content, false, msg.sources || []));
        } else { addWelcomeMessage(); }
    } catch (e) { addWelcomeMessage(); }
}

function formatRelativeTime(iso) {
    const diff = Date.now() - new Date(iso).getTime();
    const m = Math.floor(diff / 60000);
    const h = Math.floor(diff / 3600000);
    const d = Math.floor(diff / 86400000);
    if (m < 1)   return 'just now';
    if (m < 60)  return `${m}m ago`;
    if (h < 24)  return `${h}h ago`;
    if (d === 1) return 'yesterday';
    if (d < 7)   return `${d}d ago`;
    return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

async function sendMessage() {
    const input = document.getElementById('messageInput');
    const message = input.value.trim();
    if (!message) return;

    addMessage('user', message);
    input.value = '';

    const loadingId = addLoadingMessage();

    try {
        const res = await apiFetch(`${API_BASE}/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message, session_id: currentSessionId }),
        });
        if (res.status === 402) {
            removeMessage(loadingId);
            const category = await res.json().then(d => d.detail && d.detail.category).catch(() => null);
            show402Modal(category);
            await loadUsageMeter();
            return;
        }
        if (!res.ok) throw new Error(`Server error: ${res.status}`);
        const data = await res.json();
        removeMessage(loadingId);
        localStorage.setItem(sessionStorageKey(), currentSessionId);
        addMessage('assistant', data.response, false, data.sources || []);

        // Handle canvas actions (e.g. edges created/removed via chat)
        if (data.actions && data.actions.length > 0) {
            let edgesChanged = 0;
            for (const action of data.actions) {
                if (action.type === 'edge_created') {
                    graphData.edges.push({
                        id: action.edge_id,
                        source_id: action.source_id,
                        target_id: action.target_id,
                        label: action.label,
                        strength: 0.8,
                        auto_generated: false
                    });
                    edgesChanged++;
                }
                if (action.type === 'edge_removed') {
                    graphData.edges = graphData.edges.filter(e => e.id !== action.edge_id);
                    edgesChanged++;
                }
                if (action.type === 'node_deleted') {
                    const card = nodeElements[action.node_id];
                    if (card) card.remove();
                    delete nodeElements[action.node_id];
                    graphData.nodes = graphData.nodes.filter(n => n.id !== action.node_id);
                    graphData.edges = graphData.edges.filter(e => e.source_id !== action.node_id && e.target_id !== action.node_id);
                    edgesChanged++;
                    updateEmptyState(graphData.nodes.length);
                }
                if (action.type === 'arrange_canvas') {
                    if (action.mode === 'category') autoArrangeByCategory(); else autoArrangeByDate();
                }
                if (action.type === 'chaos_canvas') {
                    triggerCanvasChaos(action.positions || []);
                }
                if (action.type === 'focus_nodes') {
                    focusCanvasNodes(action.node_ids || []);
                }
                if (action.type === 'duplicate_found') {
                    flagDuplicateOnCanvas(action.node_id);
                }
                if (action.type === 'node_created') {
                    if (nodeElements[action.node_id]) continue;
                    const node = {
                        id: action.node_id,
                        type: action.node_type || 'note',
                        title: action.title,
                        summary: null,
                        thumbnail_url: null,
                        url: null,
                        canvas_x: action.canvas_x,
                        canvas_y: action.canvas_y,
                        status: 'done',
                        tags: [],
                        metadata: {},
                    };
                    createCard(node);
                    graphData.nodes.push(node);
                    updateEmptyState(graphData.nodes.length);
                    pulseToNode(node.id);
                    if (action.node_type === 'note' && document.getElementById('chatPanel').classList.contains('notes-mode')) {
                        setTimeout(loadNotesList, 500);
                    }
                }

                if (action.type === 'ingest_started') {
                    if (nodeElements[action.node_id]) continue;
                    const vp = document.getElementById('canvasViewport');
                    const cx = isMobile() ? 100 + graphData.nodes.length * 10 : (-canvasX + vp.clientWidth / 2) / canvasScale + (Math.random() * 200 - 100);
                    const cy = isMobile() ? 100 + graphData.nodes.length * 10 : (-canvasY + vp.clientHeight / 2) / canvasScale + (Math.random() * 200 - 100);
                    const placeholderNode = {
                        id: action.node_id, type: action.node_type || 'webpage',
                        title: action.title || action.url, summary: null,
                        thumbnail_url: null, url: action.url,
                        canvas_x: cx, canvas_y: cy, status: 'processing',
                        tags: [], metadata: {},
                    };
                    createCard(placeholderNode);
                    graphData.nodes.push(placeholderNode);
                    updateEmptyState(graphData.nodes.length);
                    pulseToNode(placeholderNode.id);
                    pollNodeStatus(action.node_id);
                    if (action.node_type === 'note' && document.getElementById('chatPanel').classList.contains('notes-mode')) {
                        setTimeout(loadNotesList, 500);
                    }
                }
            }
            if (edgesChanged > 0) {
                drawEdges(graphData.edges);
            }
        }
    } catch (e) {
        removeMessage(loadingId);
        addMessage('assistant', 'Sorry, something went wrong. Please try again.');
        console.error('[Tacit] chat error:', e);
    }
}

function addWelcomeMessage() {
    addMessage('assistant', '**Welcome to Tacit!** Drop any URL above to add it to your canvas — YouTube videos, TikTok, Instagram, or any webpage. I\'ll transcribe, summarize, and connect everything automatically.\n\nYou can also ask me anything about the content in your canvas.');
}

function addMessage(role, content, isLoading = false, sources = []) {
    const container = document.getElementById('messages');
    const msgDiv = document.createElement('div');
    msgDiv.className = `message ${role}`;
    const id = 'msg-' + Date.now() + '-' + Math.random().toString(36).substr(2, 9);
    msgDiv.id = id;

    const bubble = document.createElement('div');
    bubble.className = 'message-bubble';

    if (isLoading) {
        bubble.innerHTML = '<div class="loading-dots"><span></span><span></span><span></span></div>';
    } else if (role === 'assistant' && typeof marked !== 'undefined') {
        bubble.innerHTML = marked.parse(content);
    } else {
        bubble.textContent = content;
    }

    msgDiv.appendChild(bubble);

    if (sources && sources.length > 0) {
        const details = document.createElement('details');
        details.className = 'message-sources';
        const summary = document.createElement('summary');
        summary.className = 'sources-label';
        summary.textContent = `Sources (${sources.length})`;
        details.appendChild(summary);
        const chipsDiv = document.createElement('div');
        chipsDiv.className = 'sources-chips';
        chipsDiv.innerHTML = sources.map(s => {
            const title = s.title || s.filename || 'Source';
            const icon = s.type === 'youtube' ? '▶' : s.type === 'node' ? '◉' : s.type === 'document' ? '📄' : '◈';
            return `<span class="source-chip">${icon} ${escapeHtml(title)}</span>`;
        }).join('');
        details.appendChild(chipsDiv);
        msgDiv.appendChild(details);
    }

    container.appendChild(msgDiv);
    container.scrollTop = container.scrollHeight;
    return id;
}

function addLoadingMessage() {
    return addMessage('assistant', '', true);
}

function removeMessage(id) {
    const el = document.getElementById(id);
    if (el) el.remove();
}

// ==================== UI ====================

function initUI() {
    // Logo refresh
    document.querySelector('.header-brand').addEventListener('click', () => {
        location.reload();
    });

    document.getElementById('toggleChatBtn').addEventListener('click', toggleChat);
    document.getElementById('resetViewBtn').addEventListener('click', resetView);
    document.getElementById('toggleCategoryBtn').addEventListener('click', toggleCategory);
    document.getElementById('closeDetailBtn').addEventListener('click', () => {
        document.getElementById('nodeDetailPanel').classList.remove('open');
    });

    // Empty state buttons
    document.getElementById('startTourBtn').addEventListener('click', showTour);
    document.getElementById('skipTourBtn').addEventListener('click', () => {
        document.getElementById('emptyState').style.display = 'none';
    });
    document.getElementById('exampleUrlBtn').addEventListener('click', () => {
        document.getElementById('emptyState').style.display = 'none';
        const urlInput = document.getElementById('urlInput');
        urlInput.value = 'https://www.youtube.com/watch?v=aircAruvnKk';
        document.getElementById('ingestBtn').click();
    });

    // Tour modal
    document.querySelector('.tour-close').addEventListener('click', closeTour);
    document.querySelector('.tour-btn-prev').addEventListener('click', () => {
        if (currentTourStep > 0) {
            currentTourStep--;
            updateTourStep();
        }
    });
    document.querySelector('.tour-btn-next').addEventListener('click', () => {
        if (currentTourStep < TOUR_STEPS.length - 1) {
            currentTourStep++;
            updateTourStep();
        }
    });

    // Bulk add
    document.getElementById('bulkAddBtn').addEventListener('click', showBulkAddModal);

    // Search
    document.getElementById('searchToggleBtn').addEventListener('click', () => {
        const bar = document.getElementById('headerSearchBar');
        bar.classList.toggle('open');
        if (bar.classList.contains('open')) {
            document.getElementById('canvasSearchInput').focus();
        } else {
            document.getElementById('canvasSearchInput').value = '';
            clearSearchFilter();
        }
    });
    document.getElementById('canvasSearchInput').addEventListener('input', e => {
        filterBySearch(e.target.value);
    });
    document.getElementById('searchClearBtn').addEventListener('click', () => {
        document.getElementById('canvasSearchInput').value = '';
        clearSearchFilter();
        document.getElementById('headerSearchBar').classList.remove('open');
    });
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape' && activeSearch) {
            document.getElementById('canvasSearchInput').value = '';
            clearSearchFilter();
            document.getElementById('headerSearchBar').classList.remove('open');
        }
    });
}

function toggleChat() {
    document.getElementById('chatPanel').classList.toggle('collapsed');
}

const TOUR_STEPS = [
    {
        title: "Drop any URL",
        text: "Paste a YouTube video, TikTok, article, tweet, or any webpage into the bar at the top — then hit Add to Canvas.\n\nTacit fetches it, transcribes video and audio, writes a summary, and places it as a card. No copy-paste, no manual tagging."
    },
    {
        title: "Cards connect automatically",
        text: "Once you have a few cards, Tacit draws threads between them based on meaning — not tags you maintain.\n\nYou'll see lines on the canvas linking related ideas. The more you add, the richer the map gets."
    },
    {
        title: "Ask anything",
        text: "The chat panel on the left is connected to everything on your canvas.\n\nAsk: \"What did Karpathy say about agents?\" or \"Summarize what I have about pricing.\"\n\nTacit searches across all your cards, answers in plain language, and shows the exact source."
    },
    {
        title: "Organize when you need to",
        text: "Click Tags in the header to filter by category.\n\nClick ⌕ to search by title, tag, or content as you type.\n\nType 'arrange' in chat to sort your canvas into a clean grid — or 'chaos' if you're feeling it."
    },
    {
        title: "Paste your first URL",
        text: "That's the whole thing. Paste a link, watch it land as a card, ask a question about it.\n\nMost people start with a YouTube video they've been meaning to watch, or an article they already saved somewhere else."
    }
];

let currentTourStep = 0;

function showTour() {
    currentTourStep = 0;
    updateTourStep();
    document.getElementById('tourModal').style.display = 'flex';
}

function updateTourStep() {
    const step = TOUR_STEPS[currentTourStep];
    document.getElementById('tourTitle').textContent = step.title;
    document.getElementById('tourText').textContent = step.text;
    document.getElementById('tourStep').textContent = `${currentTourStep + 1} / ${TOUR_STEPS.length}`;

    const prevBtn = document.querySelector('.tour-btn-prev');
    const nextBtn = document.querySelector('.tour-btn-next');

    prevBtn.disabled = currentTourStep === 0;
    nextBtn.textContent = currentTourStep === TOUR_STEPS.length - 1 ? "Done ✓" : "Next →";

    if (currentTourStep === TOUR_STEPS.length - 1) {
        nextBtn.addEventListener('click', closeTour, { once: true });
    }
}

function closeTour() {
    document.getElementById('tourModal').style.display = 'none';
    document.getElementById('emptyState').style.display = 'none';
}

function updateEmptyState(nodeCount) {
    // Called by live, post-load node-count changes (delete the last node,
    // add the first one, etc.) — always past the initial loading race by
    // the time any of these fire, so this only ever toggles empty <-> ready.
    canvasLoadStatus = nodeCount === 0 ? 'empty' : 'ready';
    renderCanvasLoadStatus();
}

// ==================== CATEGORY SIDEBAR ====================

function initCategorySidebar() {
    document.getElementById('autoArrangeBtn').addEventListener('click', autoArrangeByCategory);
    document.getElementById('autoArrangeByDateBtn').addEventListener('click', autoArrangeByDate);
    document.getElementById('showAllBtn').addEventListener('click', clearCategoryFilter);
}

function toggleCategory() {
    const sidebar = document.getElementById('categorySidebar');
    const isOpening = !sidebar.classList.contains('open');
    sidebar.classList.toggle('open');
    if (isOpening) {
        document.getElementById('nodeDetailPanel').classList.remove('open');
    }
}

async function loadCategories() {
    try {
        const res = await apiFetch(`${API_BASE}/categories`);
        const data = await res.json();
        const list = document.getElementById('categoryList');
        list.innerHTML = '';
        (data.categories || []).forEach(cat => {
            const item = document.createElement('div');
            item.className = 'category-item' + (activeCategory === cat.name ? ' active' : '');
            const color = categoryColor(cat.name);
            item.innerHTML = `<span class="category-dot" style="background:${color}"></span>
                <span class="category-name">${escapeHtml(cat.name)}</span>
                <span class="category-count">${cat.count}</span>`;
            item.addEventListener('click', () => {
                filterByCategory(cat.name);
                autoArrangeByCategory();
            });
            list.appendChild(item);
        });
    } catch (e) {
        console.error('[Tacit] loadCategories error:', e);
    }
}

function filterByCategory(name) {
    if (activeCategory === name) {
        clearCategoryFilter();
        return;
    }
    activeCategory = name;
    for (const [id, card] of Object.entries(nodeElements)) {
        if (card.dataset.category === name) {
            card.classList.remove('dimmed');
            card.classList.add('highlighted');
        } else {
            card.classList.add('dimmed');
            card.classList.remove('highlighted');
        }
    }
    // Update sidebar active state
    document.querySelectorAll('.category-item').forEach(el => {
        el.classList.toggle('active', el.querySelector('.category-name').textContent === name);
    });
    drawEdges(graphData.edges); // edges will respect dimmed state
}

function clearCategoryFilter() {
    activeCategory = null;
    for (const card of Object.values(nodeElements)) {
        card.classList.remove('dimmed', 'highlighted');
    }
    document.querySelectorAll('.category-item').forEach(el => el.classList.remove('active'));
    drawEdges(graphData.edges);
}

// Locate/open node(s) from chat (e.g. "find my notes on pricing"). Highlights
// every match the same way clicking a category does, and opens the first one.
function focusCanvasNodes(nodeIds) {
    if (!nodeIds || nodeIds.length === 0) return;
    clearCategoryFilter();
    const idSet = new Set(nodeIds);
    for (const [id, card] of Object.entries(nodeElements)) {
        if (idSet.has(id)) {
            card.classList.remove('dimmed');
            card.classList.add('highlighted');
        } else {
            card.classList.add('dimmed');
            card.classList.remove('highlighted');
        }
    }
    drawEdges(graphData.edges);

    const firstNode = graphData.nodes.find(n => n.id === nodeIds[0]);
    if (firstNode) {
        scrollToNode(firstNode);
        openDetail(nodeIds[0]);
    }
}

function filterBySearch(query) {
    activeSearch = query;
    const q = query.toLowerCase().trim();
    if (!q) { clearSearchFilter(); return; }
    for (const [id, card] of Object.entries(nodeElements)) {
        const node = graphData.nodes.find(n => n.id === id);
        if (!node) continue;
        const hit =
            (node.title || '').toLowerCase().includes(q) ||
            (node.summary || '').toLowerCase().includes(q) ||
            (node.url || '').toLowerCase().includes(q) ||
            ((node.metadata && node.metadata.category) || '').toLowerCase().includes(q) ||
            (node.tags || []).some(t => t.toLowerCase().includes(q));
        card.classList.toggle('dimmed', !hit);
        if (hit) card.classList.remove('highlighted');
    }
    drawEdges(graphData.edges);
}

function clearSearchFilter() {
    activeSearch = '';
    for (const card of Object.values(nodeElements)) {
        card.classList.remove('dimmed', 'highlighted');
    }
    drawEdges(graphData.edges);
}

function triggerCanvasChaos(positions) {
    // Add transition class to all cards so they animate smoothly to chaos positions
    Object.values(nodeElements).forEach(card => card.classList.add('card-chaos'));

    positions.forEach(({ id, x, y, rotation }) => {
        const card = nodeElements[id];
        if (!card) return;
        card.style.left = x + 'px';
        card.style.top = y + 'px';
        card.style.transform = `rotate(${rotation}deg)`;
        // Update in-memory graph data
        const node = graphData.nodes.find(n => n.id === id);
        if (node) { node.canvas_x = x; node.canvas_y = y; }
    });

    drawEdges(graphData.edges);

    // Remove transition class after animation completes
    setTimeout(() => {
        Object.values(nodeElements).forEach(card => {
            card.classList.remove('card-chaos');
        });
    }, 1600);

    showToast('🌪 Canvas scattered!', 'success');
}

function autoArrangeByCategory() {
    if (isMobile()) { mobileReorderByCategory(); return; }
    const groups = {};
    graphData.nodes.forEach(node => {
        const cat = (node.metadata && node.metadata.category) || 'Uncategorized';
        if (!groups[cat]) groups[cat] = [];
        groups[cat].push(node);
    });

    const cardW = 280, cardH = 320, gap = 20, colsPerGroup = 3;
    const groupGapY = 60, labelH = 34;
    const colStride = colsPerGroup * (cardW + gap) + 80; // horizontal distance between columns

    const groupNames = Object.keys(groups).sort();
    document.querySelectorAll('.cluster-label').forEach(el => el.remove());

    // Two-column masonry: assign each group to the shorter column (greedy)
    const NUM_COLS = 2;
    const colY = Array(NUM_COLS).fill(60); // current y-cursor per column

    groupNames.forEach(cat => {
        const nodes = groups[cat];
        const rows = Math.ceil(nodes.length / colsPerGroup);

        // Pick the shorter column
        const colIdx = colY[0] <= colY[1] ? 0 : 1;
        const groupX = 60 + colIdx * colStride;
        const groupY = colY[colIdx];

        const label = document.createElement('div');
        label.className = 'cluster-label';
        label.style.left = groupX + 'px';
        label.style.top = groupY + 'px';
        label.style.color = categoryColor(cat);
        label.textContent = cat;
        document.getElementById('canvasSurface').appendChild(label);

        nodes.forEach((node, i) => {
            const nx = groupX + (i % colsPerGroup) * (cardW + gap);
            const ny = groupY + labelH + Math.floor(i / colsPerGroup) * (cardH + gap);
            const card = nodeElements[node.id];
            if (card) {
                card.style.transition = 'left 0.5s ease, top 0.5s ease, transform 0.5s ease';
                card.style.left = nx + 'px';
                card.style.top = ny + 'px';
                card.style.transform = '';
                setTimeout(() => { card.style.transition = ''; }, 600);
                saveNodePositionsBatched(node.id, nx, ny);
            }
        });

        colY[colIdx] += labelH + rows * (cardH + gap) + groupGapY;
    });

    // Zoom to fit all arranged cards
    setTimeout(() => {
        const totalW = 60 + NUM_COLS * colStride;
        const totalH = Math.max(...colY) + 60;
        const vp = document.getElementById('canvasViewport');
        const scaleX = vp.clientWidth / totalW;
        const scaleY = vp.clientHeight / totalH;
        canvasScale = Math.min(scaleX, scaleY, 1.0);
        canvasX = 0;
        canvasY = 0;
        applyTransform();
    }, 620);

    setTimeout(() => drawEdges(graphData.edges), 600);
    showToast('Arranged by category', 'success');
}

function autoArrangeByDate() {
    if (isMobile()) { mobileReorderByDate(); return; }
    document.querySelectorAll('.cluster-label').forEach(el => el.remove()); // clear labels left over from a prior "by category" arrange

    const sorted = [...graphData.nodes].sort((a, b) => new Date(b.created_at) - new Date(a.created_at)); // newest first
    const cardW = 280, cardH = 320, gap = 20, cols = 4;

    sorted.forEach((node, i) => {
        const nx = 60 + (i % cols) * (cardW + gap);
        const ny = 60 + Math.floor(i / cols) * (cardH + gap);
        const card = nodeElements[node.id];
        if (!card) return;
        card.style.transition = 'left 0.5s ease, top 0.5s ease, transform 0.5s ease';
        card.style.left = nx + 'px';
        card.style.top = ny + 'px';
        card.style.transform = '';
        setTimeout(() => { card.style.transition = ''; }, 600);
        saveNodePositionsBatched(node.id, nx, ny);
        node.canvas_x = nx; node.canvas_y = ny;
    });

    setTimeout(() => {
        const rows = Math.ceil(sorted.length / cols);
        const totalW = 60 + cols * (cardW + gap);
        const totalH = 60 + rows * (cardH + gap);
        const vp = document.getElementById('canvasViewport');
        canvasScale = Math.min(vp.clientWidth / totalW, vp.clientHeight / totalH, 1.0);
        canvasX = 0;
        canvasY = 0;
        applyTransform();
    }, 620);

    setTimeout(() => drawEdges(graphData.edges), 600);
    showToast('Arranged by date', 'success');
}

// Mobile has no free-form x/y canvas to reposition -- it's a real DOM-ordered
// flex list (see the max-width:768px CSS on #canvasSurface), so "arrange"
// there means reordering the existing cards in place, not moving them.
// appendChild() on an already-attached element MOVES it rather than
// duplicating it, which is exactly what's needed here.
function mobileReorderByDate() {
    const surface = document.getElementById('canvasSurface');
    [...graphData.nodes]
        .sort((a, b) => new Date(b.created_at) - new Date(a.created_at)) // newest first
        .forEach(node => {
            const card = nodeElements[node.id];
            if (card) surface.appendChild(card);
        });
    document.getElementById('canvasViewport').scrollTop = 0;
    showToast('Ordered by date', 'success');
}

function mobileReorderByCategory() {
    const groups = {};
    graphData.nodes.forEach(node => {
        const cat = (node.metadata && node.metadata.category) || 'Uncategorized';
        (groups[cat] = groups[cat] || []).push(node);
    });
    const surface = document.getElementById('canvasSurface');
    Object.keys(groups).sort().forEach(cat => {
        groups[cat].forEach(node => {
            const card = nodeElements[node.id];
            if (card) surface.appendChild(card);
        });
    });
    document.getElementById('canvasViewport').scrollTop = 0;
    showToast('Grouped by category', 'success');
}

// ==================== PROACTIVE INSIGHTS ====================

async function loadInsights() {
    try {
        const res = await apiFetch(`${API_BASE}/insights`);
        const data = await res.json();
        if (data.total_nodes === 0) return;

        const parts = [`**Welcome back!** Your canvas has **${data.total_nodes} nodes** across **${Object.keys(data.categories).length} categories**.`];

        if (data.new_since_last_visit && data.new_since_last_visit.length > 0) {
            const names = data.new_since_last_visit.slice(0, 3).map(n => `"${n.title}"`).join(', ');
            parts.push(`**New since last visit:** ${names}`);
        }

        if (data.orphan_nodes && data.orphan_nodes.length > 0) {
            parts.push(`**${data.orphan_nodes.length} node${data.orphan_nodes.length > 1 ? 's have' : ' has'} no connections** — ask me to link them.`);
        }

        // Only replace welcome if we have a non-empty canvas
        const messages = document.getElementById('messages');
        const firstMsg = messages.querySelector('.message.assistant');
        if (firstMsg && messages.children.length <= 1) {
            const bubble = firstMsg.querySelector('.message-bubble');
            if (bubble && typeof marked !== 'undefined') {
                bubble.innerHTML = marked.parse(parts.join('\n\n'));
            }
        }
    } catch (e) {
        console.error('[Tacit] loadInsights error:', e);
    }
}

// ==================== HELPERS ====================

function generateSessionId() {
    return `session-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
}

function getTypeIcon(type) {
    const icons = {
        youtube: '▶',
        tiktok: '♪',
        instagram: '◈',
        webpage: '◉',
        note: '✎',
        document: '📄',
        text: '✎',
        image: '🖼',
        podcast: '🎙',
    };
    return icons[type] || '◉';
}

function getDomain(url) {
    try {
        return new URL(url).hostname.replace('www.', '');
    } catch {
        return url.slice(0, 30);
    }
}

function escapeHtml(str) {
    if (!str) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function showToast(msg, type = 'info') {
    const toast = document.getElementById('toast');
    toast.textContent = msg;
    toast.className = `toast toast-${type} show`;
    setTimeout(() => toast.classList.remove('show'), 3500);
}
