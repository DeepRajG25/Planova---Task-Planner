// static/js/notifications.js
/**
 * Planova Header Notification System:
 * - Fetches user notifications and unread badge count
 * - Renders read/unread visual distinction, title, description, and timestamp
 * - Supports marking single notifications or all notifications as read
 */
(function () {
    const state = {
        open: false,
        loadedOnce: false,
        notifications: [],
        unreadCount: 0,
    };

    document.addEventListener('DOMContentLoaded', () => {
        const bellBtn = document.getElementById('notif-bell-btn');
        const dropdown = document.getElementById('notif-dropdown');
        const markAllBtn = document.getElementById('notif-mark-all-btn');
        const wrapper = document.getElementById('notif-wrapper');
        if (!bellBtn || !dropdown || !wrapper) return;

        bellBtn.addEventListener('click', async (e) => {
            e.stopPropagation();
            state.open = !state.open;
            dropdown.style.display = state.open ? 'flex' : 'none';
            bellBtn.setAttribute('aria-expanded', state.open ? 'true' : 'false');
            if (state.open) {
                await fetchNotifications(true);
            }
        });

        if (markAllBtn) {
            markAllBtn.addEventListener('click', async (e) => {
                e.stopPropagation();
                await markAllAsRead();
            });
        }

        document.addEventListener('click', (e) => {
            if (state.open && !wrapper.contains(e.target)) {
                closeDropdown();
            }
        });

        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && state.open) {
                closeDropdown();
            }
        });

        // Initial fetch for badge count, plus periodic background sync
        fetchNotifications(false);
        setInterval(() => fetchNotifications(false), 45_000);
    });

    function closeDropdown() {
        const bellBtn = document.getElementById('notif-bell-btn');
        const dropdown = document.getElementById('notif-dropdown');
        state.open = false;
        if (dropdown) dropdown.style.display = 'none';
        if (bellBtn) bellBtn.setAttribute('aria-expanded', 'false');
    }

    async function fetchNotifications(showLoadingSpinner) {
        const loadingEl = document.getElementById('notif-loading');
        const errorEl = document.getElementById('notif-error');
        const emptyEl = document.getElementById('notif-empty');
        const listEl = document.getElementById('notif-list');

        if (showLoadingSpinner && !state.loadedOnce && loadingEl) {
            loadingEl.style.display = 'block';
        }
        if (errorEl) errorEl.style.display = 'none';

        try {
            const resp = await fetch('/api/notifications/?limit=20');
            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            const data = await resp.json();
            state.notifications = Array.isArray(data.notifications) ? data.notifications : [];
            state.unreadCount = Number(data.unread_count || 0);
            state.loadedOnce = true;
            updateBadge(state.unreadCount);
            renderNotifications(listEl, emptyEl);
        } catch (err) {
            console.error('Failed to load notifications:', err);
            if (errorEl && state.open) errorEl.style.display = 'block';
        } finally {
            if (loadingEl) loadingEl.style.display = 'none';
        }
    }

    function updateBadge(count) {
        const badge = document.getElementById('notif-unread-badge');
        const countLabel = document.getElementById('notif-dropdown-count');
        const markAllBtn = document.getElementById('notif-mark-all-btn');

        if (badge) {
            if (count > 0) {
                badge.textContent = count > 99 ? '99+' : String(count);
                badge.style.display = 'inline-flex';
            } else {
                badge.textContent = '0';
                badge.style.display = 'none';
            }
        }
        if (countLabel) {
            countLabel.textContent = `${count} unread`;
        }
        if (markAllBtn) {
            markAllBtn.disabled = count === 0;
        }
    }

    function renderNotifications(listEl, emptyEl) {
        if (!listEl || !emptyEl) return;
        listEl.innerHTML = '';

        if (!state.notifications.length) {
            emptyEl.style.display = 'block';
            return;
        }
        emptyEl.style.display = 'none';

        state.notifications.forEach((notif) => {
            const li = document.createElement('li');
            li.className = `notif-item ${notif.read ? 'is-read' : 'is-unread'}`;
            li.dataset.id = notif.id;

            const timeStr = formatNotifDateTime(notif.created_at);
            const titleHtml = escapeHtml(notif.title || notif.message || 'Notification');
            const descHtml = notif.description ? `<p class="notif-item-desc">${escapeHtml(notif.description)}</p>` : '';

            li.innerHTML = `
                <div class="notif-item-indicator" aria-hidden="true"></div>
                <div class="notif-item-body">
                    <div class="notif-item-top">
                        <span class="notif-item-title">${titleHtml}</span>
                        <span class="notif-item-cat">${escapeHtml(notif.category || 'system')}</span>
                    </div>
                    ${descHtml}
                    <div class="notif-item-footer">
                        <time class="notif-item-time">${escapeHtml(timeStr)}</time>
                        <div class="notif-item-actions">
                            ${!notif.read ? '<button type="button" class="notif-read-btn">Mark read</button>' : '<span class="notif-read-tag">Read</span>'}
                        </div>
                    </div>
                </div>
            `;

            const readBtn = li.querySelector('.notif-read-btn');
            if (readBtn) {
                readBtn.addEventListener('click', async (e) => {
                    e.stopPropagation();
                    await markSingleRead(notif.id);
                });
            }

            li.addEventListener('click', async () => {
                if (!notif.read) {
                    await markSingleRead(notif.id);
                }
                if (notif.link) {
                    window.location.href = notif.link;
                }
            });

            listEl.appendChild(li);
        });
    }

    async function markSingleRead(notifId) {
        try {
            const resp = await fetch(`/api/notifications/${notifId}/read`, { method: 'PATCH' });
            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            const data = await resp.json();
            state.notifications = state.notifications.map((n) =>
                n.id === notifId ? { ...n, read: true, read_at: data.notification?.read_at || n.read_at } : n
            );
            state.unreadCount = Number(data.unread_count ?? 0);
            updateBadge(state.unreadCount);
            renderNotifications(document.getElementById('notif-list'), document.getElementById('notif-empty'));
        } catch (err) {
            console.error('Failed to mark notification as read:', err);
            if (typeof showToast === 'function') showToast('Could not mark notification as read.', 'error');
        }
    }

    async function markAllAsRead() {
        try {
            const resp = await fetch('/api/notifications/mark-all-read', { method: 'POST' });
            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            state.notifications = state.notifications.map((n) => ({ ...n, read: true }));
            state.unreadCount = 0;
            updateBadge(0);
            renderNotifications(document.getElementById('notif-list'), document.getElementById('notif-empty'));
            if (typeof showToast === 'function') showToast('All notifications marked as read.', 'success');
        } catch (err) {
            console.error('Failed to mark all notifications as read:', err);
            if (typeof showToast === 'function') showToast('Could not update notifications.', 'error');
        }
    }

    function formatNotifDateTime(iso) {
        if (!iso) return '';
        const normalized = iso.endsWith('Z') ? iso : `${iso}Z`;
        const d = new Date(normalized);
        if (Number.isNaN(d.getTime())) return iso;
        return d.toLocaleString(undefined, {
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
        });
    }

    function escapeHtml(str) {
        const div = document.createElement('div');
        div.appendChild(document.createTextNode(String(str ?? '')));
        return div.innerHTML;
    }
})();
