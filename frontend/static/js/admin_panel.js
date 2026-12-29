// static/js/admin_panel.js
(function () {
    const state = {
        usersPage: 1,
        auditPage: 1,
        charts: {},
    };

    function esc(s) {
        return String(s ?? '')
            .replace(/&/g, '&amp;').replace(/</g, '&lt;')
            .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }
    function notify(msg, type = 'info') {
        if (typeof window.showToast === 'function') window.showToast(msg, type);
        else alert(msg);
    }
    function fmtBytes(b) {
        if (b === null || b === undefined) return 'Unavailable';
        if (b < 1024) return `${b} B`;
        if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`;
        return `${(b / (1024 * 1024)).toFixed(2)} MB`;
    }
    function fmtDate(iso) {
        if (!iso) return '—';
        return String(iso).slice(0, 10);
    }
    function kpiCard(label, val, sub = '') {
        return `<div class="adm-kpi"><span class="adm-kpi-label">${esc(label)}</span><span class="adm-kpi-val">${esc(val)}</span>${sub ? `<span class="adm-kpi-sub">${esc(sub)}</span>` : ''}</div>`;
    }
    function destroyChart(key) {
        if (state.charts[key]) { state.charts[key].destroy(); delete state.charts[key]; }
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

    async function loadOverview() {
        const data = await api('/api/admin/overview');
        const k = data.kpis;
        const delta = k.new_users_change_pct === null ? 'No prior data' : `${k.new_users_change_pct >= 0 ? '+' : ''}${k.new_users_change_pct}% vs prior 30d`;
        document.getElementById('adm-overview-kpis').innerHTML = [
            kpiCard('Total Users', k.total_users, `${k.new_users_30d} new (30d) · ${delta}`),
            kpiCard('DAU / WAU / MAU', `${k.dau} / ${k.wau} / ${k.mau}`, `${k.inactive_users} inactive`),
            kpiCard('Tasks (Completed)', `${k.total_tasks} (${k.completed_tasks})`, `${k.total_routines} routines`),
            kpiCard('CollabSpaces', k.total_spaces, `${k.total_projects} projects · ${k.total_posts} posts`),
            kpiCard('Shared Tasks', k.total_shared_tasks, `${k.total_files} files uploaded`),
            kpiCard('Pending Reports', k.pending_reports, `${k.suspended_users} suspended accounts`),
            kpiCard('Feedback Entries', k.total_feedback, 'Aggregate ratings'),
            kpiCard('Database', data.database.connected ? 'Connected' : 'Error', data.database.engine),
        ].join('');

        document.getElementById('adm-recent-regs').innerHTML = data.recent_registrations.length
            ? `<table class="adm-table"><thead><tr><th>ID</th><th>User</th><th>Joined</th></tr></thead><tbody>${data.recent_registrations.map((u) => `<tr><td>${u.id}</td><td>${esc(u.full_name)} (@${esc(u.username)})</td><td>${fmtDate(u.created_at)}</td></tr>`).join('')}</tbody></table>`
            : '<p class="subtitle">No registrations yet.</p>';

        document.getElementById('adm-recent-audits').innerHTML = data.recent_audit_logs.length
            ? `<table class="adm-table"><thead><tr><th>Action</th><th>Actor</th><th>Date</th></tr></thead><tbody>${data.recent_audit_logs.map((a) => `<tr><td><span class="adm-badge">${esc(a.action)}</span></td><td>${esc(a.actor)}</td><td>${fmtDate(a.created_at)}</td></tr>`).join('')}</tbody></table>`
            : '<p class="subtitle">No audit events recorded yet.</p>';
    }

    async function loadUsers(page = 1) {
        state.usersPage = page;
        const q = document.getElementById('adm-user-search').value.trim();
        const st = document.getElementById('adm-user-status').value;
        const role = document.getElementById('adm-user-role').value;
        const data = await api(`/api/admin/users?q=${encodeURIComponent(q)}&status=${encodeURIComponent(st)}&role=${encodeURIComponent(role)}&page=${page}`);
        document.getElementById('adm-users-page-info').textContent = `Page ${data.page} of ${data.pages} (${data.total} users)`;
        document.getElementById('adm-users-prev').disabled = data.page <= 1;
        document.getElementById('adm-users-next').disabled = data.page >= data.pages;

        document.getElementById('adm-users-table').innerHTML = data.users.length
            ? `<table class="adm-table"><thead><tr><th>ID</th><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Spaces</th><th>Last Active</th><th>Actions</th></tr></thead><tbody>${data.users.map((u) => `
                <tr>
                    <td>${u.id}</td>
                    <td>${esc(u.full_name)} (@${esc(u.username)})</td>
                    <td>${esc(u.email)}</td>
                    <td><span class="adm-badge">${u.is_admin ? 'Super Admin' : 'User'}</span></td>
                    <td><span class="adm-badge ${u.is_suspended ? 'adm-badge-danger' : 'adm-badge-ok'}">${u.is_suspended ? 'Suspended' : 'Active'}</span></td>
                    <td>${u.joined_spaces}</td>
                    <td>${fmtDate(u.last_active_at || u.last_login_at)}</td>
                    <td style="display:flex;gap:6px;">
                        <button type="button" class="btn-secondary btn-sm" data-view-user="${u.id}">Details</button>
                        ${u.is_suspended
                            ? `<button type="button" class="btn-primary btn-sm" data-reactivate-user="${u.id}">Reactivate</button>`
                            : (!u.is_admin ? `<button type="button" class="btn-danger btn-sm" data-suspend-user="${u.id}">Suspend</button>` : '')}
                    </td>
                </tr>`).join('')}</tbody></table>`
            : '<p class="subtitle">No users match your filters.</p>';
    }

    async function openUserDetail(uid) {
        const data = await api(`/api/admin/users/${uid}`);
        const u = data.user;
        const g = data.usage;
        document.getElementById('adm-user-modal-title').textContent = `${u.full_name} (@${u.username})`;
        document.getElementById('adm-user-modal-body').innerHTML = `
            <p class="subtitle">Email: ${esc(u.email)} · Joined: ${fmtDate(u.created_at)} · Status: ${u.is_suspended ? 'Suspended' : 'Active'}</p>
            <div class="adm-kpi-grid" style="grid-template-columns:repeat(3,minmax(0,1fr));margin-top:8px;">
                ${kpiCard('Logins', g.login_events)}
                ${kpiCard('Tasks (Done)', `${g.tasks_created} (${g.tasks_completed})`)}
                ${kpiCard('Routines', g.routines_created)}
                ${kpiCard('Calendar Events', g.calendar_events)}
                ${kpiCard('Spaces Joined', g.joined_spaces)}
                ${kpiCard('Shared Tasks', `${g.shared_tasks_assigned} (${g.shared_tasks_completed})`)}
            </div>
            <p class="subtitle">Privacy note: Only aggregate counts are visible here. Personal task titles and notes remain private.</p>
            <div class="modal-actions">
                <button type="button" class="btn-secondary btn-sm" data-toggle-admin="${u.id}" data-grant="${u.is_admin ? '0' : '1'}">${u.is_admin ? 'Revoke Super Admin' : 'Grant Super Admin'}</button>
            </div>
        `;
        document.getElementById('adm-user-modal').style.display = 'flex';
    }

    async function loadPlatform() {
        const days = document.getElementById('adm-platform-days').value;
        const data = await api(`/api/admin/analytics/platform?days=${days}`);
        document.getElementById('adm-platform-kpis').innerHTML = [
            kpiCard('New Registrations', data.registrations.total_in_range, `Last ${data.range_days} days`),
            kpiCard('DAU', data.active_users.dau),
            kpiCard('WAU', data.active_users.wau),
            kpiCard('MAU', data.active_users.mau),
        ].join('');
        document.getElementById('adm-retention-note').textContent =
            `Cohort retention: ${data.retention.rate_pct === null ? 'Insufficient cohort history yet' : data.retention.rate_pct + '%'} (${data.retention.returned_after_7d}/${data.retention.cohort_size_30d}). ${data.retention.definition}`;

        destroyChart('growth');
        if (window.Chart) {
            state.charts.growth = new Chart(document.getElementById('admGrowthChart'), {
                type: 'line',
                data: {
                    labels: data.registrations.labels,
                    datasets: [{
                        label: 'New Registrations',
                        data: data.registrations.counts,
                        borderColor: '#7b2cbf',
                        backgroundColor: 'rgba(123, 44, 191, 0.15)',
                        fill: true,
                        tension: 0.25,
                    }],
                },
                options: { responsive: true, maintainAspectRatio: false },
            });
        }
    }

    async function loadFeatures() {
        const data = await api('/api/admin/analytics/features');
        document.getElementById('adm-features-table').innerHTML = `
            <table class="adm-table"><thead><tr><th>Feature</th><th>Total Actions</th><th>Unique Users</th><th>Adoption %</th></tr></thead>
            <tbody>${data.features.map((f) => `<tr><td><strong>${esc(f.feature)}</strong></td><td>${f.actions}</td><td>${f.unique_users}</td><td>${f.adoption_pct}%</td></tr>`).join('')}</tbody></table>`;
        destroyChart('features');
        if (window.Chart) {
            state.charts.features = new Chart(document.getElementById('admFeaturesChart'), {
                type: 'bar',
                data: {
                    labels: data.features.map((f) => f.feature),
                    datasets: [
                        { label: 'Actions', data: data.features.map((f) => f.actions), backgroundColor: '#7b2cbf' },
                        { label: 'Unique Users', data: data.features.map((f) => f.unique_users), backgroundColor: '#0e7490' },
                    ],
                },
                options: { responsive: true, maintainAspectRatio: false },
            });
        }
    }

    async function loadCollabSpace() {
        const data = await api('/api/admin/analytics/collabspace');
        const s = data.stats;
        document.getElementById('adm-cs-kpis').innerHTML = [
            kpiCard('Total Spaces', s.total_spaces, `${s.active_spaces} active · ${s.archived_spaces} archived`),
            kpiCard('Memberships', s.total_memberships, `Avg ${s.avg_members_per_space} per space`),
            kpiCard('Posts & Comments', `${s.total_posts} / ${s.total_comments}`, `${s.total_acknowledgements} acks`),
            kpiCard('Projects & Tasks', `${s.total_projects} / ${s.total_shared_tasks}`, `${s.completed_shared_tasks} completed`),
        ].join('');
        document.getElementById('adm-cs-note').textContent = data.ranking_note;
        document.getElementById('adm-cs-table').innerHTML = data.top_spaces.length
            ? `<table class="adm-table"><thead><tr><th>Space</th><th>Category</th><th>Members</th><th>Posts</th><th>Shared Tasks</th><th>Projects</th><th>Score</th></tr></thead><tbody>${data.top_spaces.map((sp) => `<tr><td><strong>${esc(sp.name)}</strong></td><td>${esc(sp.category)}</td><td>${sp.member_count}</td><td>${sp.post_count}</td><td>${sp.shared_task_count}</td><td>${sp.project_count}</td><td>${sp.activity_score}</td></tr>`).join('')}</tbody></table>`
            : '<p class="subtitle">No CollabSpaces created yet.</p>';
    }

    async function loadProductivity() {
        const data = await api('/api/admin/analytics/productivity');
        document.getElementById('adm-prod-kpis').innerHTML = [
            kpiCard('Personal Tasks', data.tasks.total, `${data.tasks.completion_rate_pct}% complete · ${data.tasks.overdue} overdue`),
            kpiCard('Calendar Events', data.calendar.events_created),
            kpiCard('Scheduler Routines', data.scheduler.routines_created, `${data.scheduler.completion_rate_pct}% occ. complete`),
            kpiCard('Shared Tasks', data.collabspace_tasks.total, `${data.collabspace_tasks.completion_rate_pct}% complete`),
        ].join('');
        destroyChart('priority');
        if (window.Chart) {
            const pd = data.tasks.priority_distribution;
            state.charts.priority = new Chart(document.getElementById('admPriorityChart'), {
                type: 'doughnut',
                data: {
                    labels: Object.keys(pd),
                    datasets: [{ data: Object.values(pd), backgroundColor: ['#ba1830', '#ea580c', '#50606e', '#047f52'] }],
                },
                options: { responsive: true, maintainAspectRatio: false },
            });
        }
    }

    async function loadModeration() {
        const st = document.getElementById('adm-report-status').value;
        const rows = await api(`/api/admin/moderation/reports?status=${encodeURIComponent(st)}`);
        document.getElementById('adm-reports-table').innerHTML = rows.length
            ? `<table class="adm-table"><thead><tr><th>ID</th><th>Space</th><th>Target</th><th>Reason</th><th>Status</th><th>Actions</th></tr></thead><tbody>${rows.map((r) => `
                <tr>
                    <td>#${r.id}</td>
                    <td>${esc(r.space_name)}</td>
                    <td>${esc(r.target_type)} #${r.target_id}</td>
                    <td>${esc(r.reason)}</td>
                    <td><span class="adm-badge">${esc(r.status)}</span></td>
                    <td style="display:flex;gap:6px;">
                        ${r.status === 'Open'
                            ? `<button type="button" class="btn-secondary btn-sm" data-adm-resolve="${r.id}" data-act="dismiss">Dismiss</button>
                               <button type="button" class="btn-danger btn-sm" data-adm-resolve="${r.id}" data-act="hide">Hide</button>`
                            : `<button type="button" class="btn-secondary btn-sm" data-adm-resolve="${r.id}" data-act="restore">Restore</button>`}
                    </td>
                </tr>`).join('')}</tbody></table>`
            : '<p class="subtitle">No moderation reports matching this filter.</p>';
    }

    async function loadMonitoring() {
        const data = await api('/api/admin/monitoring');
        document.getElementById('adm-mon-kpis').innerHTML = [
            kpiCard('Application', data.application.status, 'Error count: unavailable'),
            kpiCard('Database', data.database.connected ? 'Connected' : 'Error', data.database.engine),
            kpiCard('DB Size / Rev', fmtBytes(data.database.size_bytes), data.database.migration_revision || '—'),
            kpiCard('Uploaded Files', data.storage.uploaded_files_count, fmtBytes(data.storage.total_size_bytes)),
        ].join('');
        document.getElementById('adm-mon-note').textContent = data.application.note;
    }

    async function loadAudit(page = 1) {
        state.auditPage = page;
        const data = await api(`/api/admin/audit-logs?page=${page}`);
        document.getElementById('adm-audit-page-info').textContent = `Page ${data.page} of ${data.pages} (${data.total} entries)`;
        document.getElementById('adm-audit-prev').disabled = data.page <= 1;
        document.getElementById('adm-audit-next').disabled = data.page >= data.pages;
        document.getElementById('adm-audit-table').innerHTML = data.logs.length
            ? `<table class="adm-table"><thead><tr><th>ID</th><th>Actor</th><th>Action</th><th>Target</th><th>Reason</th><th>Timestamp</th></tr></thead><tbody>${data.logs.map((l) => `<tr><td>${l.id}</td><td>${esc(l.actor)}</td><td><span class="adm-badge">${esc(l.action)}</span></td><td>${esc(l.target_type || '')} ${l.target_id || ''}</td><td>${esc(l.reason)}</td><td>${esc(String(l.created_at || '').slice(0, 19).replace('T', ' '))}</td></tr>`).join('')}</tbody></table>`
            : '<p class="subtitle">No audit records yet.</p>';
    }

    async function loadBroadcasts() {
        const rows = await api('/api/admin/notifications/broadcasts');
        document.getElementById('adm-broadcasts-table').innerHTML = rows.length
            ? `<table class="adm-table"><thead><tr><th>Title</th><th>Type</th><th>Audience</th><th>By</th><th>Created</th><th>Scheduled</th><th>Status</th><th>Recipients</th><th>Read</th><th>Actions</th></tr></thead><tbody>${rows.map((b) => `
                <tr>
                    <td><strong>${esc(b.title)}</strong></td>
                    <td><span class="adm-badge">${esc(b.notification_type)}</span></td>
                    <td>${esc(b.audience_type)}</td>
                    <td>${esc(b.created_by)}</td>
                    <td>${fmtDate(b.created_at)}</td>
                    <td>${b.scheduled_at ? esc(String(b.scheduled_at).slice(0, 16).replace('T', ' ')) : 'Immediate'}</td>
                    <td><span class="adm-badge ${b.status === 'Sent' ? 'adm-badge-ok' : (b.status === 'Cancelled' ? 'adm-badge-danger' : 'adm-badge-warn')}">${esc(b.status)}</span></td>
                    <td>${b.recipient_count}</td>
                    <td>${b.read_count}</td>
                    <td>${b.status === 'Scheduled' ? `<button type="button" class="btn-danger btn-sm" data-cancel-bc="${b.id}">Cancel</button>` : '—'}</td>
                </tr>`).join('')}</tbody></table>`
            : '<p class="subtitle">No broadcast notifications sent yet.</p>';
    }

    function switchTab(tab) {
        document.querySelectorAll('[data-adm-tab]').forEach((b) => b.classList.toggle('active', b.dataset.admTab === tab));
        ['overview', 'users', 'platform', 'features', 'collabspace', 'productivity', 'moderation', 'notifications', 'monitoring', 'audit'].forEach((t) => {
            const el = document.getElementById(`adm-panel-${t}`);
            if (el) el.hidden = t !== tab;
        });
        if (tab === 'overview') loadOverview();
        if (tab === 'users') loadUsers(1);
        if (tab === 'platform') loadPlatform();
        if (tab === 'features') loadFeatures();
        if (tab === 'collabspace') loadCollabSpace();
        if (tab === 'productivity') loadProductivity();
        if (tab === 'moderation') loadModeration();
        if (tab === 'notifications') loadBroadcasts();
        if (tab === 'monitoring') loadMonitoring();
        if (tab === 'audit') loadAudit(1);
    }

    document.addEventListener('click', async (e) => {
        const vu = e.target.closest('[data-view-user]');
        if (vu) { openUserDetail(vu.dataset.viewUser); return; }

        const susp = e.target.closest('[data-suspend-user]');
        if (susp) {
            const reason = prompt('Enter reason for suspending this account:');
            if (!reason || !reason.trim()) return;
            try {
                await api(`/api/admin/users/${susp.dataset.suspendUser}/suspend`, { method: 'POST', body: JSON.stringify({ reason: reason.trim() }) });
                notify('User suspended.', 'success');
                loadUsers(state.usersPage);
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const react = e.target.closest('[data-reactivate-user]');
        if (react) {
            try {
                await api(`/api/admin/users/${react.dataset.reactivateUser}/reactivate`, { method: 'POST' });
                notify('User reactivated.', 'success');
                loadUsers(state.usersPage);
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const togAdm = e.target.closest('[data-toggle-admin]');
        if (togAdm && confirm('Change Super Admin privileges for this user?')) {
            try {
                await api(`/api/admin/users/${togAdm.dataset.toggleAdmin}/role`, {
                    method: 'PATCH', body: JSON.stringify({ is_admin: togAdm.dataset.grant === '1' }),
                });
                notify('Role updated.', 'success');
                document.getElementById('adm-user-modal').style.display = 'none';
                loadUsers(state.usersPage);
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const resRep = e.target.closest('[data-adm-resolve]');
        if (resRep) {
            try {
                await api(`/api/admin/moderation/reports/${resRep.dataset.admResolve}/resolve`, {
                    method: 'POST', body: JSON.stringify({ action: resRep.dataset.act }),
                });
                notify('Report updated.', 'success');
                loadModeration();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const cancelBc = e.target.closest('[data-cancel-bc]');
        if (cancelBc && confirm('Cancel this scheduled broadcast?')) {
            try {
                await api(`/api/admin/notifications/broadcasts/${cancelBc.dataset.cancelBc}/cancel`, { method: 'POST' });
                notify('Broadcast cancelled.', 'info');
                loadBroadcasts();
            } catch (err) { notify(err.message, 'error'); }
        }
    });

    document.addEventListener('DOMContentLoaded', () => {
        document.querySelectorAll('[data-adm-tab]').forEach((b) => b.addEventListener('click', () => switchTab(b.dataset.admTab)));
        document.getElementById('adm-user-filter-btn').addEventListener('click', () => loadUsers(1));
        document.getElementById('adm-users-prev').addEventListener('click', () => loadUsers(state.usersPage - 1));
        document.getElementById('adm-users-next').addEventListener('click', () => loadUsers(state.usersPage + 1));
        document.getElementById('adm-platform-days').addEventListener('change', loadPlatform);
        document.getElementById('adm-report-status').addEventListener('change', loadModeration);
        document.getElementById('adm-report-refresh').addEventListener('click', loadModeration);
        document.getElementById('adm-audit-refresh').addEventListener('click', () => loadAudit(1));
        document.getElementById('adm-audit-prev').addEventListener('click', () => loadAudit(state.auditPage - 1));
        document.getElementById('adm-audit-next').addEventListener('click', () => loadAudit(state.auditPage + 1));
        document.getElementById('adm-close-user-modal').addEventListener('click', () => { document.getElementById('adm-user-modal').style.display = 'none'; });
        document.getElementById('adm-bc-audience').addEventListener('change', (e) => {
            document.getElementById('adm-bc-selected-wrap').style.display = e.target.value === 'selected' ? 'block' : 'none';
        });
        document.getElementById('adm-bc-refresh').addEventListener('click', loadBroadcasts);
        document.getElementById('adm-broadcast-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            try {
                const payload = {
                    title: document.getElementById('adm-bc-title').value.trim(),
                    message: document.getElementById('adm-bc-message').value.trim(),
                    notification_type: document.getElementById('adm-bc-type').value,
                    priority: document.getElementById('adm-bc-priority').value,
                    audience_type: document.getElementById('adm-bc-audience').value,
                    target_user_ids: document.getElementById('adm-bc-user-ids').value.trim(),
                    action_url: document.getElementById('adm-bc-url').value.trim(),
                    scheduled_at: document.getElementById('adm-bc-schedule').value || '',
                };
                const res = await api('/api/admin/notifications/broadcasts', { method: 'POST', body: JSON.stringify(payload) });
                e.target.reset();
                document.getElementById('adm-bc-selected-wrap').style.display = 'none';
                notify(res.status === 'Scheduled' ? 'Broadcast scheduled!' : `Broadcast delivered (${res.recipient_count} recipients).`, 'success');
                loadBroadcasts();
            } catch (err) {
                notify(err.message, 'error');
            }
        });
        loadOverview();
    });
})();
