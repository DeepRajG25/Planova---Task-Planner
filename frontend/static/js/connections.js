// static/js/connections.js
/**
 * Planova People & Connections client:
 * - Find People search by username or display name
 * - Send, accept, decline, and cancel connection requests
 * - My Connections card grid with search, public profile modal, and remove connection
 */
(function () {
    const state = {
        peopleQuery: '',
        connQuery: '',
        peopleTimer: null,
        connTimer: null,
    };

    document.addEventListener('DOMContentLoaded', () => {
        bindEvents();
        loadPeople();
        loadConnectionsOverview();
    });

    function bindEvents() {
        const peopleInput = document.getElementById('people-search-input');
        const connInput = document.getElementById('connections-search-input');
        const closeModal = document.getElementById('close-pub-profile-btn');
        const dismissModal = document.getElementById('dismiss-pub-profile-btn');
        const modal = document.getElementById('public-profile-modal');

        if (peopleInput) {
            peopleInput.addEventListener('input', (e) => {
                state.peopleQuery = e.target.value.trim();
                clearTimeout(state.peopleTimer);
                state.peopleTimer = setTimeout(loadPeople, 220);
            });
        }

        if (connInput) {
            connInput.addEventListener('input', (e) => {
                state.connQuery = e.target.value.trim();
                clearTimeout(state.connTimer);
                state.connTimer = setTimeout(loadConnectionsOverview, 220);
            });
        }

        if (closeModal) closeModal.addEventListener('click', closePublicProfileModal);
        if (dismissModal) dismissModal.addEventListener('click', closePublicProfileModal);
        if (modal) {
            modal.addEventListener('click', (e) => {
                if (e.target === modal) closePublicProfileModal();
            });
        }
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && modal && modal.style.display === 'flex') {
                closePublicProfileModal();
            }
        });
    }

    async function loadPeople() {
        const grid = document.getElementById('people-results-grid');
        const empty = document.getElementById('people-empty-msg');
        const loading = document.getElementById('people-loading');
        if (!grid) return;

        if (loading) loading.style.display = 'block';
        try {
            const params = new URLSearchParams();
            if (state.peopleQuery) params.set('q', state.peopleQuery);
            const resp = await fetch(`/api/connections/search?${params.toString()}`);
            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            const people = await resp.json();
            grid.innerHTML = '';

            if (!people.length) {
                if (empty) empty.style.display = 'block';
                return;
            }
            if (empty) empty.style.display = 'none';
            people.forEach((person) => grid.appendChild(buildPersonCard(person)));
        } catch (err) {
            console.error('Failed to search people:', err);
            showToast('Unable to search Planova users.', 'error');
        } finally {
            if (loading) loading.style.display = 'none';
        }
    }

    async function loadConnectionsOverview() {
        try {
            const params = new URLSearchParams();
            if (state.connQuery) params.set('q', state.connQuery);
            const resp = await fetch(`/api/connections/?${params.toString()}`);
            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            const data = await resp.json();

            renderRequests(data.incoming_requests || [], 'incoming');
            renderRequests(data.outgoing_requests || [], 'outgoing');
            renderConnections(data.connections || []);
        } catch (err) {
            console.error('Failed to load connections:', err);
            showToast('Unable to load connections.', 'error');
        }
    }

    function buildPersonCard(person) {
        const card = document.createElement('article');
        card.className = 'person-card';

        const statusBadge = renderStatusBadge(person.connection_status);
        const actionHtml = renderPersonActionButtons(person);

        card.innerHTML = `
            <div class="person-card-head">
                <img src="${escapeHtml(person.avatar_url)}" alt="${escapeHtml(person.display_name)}" class="person-avatar">
                <div class="person-meta">
                    <div class="person-name-row">
                        <strong class="person-name">${escapeHtml(person.display_name)}</strong>
                        ${statusBadge}
                    </div>
                    <span class="person-username">@${escapeHtml(person.username)}</span>
                    ${person.joined_label ? `<span class="person-sub">Member since ${escapeHtml(person.joined_label)}</span>` : ''}
                </div>
            </div>
            <div class="person-card-actions">
                <button type="button" class="btn-secondary btn-sm view-profile-btn">View Profile</button>
                ${actionHtml}
            </div>
        `;

        bindCardActions(card, person);
        return card;
    }

    function renderRequests(requests, kind) {
        const container = document.getElementById(`${kind}-requests-list`);
        const empty = document.getElementById(`${kind}-empty-msg`);
        const badge = document.getElementById(`${kind}-count-badge`);
        if (!container) return;

        container.innerHTML = '';
        if (badge) badge.textContent = String(requests.length);

        if (!requests.length) {
            if (empty) empty.style.display = 'block';
            return;
        }
        if (empty) empty.style.display = 'none';

        requests.forEach((req) => {
            const person = req.user;
            const row = document.createElement('div');
            row.className = 'person-card person-card-compact';
            const buttons = kind === 'incoming'
                ? `<button type="button" class="btn-primary btn-sm accept-req-btn">Accept</button>
                   <button type="button" class="btn-secondary btn-sm decline-req-btn">Decline</button>`
                : `<button type="button" class="btn-secondary btn-sm cancel-req-btn">Cancel Request</button>`;

            row.innerHTML = `
                <div class="person-card-head">
                    <img src="${escapeHtml(person.avatar_url)}" alt="${escapeHtml(person.display_name)}" class="person-avatar">
                    <div class="person-meta">
                        <div class="person-name-row">
                            <strong class="person-name">${escapeHtml(person.display_name)}</strong>
                            <span class="badge conn-badge-pending">${escapeHtml(req.status)}</span>
                        </div>
                        <span class="person-username">@${escapeHtml(person.username)}</span>
                    </div>
                </div>
                <div class="person-card-actions">
                    <button type="button" class="btn-secondary btn-sm view-profile-btn">Profile</button>
                    ${buttons}
                </div>
            `;

            bindCardActions(row, { ...person, request_id: req.id });
            container.appendChild(row);
        });
    }

    function renderConnections(connections) {
        const grid = document.getElementById('my-connections-grid');
        const empty = document.getElementById('connections-empty-msg');
        const badge = document.getElementById('connections-count-badge');
        if (!grid) return;

        grid.innerHTML = '';
        if (badge) badge.textContent = String(connections.length);

        if (!connections.length) {
            if (empty) {
                empty.textContent = state.connQuery
                    ? 'No connected people match your search.'
                    : 'You have no connections yet. Search above to connect with people.';
                empty.style.display = 'block';
            }
            return;
        }
        if (empty) empty.style.display = 'none';

        connections.forEach((person) => {
            const card = document.createElement('article');
            card.className = 'person-card';
            const dateLabel = person.connected_at ? `Connected ${formatShortDate(person.connected_at)}` : 'Connected';

            card.innerHTML = `
                <div class="person-card-head">
                    <img src="${escapeHtml(person.avatar_url)}" alt="${escapeHtml(person.display_name)}" class="person-avatar">
                    <div class="person-meta">
                        <div class="person-name-row">
                            <strong class="person-name">${escapeHtml(person.display_name)}</strong>
                            <span class="badge conn-badge-connected">Connected</span>
                        </div>
                        <span class="person-username">@${escapeHtml(person.username)}</span>
                        <span class="person-sub">${escapeHtml(dateLabel)}</span>
                    </div>
                </div>
                <div class="person-card-actions">
                    <button type="button" class="btn-secondary btn-sm view-profile-btn">View Profile</button>
                    <button type="button" class="btn-danger btn-sm remove-conn-btn">Remove</button>
                </div>
            `;

            bindCardActions(card, person);
            grid.appendChild(card);
        });
    }

    function renderStatusBadge(status) {
        if (status === 'connected') return '<span class="badge conn-badge-connected">Connected</span>';
        if (status === 'pending_outgoing') return '<span class="badge conn-badge-pending">Request Sent</span>';
        if (status === 'pending_incoming') return '<span class="badge conn-badge-pending">Wants to Connect</span>';
        return '';
    }

    function renderPersonActionButtons(person) {
        if (person.connection_status === 'connected') {
            return '<button type="button" class="btn-danger btn-sm remove-conn-btn">Remove</button>';
        }
        if (person.connection_status === 'pending_outgoing') {
            return '<button type="button" class="btn-secondary btn-sm cancel-req-btn">Cancel Request</button>';
        }
        if (person.connection_status === 'pending_incoming') {
            return `<button type="button" class="btn-primary btn-sm accept-req-btn">Accept</button>
                    <button type="button" class="btn-secondary btn-sm decline-req-btn">Decline</button>`;
        }
        return '<button type="button" class="btn-primary btn-sm connect-btn">Connect</button>';
    }

    function bindCardActions(container, person) {
        const viewBtn = container.querySelector('.view-profile-btn');
        const connectBtn = container.querySelector('.connect-btn');
        const acceptBtn = container.querySelector('.accept-req-btn');
        const declineBtn = container.querySelector('.decline-req-btn');
        const cancelBtn = container.querySelector('.cancel-req-btn');
        const removeBtn = container.querySelector('.remove-conn-btn');

        if (viewBtn) viewBtn.addEventListener('click', () => openPublicProfileModal(person.id));
        if (connectBtn) connectBtn.addEventListener('click', () => sendRequest(person.id));
        if (acceptBtn) acceptBtn.addEventListener('click', () => respondRequest(person.request_id, 'accept'));
        if (declineBtn) declineBtn.addEventListener('click', () => respondRequest(person.request_id, 'decline'));
        if (cancelBtn) cancelBtn.addEventListener('click', () => respondRequest(person.request_id, 'cancel'));
        if (removeBtn) removeBtn.addEventListener('click', () => removeConnection(person));
    }

    async function sendRequest(recipientId) {
        try {
            const resp = await fetch('/api/connections/requests', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ recipient_id: recipientId }),
            });
            const data = await resp.json();
            if (!resp.ok) {
                showToast(data.error || 'Could not send connection request.', 'error');
                return;
            }
            showToast(data.message || 'Connection request sent.', 'success');
            await refreshAll();
        } catch (err) {
            console.error('Send request failed:', err);
            showToast('Could not send connection request.', 'error');
        }
    }

    async function respondRequest(requestId, action) {
        try {
            const resp = await fetch(`/api/connections/requests/${requestId}/${action}`, { method: 'POST' });
            const data = await resp.json();
            if (!resp.ok) {
                showToast(data.error || 'Unable to process request.', 'error');
                return;
            }
            showToast(data.message || 'Request updated.', 'success');
            window.dispatchEvent(new CustomEvent('planova:refreshnotifications'));
            await refreshAll();
        } catch (err) {
            console.error(`Request ${action} failed:`, err);
            showToast('Unable to update request.', 'error');
        }
    }

    async function removeConnection(person) {
        if (!confirm(`Remove ${person.display_name} (@${person.username}) from your connections?`)) return;
        try {
            const resp = await fetch(`/api/connections/${person.id}`, { method: 'DELETE' });
            const data = await resp.json();
            if (!resp.ok) {
                showToast(data.error || 'Unable to remove connection.', 'error');
                return;
            }
            showToast(data.message || 'Connection removed.', 'success');
            await refreshAll();
        } catch (err) {
            console.error('Remove connection failed:', err);
            showToast('Unable to remove connection.', 'error');
        }
    }

    async function openPublicProfileModal(userId) {
        try {
            const resp = await fetch(`/api/connections/users/${userId}`);
            const user = await resp.json();
            if (!resp.ok) {
                showToast(user.error || 'Unable to load public profile.', 'error');
                return;
            }
            document.getElementById('pub-profile-avatar').src = user.avatar_url;
            document.getElementById('pub-profile-name').textContent = user.display_name;
            document.getElementById('pub-profile-username').textContent = `@${user.username}`;
            document.getElementById('pub-profile-badges').innerHTML = renderStatusBadge(user.connection_status);

            const parts = [];
            if (user.joined_label) parts.push(`Member since ${user.joined_label}`);
            if (user.connected_at) parts.push(`Connected ${formatShortDate(user.connected_at)}`);
            document.getElementById('pub-profile-meta').textContent = parts.join(' · ');

            document.getElementById('public-profile-modal').style.display = 'flex';
        } catch (err) {
            console.error('Failed to open public profile:', err);
            showToast('Unable to open public profile.', 'error');
        }
    }

    function closePublicProfileModal() {
        const modal = document.getElementById('public-profile-modal');
        if (modal) modal.style.display = 'none';
    }

    async function refreshAll() {
        await Promise.all([loadPeople(), loadConnectionsOverview()]);
    }

    function formatShortDate(iso) {
        if (!iso) return '';
        const normalized = iso.endsWith('Z') ? iso : `${iso}Z`;
        const d = new Date(normalized);
        if (Number.isNaN(d.getTime())) return iso;
        return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
    }

    function escapeHtml(str) {
        const div = document.createElement('div');
        div.appendChild(document.createTextNode(String(str ?? '')));
        return div.innerHTML;
    }
})();
