// static/js/collabspace_hub.js
(function () {
    function esc(str) {
        return String(str ?? '')
            .replace(/&/g, '&amp;').replace(/</g, '&lt;')
            .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }
    function notify(msg, type = 'info') {
        if (typeof window.showToast === 'function') window.showToast(msg, type);
        else alert(msg);
    }
    function fmtBytes(b) {
        if (!b) return '0 B';
        if (b < 1024) return `${b} B`;
        if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`;
        return `${(b / (1024 * 1024)).toFixed(1)} MB`;
    }
    async function api(url, opts = {}) {
        const resp = await fetch(url, {
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
            ...opts,
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) throw new Error(data.error || `Request failed (${resp.status})`);
        return data;
    }

    function spaceCardHtml(s, discover = false) {
        const initial = esc((s.name || 'S')[0].toUpperCase());
        const tagsHtml = (s.tags || []).slice(0, 3).map((t) => `<span class="cs-pill">#${esc(t)}</span>`).join('');
        let actionHtml = `<a class="btn-primary btn-sm" href="/collabspace/${s.id}">Open Space</a>`;
        if (discover) {
            if (s.is_member) {
                actionHtml = `<a class="btn-secondary btn-sm" href="/collabspace/${s.id}">Joined · Open</a>`;
            } else if (s.join_status === 'Pending') {
                actionHtml = `<button type="button" class="cs-btn-sm" data-cancel-join="${s.id}">Cancel Request</button>`;
            } else {
                actionHtml = `<button type="button" class="btn-primary btn-sm" data-request-join="${s.id}">Request to Join</button>`;
            }
        }
        return `
            <div class="cs-card" style="border-top-color:${esc(s.icon_color || '#7b2cbf')};">
                <div class="cs-card-head">
                    <div style="display:flex;gap:10px;align-items:center;min-width:0;">
                        <span class="cs-avatar-badge" style="background:${esc(s.icon_color || '#7b2cbf')};">${initial}</span>
                        <div style="min-width:0;">
                            <div class="cs-card-title">${esc(s.name)}</div>
                            <span class="cs-pill">${esc(s.category)}</span>
                        </div>
                    </div>
                    <span class="cs-meta">${s.member_count} member${s.member_count === 1 ? '' : 's'}</span>
                </div>
                <p class="cs-meta">${esc(s.description || 'No description provided.')}</p>
                ${tagsHtml ? `<div class="cs-meta">${tagsHtml}</div>` : ''}
                <div style="margin-top:auto;display:flex;justify-content:space-between;align-items:center;gap:8px;padding-top:6px;">
                    ${s.my_role ? `<span class="cs-pill">Role: ${esc(s.my_role)}</span>` : '<span></span>'}
                    ${actionHtml}
                </div>
            </div>`;
    }

    async function loadOverview() {
        try {
            const data = await api('/api/collabspace/overview');
            document.getElementById('cs-stat-spaces').textContent = data.joined_count;
            document.getElementById('cs-stat-tasks').textContent = data.assigned_tasks.length;
            document.getElementById('cs-stat-requests').textContent = data.pending_join_requests;
            document.getElementById('cs-stat-deadlines').textContent = data.upcoming_deadlines.length;

            const annEl = document.getElementById('cs-hub-announcements');
            annEl.innerHTML = data.recent_announcements.length
                ? data.recent_announcements.map((p) => `
                    <li class="cs-list-item">
                        <div>
                            <span class="cs-pill cs-pill-${esc(p.category)}">${esc(p.category)}</span>
                            <strong style="margin-left:6px;">${esc(p.title)}</strong>
                            <div class="cs-meta">${esc(p.space_name)}</div>
                        </div>
                        <a class="cs-btn-sm" href="/collabspace/${p.space_id}?tab=feed">View</a>
                    </li>`).join('')
                : '<li class="cs-empty">No recent announcements yet.</li>';

            const assEl = document.getElementById('cs-hub-assigned');
            assEl.innerHTML = data.assigned_tasks.length
                ? data.assigned_tasks.map((t) => `
                    <li class="cs-list-item">
                        <div>
                            <strong>${esc(t.title)}</strong>
                            <div class="cs-meta">${esc(t.space_name)} · ${esc(t.priority)} · ${esc(t.status)}${t.due_date ? ` · Due ${esc(t.due_date)}` : ''}</div>
                        </div>
                        <a class="cs-btn-sm" href="/collabspace/${t.space_id}?tab=tasks">Open</a>
                    </li>`).join('')
                : '<li class="cs-empty">No shared tasks assigned to you right now.</li>';

            const dlEl = document.getElementById('cs-hub-deadlines');
            dlEl.innerHTML = data.upcoming_deadlines.length
                ? data.upcoming_deadlines.map((t) => `
                    <li class="cs-list-item">
                        <div><strong>${esc(t.title)}</strong><div class="cs-meta">${esc(t.space_name)}</div></div>
                        <span class="cs-pill">${esc(t.due_date || '')}</span>
                    </li>`).join('')
                : '<li class="cs-empty">No upcoming shared deadlines.</li>';

            const actEl = document.getElementById('cs-hub-activity');
            actEl.innerHTML = data.recent_activity.length
                ? data.recent_activity.map((a) => `
                    <li class="cs-list-item">
                        <div><strong>${esc(a.summary)}</strong><div class="cs-meta">${esc(a.space_name)}</div></div>
                    </li>`).join('')
                : '<li class="cs-empty">No recent collaboration activity.</li>';
        } catch (err) {
            notify(err.message, 'error');
        }
    }

    async function loadMySpaces() {
        const grid = document.getElementById('cs-myspaces-grid');
        try {
            const spaces = await api('/api/collabspace/spaces');
            grid.innerHTML = spaces.length
                ? spaces.map((s) => spaceCardHtml(s, false)).join('')
                : '<div class="cs-empty" style="grid-column:1/-1;"><h3>No spaces yet</h3><p>Create a CollabSpace or discover existing groups to join.</p></div>';
        } catch (err) {
            grid.innerHTML = `<div class="cs-empty" style="grid-column:1/-1;">${esc(err.message)}</div>`;
        }
    }

    async function loadDiscover() {
        const grid = document.getElementById('cs-discover-grid');
        const q = document.getElementById('cs-discover-search').value.trim();
        const cat = document.getElementById('cs-discover-category').value;
        try {
            const spaces = await api(`/api/collabspace/discover?q=${encodeURIComponent(q)}&category=${encodeURIComponent(cat)}`);
            grid.innerHTML = spaces.length
                ? spaces.map((s) => spaceCardHtml(s, true)).join('')
                : '<div class="cs-empty" style="grid-column:1/-1;"><h3>No matching spaces found</h3><p>Try a different search or create a new CollabSpace.</p></div>';
        } catch (err) {
            grid.innerHTML = `<div class="cs-empty" style="grid-column:1/-1;">${esc(err.message)}</div>`;
        }
    }

    async function loadFiles() {
        const ul = document.getElementById('cs-all-files-list');
        const q = document.getElementById('cs-files-search').value.trim();
        try {
            const files = await api(`/api/collabspace/files?q=${encodeURIComponent(q)}`);
            ul.innerHTML = files.length
                ? files.map((f) => `
                    <li class="cs-list-item">
                        <div>
                            <strong>${esc(f.original_filename)}</strong>
                            <div class="cs-meta">${esc(f.space_name)} · ${fmtBytes(f.size_bytes)} · Uploaded by ${esc(f.uploader?.full_name || '')}</div>
                        </div>
                        <a class="cs-btn-sm" href="${esc(f.download_url)}">Download</a>
                    </li>`).join('')
                : '<li class="cs-empty">No shared files found in your spaces.</li>';
        } catch (err) {
            ul.innerHTML = `<li class="cs-empty">${esc(err.message)}</li>`;
        }
    }

    function switchTab(tab) {
        document.querySelectorAll('[data-cs-hub-tab]').forEach((btn) => {
            const active = btn.dataset.csHubTab === tab;
            btn.classList.toggle('active', active);
            btn.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        document.getElementById('cs-hub-overview').hidden = tab !== 'overview';
        document.getElementById('cs-hub-myspaces').hidden = tab !== 'myspaces';
        document.getElementById('cs-hub-discover').hidden = tab !== 'discover';
        document.getElementById('cs-hub-files').hidden = tab !== 'files';
        if (tab === 'overview') loadOverview();
        if (tab === 'myspaces') loadMySpaces();
        if (tab === 'discover') loadDiscover();
        if (tab === 'files') loadFiles();
    }

    document.addEventListener('click', async (e) => {
        const reqBtn = e.target.closest('[data-request-join]');
        if (reqBtn) {
            try {
                await api(`/api/collabspace/spaces/${reqBtn.dataset.requestJoin}/join-requests`, { method: 'POST', body: JSON.stringify({}) });
                notify('Join request sent! Waiting for admin approval.', 'success');
                loadDiscover();
            } catch (err) {
                notify(err.message, 'error');
            }
            return;
        }
        const cancelBtn = e.target.closest('[data-cancel-join]');
        if (cancelBtn) {
            try {
                await api(`/api/collabspace/spaces/${cancelBtn.dataset.cancelJoin}/join-requests/cancel`, { method: 'POST' });
                notify('Join request cancelled.', 'info');
                loadDiscover();
            } catch (err) {
                notify(err.message, 'error');
            }
        }
    });

    document.addEventListener('DOMContentLoaded', () => {
        document.querySelectorAll('[data-cs-hub-tab]').forEach((btn) => {
            btn.addEventListener('click', () => switchTab(btn.dataset.csHubTab));
        });
        document.getElementById('cs-discover-btn').addEventListener('click', loadDiscover);
        document.getElementById('cs-discover-category').addEventListener('change', loadDiscover);
        document.getElementById('cs-files-search-btn').addEventListener('click', loadFiles);

        const modal = document.getElementById('cs-create-modal');
        document.getElementById('cs-create-space-btn').addEventListener('click', () => { modal.style.display = 'flex'; });
        document.getElementById('cs-close-create-modal').addEventListener('click', () => { modal.style.display = 'none'; });
        document.getElementById('cs-cancel-create-modal').addEventListener('click', () => { modal.style.display = 'none'; });
        document.getElementById('cs-create-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            try {
                const space = await api('/api/collabspace/spaces', {
                    method: 'POST',
                    body: JSON.stringify({
                        name: document.getElementById('cs-new-name').value.trim(),
                        category: document.getElementById('cs-new-category').value,
                        icon_color: document.getElementById('cs-new-color').value,
                        description: document.getElementById('cs-new-desc').value.trim(),
                        tags: document.getElementById('cs-new-tags').value.trim(),
                        guidelines: document.getElementById('cs-new-guidelines').value.trim(),
                    }),
                });
                notify(`CollabSpace "${space.name}" created!`, 'success');
                window.location.assign(`/collabspace/${space.id}`);
            } catch (err) {
                notify(err.message, 'error');
            }
        });

        loadOverview();
    });
})();
