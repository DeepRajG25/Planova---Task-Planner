// static/js/collabspace_space.js
(function () {
    const SPACE_ID = window.PLANOVA_COLLABSPACE_ID;
    const OPTS = window.PLANOVA_COLLABSPACE_OPTIONS || {};
    const ROLE_RANK = { member: 1, moderator: 2, admin: 3, owner: 4 };

    const state = {
        space: null,
        myRole: 'member',
        members: [],
        projects: [],
        posts: [],
        tasks: [],
    };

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
    function hasRole(minRole) {
        return (ROLE_RANK[state.myRole] || 0) >= (ROLE_RANK[minRole] || 99);
    }
    async function api(url, opts = {}) {
        const isForm = opts.body instanceof FormData;
        const headers = isForm ? {} : { 'Content-Type': 'application/json' };
        const resp = await fetch(url, { credentials: 'same-origin', headers: { ...headers, ...(opts.headers || {}) }, ...opts });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) throw new Error(data.error || `Request failed (${resp.status})`);
        return data;
    }

    function renderSpaceHeader(space) {
        state.space = space;
        state.myRole = space.my_role || 'member';
        document.getElementById('cs-space-name').textContent = space.name;
        document.getElementById('cs-space-desc').textContent = space.description || '';
        document.getElementById('cs-space-meta').innerHTML = `
            <span class="cs-pill">${esc(space.category)}</span>
            <span class="cs-pill">${space.member_count} member${space.member_count === 1 ? '' : 's'}</span>
            <span class="cs-pill">Your role: ${esc(state.myRole)}</span>
        `;
        document.getElementById('sp-tab-moderation').hidden = !hasRole('moderator');
        document.getElementById('sp-tab-settings').hidden = !hasRole('admin');
        document.getElementById('cs-leave-space-btn').style.display = state.myRole === 'owner' ? 'none' : 'inline-flex';
        document.getElementById('sp-delete-space-btn').style.display = state.myRole === 'owner' ? 'inline-flex' : 'none';

        document.getElementById('sp-set-name').value = space.name || '';
        document.getElementById('sp-set-category').value = space.category || 'General Community';
        document.getElementById('sp-set-desc').value = space.description || '';
        document.getElementById('sp-set-tags').value = space.tags_raw || '';
        document.getElementById('sp-set-guidelines').value = space.guidelines || '';
        document.getElementById('sp-set-allow-tasks').checked = Boolean(space.allow_member_tasks);
        document.getElementById('sp-set-allow-polls').checked = Boolean(space.allow_member_polls);
    }

    function postCardHtml(p) {
        const meta = p.metadata || {};
        const metaBits = [];
        if (meta.subject) metaBits.push(`Subject: ${esc(meta.subject)}`);
        if (meta.deadline) metaBits.push(`Deadline: ${esc(meta.deadline)}`);
        if (meta.exam_date) metaBits.push(`Exam: ${esc(meta.exam_date)}`);
        if (meta.link) metaBits.push(`<a href="${esc(meta.link)}" target="_blank" rel="noopener noreferrer">Open Link</a>`);

        return `
            <article class="cs-post${p.is_pinned ? ' is-pinned' : ''}" data-post-card="${p.id}">
                <div class="cs-card-head">
                    <div>
                        <span class="cs-pill cs-pill-${esc(p.category)}">${esc(p.category)}</span>
                        ${p.is_pinned ? '<span class="cs-pill">📌 Pinned</span>' : ''}
                        <h3 style="margin-top:4px;font-size:16px;">${esc(p.title)}</h3>
                    </div>
                    <span class="cs-meta">${esc(p.author?.full_name || '')}</span>
                </div>
                ${metaBits.length ? `<div class="cs-meta">${metaBits.join(' · ')}</div>` : ''}
                ${p.content ? `<p class="cs-post-body">${esc(p.content)}</p>` : ''}
                <div>
                    <div class="cs-meta" style="margin-bottom:4px;">
                        <span>${p.ack_count} / ${p.total_members} acknowledged (${p.ack_pct}%)</span>
                    </div>
                    <div class="cs-progress"><div style="width:${p.ack_pct}%;"></div></div>
                </div>
                <div class="cs-post-actions">
                    <button type="button" class="cs-btn-sm${p.acked_by_me ? ' is-active' : ''}" data-ack-post="${p.id}">
                        ${p.acked_by_me ? '✓ Acknowledged' : 'Acknowledge'}
                    </button>
                    <button type="button" class="cs-btn-sm" data-toggle-comments="${p.id}">Comments (${p.comment_count})</button>
                    ${p.can_pin ? `<button type="button" class="cs-btn-sm" data-pin-post="${p.id}" data-pinned="${p.is_pinned ? '1' : '0'}">${p.is_pinned ? 'Unpin' : 'Pin'}</button>` : ''}
                    ${p.can_delete ? `<button type="button" class="cs-btn-sm" style="color:var(--danger);" data-delete-post="${p.id}">Delete</button>` : ''}
                    <button type="button" class="cs-btn-sm" data-report-target="post" data-report-id="${p.id}">Report</button>
                </div>
                <div class="cs-comments" id="comments-wrap-${p.id}" hidden></div>
            </article>`;
    }

    async function loadOverview() {
        try {
            const data = await api(`/api/collabspace/spaces/${SPACE_ID}`);
            renderSpaceHeader(data.space);
            document.getElementById('sp-ov-posts').innerHTML = data.recent_posts.length
                ? data.recent_posts.map(postCardHtml).join('')
                : '<div class="cs-empty"><h3>No posts yet</h3><p>Share the first announcement, assignment, or discussion.</p></div>';
            document.getElementById('sp-ov-projects').innerHTML = data.active_projects.length
                ? data.active_projects.map((pr) => `<li class="cs-list-item"><div><strong>${esc(pr.name)}</strong><div class="cs-meta">${esc(pr.status)} · ${pr.progress_pct}% done</div></div></li>`).join('')
                : '<li class="cs-empty">No active projects yet.</li>';
            document.getElementById('sp-ov-tasks').innerHTML = data.pending_tasks.length
                ? data.pending_tasks.map((t) => `<li class="cs-list-item"><div><strong>${esc(t.title)}</strong><div class="cs-meta">${esc(t.priority)} · ${esc(t.status)}</div></div></li>`).join('')
                : '<li class="cs-empty">No pending shared tasks.</li>';
            document.getElementById('sp-ov-activity').innerHTML = data.recent_activity.length
                ? data.recent_activity.map((a) => `<li class="cs-list-item"><div>${esc(a.summary)}</div></li>`).join('')
                : '<li class="cs-empty">No activity logged yet.</li>';
        } catch (err) {
            document.getElementById('cs-space-shell').innerHTML = `<div class="cs-empty"><h3>Access Restricted</h3><p>${esc(err.message)}</p><a class="btn-primary btn-sm" href="/collabspace">Back to CollabSpace</a></div>`;
        }
    }

    async function loadFeed() {
        const cat = document.getElementById('sp-feed-category').value;
        const q = document.getElementById('sp-feed-search').value.trim();
        const posts = await api(`/api/collabspace/spaces/${SPACE_ID}/posts?category=${encodeURIComponent(cat)}&q=${encodeURIComponent(q)}`);
        state.posts = posts;
        document.getElementById('sp-feed-list').innerHTML = posts.length
            ? posts.map(postCardHtml).join('')
            : '<div class="cs-empty"><h3>No matching posts</h3><p>Publish a post or clear filters.</p></div>';
    }

    async function loadComments(postId) {
        const wrap = document.getElementById(`comments-wrap-${postId}`);
        if (!wrap) return;
        const comments = await api(`/api/collabspace/spaces/${SPACE_ID}/posts/${postId}/comments`);
        const itemsHtml = comments.map((c) => `
            <div class="cs-comment">
                <strong>${esc(c.author?.full_name || '')}</strong>: ${esc(c.content)}
                ${(c.replies || []).map((r) => `<div class="cs-comment-reply"><strong>${esc(r.author?.full_name || '')}</strong>: ${esc(r.content)}</div>`).join('')}
                <div class="cs-meta" style="margin-top:4px;">
                    <button type="button" class="cs-btn-sm" data-reply-comment="${c.id}" data-reply-post="${postId}">Reply</button>
                    ${c.can_delete ? `<button type="button" class="cs-btn-sm" style="color:var(--danger);" data-delete-comment="${c.id}" data-comment-post="${postId}">Delete</button>` : ''}
                </div>
            </div>`).join('');
        wrap.innerHTML = `
            ${itemsHtml || '<p class="cs-meta">No comments yet.</p>'}
            <form data-comment-form="${postId}" style="display:flex;gap:6px;margin-top:6px;">
                <input type="text" name="content" placeholder="Write a comment..." required style="flex:1;">
                <button type="submit" class="btn-primary btn-sm">Send</button>
            </form>`;
    }

    async function loadTasks() {
        const status = document.getElementById('sp-task-status-filter').value;
        const priority = document.getElementById('sp-task-priority-filter').value;
        const view = document.getElementById('sp-task-view-mode').value;
        const tasks = await api(`/api/collabspace/spaces/${SPACE_ID}/tasks?status=${encodeURIComponent(status)}&priority=${encodeURIComponent(priority)}`);
        state.tasks = tasks;
        const container = document.getElementById('sp-tasks-container');

        if (!tasks.length) {
            container.innerHTML = '<div class="cs-empty"><h3>No shared tasks</h3><p>Create a shared task to assign work inside this space.</p></div>';
            return;
        }

        if (view === 'kanban') {
            const cols = ['To Do', 'In Progress', 'Completed', 'Cancelled'];
            container.innerHTML = `<div class="cs-kanban">${cols.map((col) => {
                const colTasks = tasks.filter((t) => t.status === col);
                return `<div class="cs-kanban-col"><h4>${esc(col)} (${colTasks.length})</h4>${colTasks.map(taskCardHtml).join('') || '<p class="cs-meta">Empty</p>'}</div>`;
            }).join('')}</div>`;
        } else {
            container.innerHTML = `<ul class="cs-list">${tasks.map((t) => `<li class="cs-list-item" style="flex-wrap:wrap;">${taskCardHtml(t, true)}</li>`).join('')}</ul>`;
        }
    }

    function taskCardHtml(t, inline = false) {
        const statuses = (OPTS.task_statuses || ['To Do', 'In Progress', 'Completed', 'Cancelled'])
            .map((st) => `<option value="${esc(st)}" ${t.status === st ? 'selected' : ''}>${esc(st)}</option>`).join('');
        return `
            <div class="${inline ? '' : 'cs-task-card'}" style="${inline ? 'width:100%;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;' : ''}">
                <div>
                    <strong>${esc(t.title)}</strong>
                    <div class="cs-meta">
                        <span class="cs-pill">${esc(t.priority)}</span>
                        ${t.assignee ? `<span>Assigned: ${esc(t.assignee.full_name)}</span>` : '<span>Unassigned</span>'}
                        ${t.due_date ? `<span>· Due ${esc(t.due_date)}</span>` : ''}
                    </div>
                </div>
                <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
                    <select data-task-status="${t.id}" aria-label="Task status" style="padding:3px 6px;font-size:12px;">${statuses}</select>
                    <button type="button" class="cs-btn-sm" data-add-personal="${t.id}">${t.linked_personal_task_id ? 'In My Tasks' : '+ My Tasks'}</button>
                </div>
            </div>`;
    }

    async function loadProjects() {
        const projects = await api(`/api/collabspace/spaces/${SPACE_ID}/projects`);
        state.projects = projects;
        const grid = document.getElementById('sp-projects-grid');
        grid.innerHTML = projects.length
            ? projects.map((pr) => `
                <div class="cs-card">
                    <div class="cs-card-head">
                        <div class="cs-card-title">${esc(pr.name)}</div>
                        <span class="cs-pill">${esc(pr.status)}</span>
                    </div>
                    <p class="cs-meta">${esc(pr.description || 'No description.')}</p>
                    <div class="cs-meta">${pr.completed_tasks}/${pr.total_tasks} tasks (${pr.progress_pct}%) · ${pr.overdue_tasks} overdue</div>
                    <div class="cs-progress"><div style="width:${pr.progress_pct}%;"></div></div>
                    <div class="cs-meta">Lead: ${esc(pr.lead?.full_name || '—')}${pr.due_date ? ` · Due ${esc(pr.due_date)}` : ''}</div>
                </div>`).join('')
            : '<div class="cs-empty" style="grid-column:1/-1;"><h3>No projects yet</h3><p>Organize multi-step teamwork inside this CollabSpace.</p></div>';

        const projSel = document.getElementById('sp-task-project');
        if (projSel) {
            projSel.innerHTML = '<option value="">No project</option>' + projects.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join('');
        }
    }

    async function loadFiles() {
        const q = document.getElementById('sp-file-search').value.trim();
        const files = await api(`/api/collabspace/spaces/${SPACE_ID}/files?q=${encodeURIComponent(q)}`);
        document.getElementById('sp-files-list').innerHTML = files.length
            ? files.map((f) => `
                <li class="cs-list-item">
                    <div>
                        <strong>${esc(f.original_filename)}</strong>
                        <div class="cs-meta">${fmtBytes(f.size_bytes)} · Uploaded by ${esc(f.uploader?.full_name || '')}</div>
                    </div>
                    <div style="display:flex;gap:6px;">
                        <a class="cs-btn-sm" href="${esc(f.download_url)}">Download</a>
                        <button type="button" class="cs-btn-sm" style="color:var(--danger);" data-delete-file="${f.id}">Delete</button>
                    </div>
                </li>`).join('')
            : '<li class="cs-empty">No files shared in this space yet.</li>';
    }

    async function loadPolls() {
        const polls = await api(`/api/collabspace/spaces/${SPACE_ID}/polls`);
        const grid = document.getElementById('sp-polls-list');
        grid.innerHTML = polls.length
            ? polls.map((p) => `
                <div class="cs-card">
                    <div class="cs-card-head">
                        <div class="cs-card-title">${esc(p.question)}</div>
                        <span class="cs-pill">${p.is_closed ? 'Closed' : 'Open'}</span>
                    </div>
                    <div>
                        ${p.options.map((o) => `
                            <button type="button" class="cs-poll-option${p.my_vote_option_id === o.id ? ' is-selected' : ''}" data-vote-poll="${p.id}" data-vote-opt="${o.id}" ${p.is_closed ? 'disabled' : ''}>
                                <div class="cs-poll-bar" style="width:${o.percentage}%;"></div>
                                <span>${esc(o.text)}</span>
                                <span>${o.votes} (${o.percentage}%)</span>
                            </button>`).join('')}
                    </div>
                    <div class="cs-meta" style="justify-content:space-between;">
                        <span>${p.total_votes} vote${p.total_votes === 1 ? '' : 's'} (anonymous)</span>
                        <div style="display:flex;gap:6px;">
                            ${!p.is_closed && p.my_vote_option_id ? `<button type="button" class="cs-btn-sm" data-withdraw-vote="${p.id}">Withdraw</button>` : ''}
                            ${p.can_close ? `<button type="button" class="cs-btn-sm" data-close-poll="${p.id}">Close Poll</button>` : ''}
                        </div>
                    </div>
                </div>`).join('')
            : '<div class="cs-empty" style="grid-column:1/-1;"><h3>No polls yet</h3><p>Create an anonymous poll to gather group feedback.</p></div>';
    }

    async function loadMembers() {
        const data = await api(`/api/collabspace/spaces/${SPACE_ID}/members`);
        state.members = data.members || [];
        const assigneeSel = document.getElementById('sp-task-assignee');
        if (assigneeSel) {
            assigneeSel.innerHTML = '<option value="">Unassigned</option>' + state.members.map((m) => `<option value="${m.user.id}">${esc(m.user.full_name)} (@${esc(m.user.username)})</option>`).join('');
        }

        const isAdmin = hasRole('admin');
        document.getElementById('sp-pending-requests-wrap').style.display = isAdmin ? 'block' : 'none';
        document.getElementById('sp-invite-wrap').style.display = isAdmin ? 'block' : 'none';

        if (isAdmin) {
            const reqEl = document.getElementById('sp-requests-list');
            reqEl.innerHTML = (data.pending_requests || []).length
                ? data.pending_requests.map((r) => `
                    <li class="cs-list-item">
                        <div><strong>${esc(r.user?.full_name)} (@${esc(r.user?.username)})</strong>${r.message ? `<div class="cs-meta">${esc(r.message)}</div>` : ''}</div>
                        <div style="display:flex;gap:6px;">
                            <button type="button" class="btn-primary btn-sm" data-review-req="${r.id}" data-decision="approve">Approve</button>
                            <button type="button" class="btn-secondary btn-sm" data-review-req="${r.id}" data-decision="reject">Decline</button>
                        </div>
                    </li>`).join('')
                : '<li class="cs-empty">No pending join requests.</li>';
        }

        document.getElementById('sp-members-list').innerHTML = state.members.map((m) => `
            <li class="cs-list-item">
                <div><strong>${esc(m.user.full_name)} (@${esc(m.user.username)})</strong> <span class="cs-pill">${esc(m.role)}</span></div>
                ${isAdmin && m.role !== 'owner' ? `
                    <div style="display:flex;gap:6px;">
                        <select data-member-role="${m.user.id}" aria-label="Member role" style="padding:3px 6px;font-size:12px;">
                            <option value="member" ${m.role === 'member' ? 'selected' : ''}>Member</option>
                            <option value="moderator" ${m.role === 'moderator' ? 'selected' : ''}>Moderator</option>
                            ${state.myRole === 'owner' ? `<option value="admin" ${m.role === 'admin' ? 'selected' : ''}>Admin</option>` : ''}
                        </select>
                        <button type="button" class="cs-btn-sm" style="color:var(--danger);" data-remove-member="${m.user.id}">Remove</button>
                    </div>` : ''}
            </li>`).join('');
    }

    async function loadReports() {
        if (!hasRole('moderator')) return;
        const reports = await api(`/api/collabspace/spaces/${SPACE_ID}/reports`);
        document.getElementById('sp-reports-list').innerHTML = reports.length
            ? reports.map((r) => `
                <li class="cs-list-item">
                    <div>
                        <span class="cs-pill">${esc(r.target_type)} #${r.target_id}</span>
                        <span class="cs-pill">${esc(r.status)}</span>
                        <div style="margin-top:4px;">${esc(r.reason)}</div>
                        <div class="cs-meta">Reported by ${esc(r.reporter?.full_name || '')}</div>
                    </div>
                    ${r.status === 'Open' ? `
                        <div style="display:flex;gap:6px;">
                            <button type="button" class="btn-secondary btn-sm" data-resolve-report="${r.id}" data-action="dismiss">Dismiss</button>
                            <button type="button" class="btn-danger btn-sm" data-resolve-report="${r.id}" data-action="hide">Hide Content</button>
                        </div>` : ''}
                </li>`).join('')
            : '<li class="cs-empty">No reports to review.</li>';
    }

    function switchTab(tab) {
        document.querySelectorAll('[data-sp-tab]').forEach((btn) => {
            btn.classList.toggle('active', btn.dataset.spTab === tab);
        });
        ['overview', 'feed', 'tasks', 'projects', 'files', 'polls', 'members', 'moderation', 'settings'].forEach((t) => {
            const el = document.getElementById(`sp-panel-${t}`);
            if (el) el.hidden = t !== tab;
        });
        if (tab === 'overview') loadOverview();
        if (tab === 'feed') loadFeed();
        if (tab === 'tasks') { loadMembers(); loadProjects(); loadTasks(); }
        if (tab === 'projects') loadProjects();
        if (tab === 'files') loadFiles();
        if (tab === 'polls') loadPolls();
        if (tab === 'members') loadMembers();
        if (tab === 'moderation') loadReports();
    }

    document.addEventListener('click', async (e) => {
        const closeBtn = e.target.closest('[data-close-modal]');
        if (closeBtn) { document.getElementById(closeBtn.dataset.closeModal).style.display = 'none'; return; }

        const ackBtn = e.target.closest('[data-ack-post]');
        if (ackBtn) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/posts/${ackBtn.dataset.ackPost}/acknowledge`, { method: 'POST' });
                loadFeed(); loadOverview();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const pinBtn = e.target.closest('[data-pin-post]');
        if (pinBtn) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/posts/${pinBtn.dataset.pinPost}/pin`, {
                    method: 'POST', body: JSON.stringify({ pin: pinBtn.dataset.pinned !== '1' }),
                });
                loadFeed(); loadOverview();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const delPost = e.target.closest('[data-delete-post]');
        if (delPost && confirm('Delete this post?')) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/posts/${delPost.dataset.deletePost}`, { method: 'DELETE' });
                notify('Post deleted.', 'success');
                loadFeed(); loadOverview();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const togCom = e.target.closest('[data-toggle-comments]');
        if (togCom) {
            const pid = togCom.dataset.toggleComments;
            const wrap = document.getElementById(`comments-wrap-${pid}`);
            wrap.hidden = !wrap.hidden;
            if (!wrap.hidden) loadComments(pid);
            return;
        }
        const replyBtn = e.target.closest('[data-reply-comment]');
        if (replyBtn) {
            const text = prompt('Write your reply:');
            if (!text || !text.trim()) return;
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/posts/${replyBtn.dataset.replyPost}/comments`, {
                    method: 'POST',
                    body: JSON.stringify({ content: text.trim(), parent_comment_id: Number(replyBtn.dataset.replyComment) }),
                });
                loadComments(replyBtn.dataset.replyPost);
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const delCom = e.target.closest('[data-delete-comment]');
        if (delCom && confirm('Delete this comment?')) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/comments/${delCom.dataset.deleteComment}`, { method: 'DELETE' });
                loadComments(delCom.dataset.commentPost);
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const repBtn = e.target.closest('[data-report-target]');
        if (repBtn) {
            const reason = prompt('Reason for reporting this content:');
            if (!reason || !reason.trim()) return;
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/reports`, {
                    method: 'POST',
                    body: JSON.stringify({ target_type: repBtn.dataset.reportTarget, target_id: Number(repBtn.dataset.reportId), reason: reason.trim() }),
                });
                notify('Report submitted for moderation.', 'success');
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const addPers = e.target.closest('[data-add-personal]');
        if (addPers) {
            try {
                const res = await api(`/api/collabspace/spaces/${SPACE_ID}/tasks/${addPers.dataset.addPersonal}/add-to-my-tasks`, { method: 'POST' });
                notify(res.already_added ? 'Already in your personal Tasks.' : 'Added to your personal Tasks!', 'success');
                loadTasks();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const delFile = e.target.closest('[data-delete-file]');
        if (delFile && confirm('Delete this file?')) {
            try {
                await api(`/api/collabspace/files/${delFile.dataset.deleteFile}`, { method: 'DELETE' });
                loadFiles();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const voteOpt = e.target.closest('[data-vote-poll]');
        if (voteOpt) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/polls/${voteOpt.dataset.votePoll}/vote`, {
                    method: 'POST', body: JSON.stringify({ option_id: Number(voteOpt.dataset.voteOpt) }),
                });
                loadPolls();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const withdrawBtn = e.target.closest('[data-withdraw-vote]');
        if (withdrawBtn) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/polls/${withdrawBtn.dataset.withdrawVote}/vote`, {
                    method: 'POST', body: JSON.stringify({ option_id: null }),
                });
                loadPolls();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const closePollBtn = e.target.closest('[data-close-poll]');
        if (closePollBtn) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/polls/${closePollBtn.dataset.closePoll}/close`, { method: 'POST' });
                loadPolls();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const revReq = e.target.closest('[data-review-req]');
        if (revReq) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/join-requests/${revReq.dataset.reviewReq}/${revReq.dataset.decision}`, { method: 'POST' });
                notify(`Request ${revReq.dataset.decision}d.`, 'success');
                loadMembers();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const remMem = e.target.closest('[data-remove-member]');
        if (remMem && confirm('Remove this member?')) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/members/${remMem.dataset.removeMember}`, { method: 'DELETE' });
                loadMembers();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const invBtn = e.target.closest('[data-invite-uid]');
        if (invBtn) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/members/invite`, {
                    method: 'POST', body: JSON.stringify({ user_id: Number(invBtn.dataset.inviteUid), role: 'member' }),
                });
                notify('Member added!', 'success');
                loadMembers();
            } catch (err) { notify(err.message, 'error'); }
            return;
        }
        const resRep = e.target.closest('[data-resolve-report]');
        if (resRep) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/reports/${resRep.dataset.resolveReport}/resolve`, {
                    method: 'POST', body: JSON.stringify({ action: resRep.dataset.action }),
                });
                notify('Report resolved.', 'success');
                loadReports();
            } catch (err) { notify(err.message, 'error'); }
        }
    });

    document.addEventListener('change', async (e) => {
        if (e.target.matches('[data-task-status]')) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/tasks/${e.target.dataset.taskStatus}`, {
                    method: 'PATCH', body: JSON.stringify({ status: e.target.value }),
                });
                loadTasks();
            } catch (err) { notify(err.message, 'error'); }
        }
        if (e.target.matches('[data-member-role]')) {
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/members/${e.target.dataset.memberRole}/role`, {
                    method: 'PATCH', body: JSON.stringify({ role: e.target.value }),
                });
                notify('Role updated.', 'success');
                loadMembers();
            } catch (err) { notify(err.message, 'error'); }
        }
    });

    document.addEventListener('submit', async (e) => {
        if (e.target.matches('[data-comment-form]')) {
            e.preventDefault();
            const pid = e.target.dataset.commentForm;
            const input = e.target.querySelector('input[name="content"]');
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/posts/${pid}/comments`, {
                    method: 'POST', body: JSON.stringify({ content: input.value.trim() }),
                });
                input.value = '';
                loadComments(pid);
            } catch (err) { notify(err.message, 'error'); }
        }
    });

    document.addEventListener('DOMContentLoaded', async () => {
        document.querySelectorAll('[data-sp-tab]').forEach((btn) => {
            btn.addEventListener('click', () => switchTab(btn.dataset.spTab));
        });
        document.getElementById('sp-feed-filter-btn').addEventListener('click', loadFeed);
        document.getElementById('sp-feed-category').addEventListener('change', loadFeed);
        document.getElementById('sp-task-status-filter').addEventListener('change', loadTasks);
        document.getElementById('sp-task-priority-filter').addEventListener('change', loadTasks);
        document.getElementById('sp-task-view-mode').addEventListener('change', loadTasks);
        document.getElementById('sp-file-search-btn').addEventListener('click', loadFiles);

        document.getElementById('cs-new-post-btn').addEventListener('click', () => { document.getElementById('sp-post-modal').style.display = 'flex'; });
        document.getElementById('sp-new-task-btn').addEventListener('click', async () => {
            await Promise.all([loadMembers(), loadProjects()]);
            document.getElementById('sp-task-modal').style.display = 'flex';
        });
        document.getElementById('sp-new-project-btn').addEventListener('click', () => { document.getElementById('sp-project-modal').style.display = 'flex'; });
        document.getElementById('sp-new-poll-btn').addEventListener('click', () => { document.getElementById('sp-poll-modal').style.display = 'flex'; });

        document.getElementById('sp-post-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            const cat = document.getElementById('sp-post-category').value;
            const dateVal = document.getElementById('sp-post-date').value;
            const metadata = {};
            const subj = document.getElementById('sp-post-subject').value.trim();
            const link = document.getElementById('sp-post-link').value.trim();
            if (subj) metadata.subject = subj;
            if (link) metadata.link = link;
            if (dateVal) metadata[cat === 'Exam' ? 'exam_date' : 'deadline'] = dateVal;
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/posts`, {
                    method: 'POST',
                    body: JSON.stringify({
                        category: cat,
                        title: document.getElementById('sp-post-title').value.trim(),
                        content: document.getElementById('sp-post-content').value.trim(),
                        metadata,
                    }),
                });
                e.target.reset();
                document.getElementById('sp-post-modal').style.display = 'none';
                notify('Post published!', 'success');
                loadOverview(); loadFeed();
            } catch (err) { notify(err.message, 'error'); }
        });

        document.getElementById('sp-task-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/tasks`, {
                    method: 'POST',
                    body: JSON.stringify({
                        title: document.getElementById('sp-task-title').value.trim(),
                        description: document.getElementById('sp-task-desc').value.trim(),
                        priority: document.getElementById('sp-task-priority').value,
                        assignee_id: document.getElementById('sp-task-assignee').value || null,
                        project_id: document.getElementById('sp-task-project').value || null,
                        due_date: document.getElementById('sp-task-due').value || null,
                    }),
                });
                e.target.reset();
                document.getElementById('sp-task-modal').style.display = 'none';
                notify('Shared task created!', 'success');
                loadTasks();
            } catch (err) { notify(err.message, 'error'); }
        });

        document.getElementById('sp-project-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/projects`, {
                    method: 'POST',
                    body: JSON.stringify({
                        name: document.getElementById('sp-proj-name').value.trim(),
                        description: document.getElementById('sp-proj-desc').value.trim(),
                        priority: document.getElementById('sp-proj-priority').value,
                        due_date: document.getElementById('sp-proj-due').value || null,
                    }),
                });
                e.target.reset();
                document.getElementById('sp-project-modal').style.display = 'none';
                notify('Project created!', 'success');
                loadProjects();
            } catch (err) { notify(err.message, 'error'); }
        });

        document.getElementById('sp-poll-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            const options = document.getElementById('sp-poll-options').value.split('\n').map((s) => s.trim()).filter(Boolean);
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/polls`, {
                    method: 'POST',
                    body: JSON.stringify({
                        question: document.getElementById('sp-poll-question').value.trim(),
                        options,
                        expires_at: document.getElementById('sp-poll-expires').value || null,
                    }),
                });
                e.target.reset();
                document.getElementById('sp-poll-modal').style.display = 'none';
                notify('Poll created!', 'success');
                loadPolls();
            } catch (err) { notify(err.message, 'error'); }
        });

        document.getElementById('sp-file-upload-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            const input = document.getElementById('sp-file-input');
            if (!input.files.length) return;
            const fd = new FormData();
            fd.append('file', input.files[0]);
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}/files`, { method: 'POST', body: fd });
                input.value = '';
                notify('File uploaded securely!', 'success');
                loadFiles();
            } catch (err) { notify(err.message, 'error'); }
        });

        document.getElementById('sp-invite-search-btn').addEventListener('click', async () => {
            const q = document.getElementById('sp-invite-search').value.trim();
            const ul = document.getElementById('sp-invite-results');
            try {
                const people = await api(`/api/connections/search?q=${encodeURIComponent(q)}`);
                ul.innerHTML = people.length
                    ? people.map((p) => `<li class="cs-list-item"><span><strong>${esc(p.full_name)}</strong> (@${esc(p.username)})</span><button type="button" class="btn-primary btn-sm" data-invite-uid="${p.id}">Add</button></li>`).join('')
                    : '<li class="cs-empty">No matching users found.</li>';
            } catch (err) { notify(err.message, 'error'); }
        });

        document.getElementById('sp-settings-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            try {
                const updated = await api(`/api/collabspace/spaces/${SPACE_ID}`, {
                    method: 'PATCH',
                    body: JSON.stringify({
                        name: document.getElementById('sp-set-name').value.trim(),
                        category: document.getElementById('sp-set-category').value,
                        description: document.getElementById('sp-set-desc').value.trim(),
                        tags: document.getElementById('sp-set-tags').value.trim(),
                        guidelines: document.getElementById('sp-set-guidelines').value.trim(),
                        allow_member_tasks: document.getElementById('sp-set-allow-tasks').checked,
                        allow_member_polls: document.getElementById('sp-set-allow-polls').checked,
                    }),
                });
                renderSpaceHeader(updated);
                notify('Space settings saved!', 'success');
            } catch (err) { notify(err.message, 'error'); }
        });

        document.getElementById('sp-delete-space-btn').addEventListener('click', async () => {
            if (!confirm('Permanently delete this CollabSpace and all its posts, tasks, projects, and files?')) return;
            try {
                await api(`/api/collabspace/spaces/${SPACE_ID}`, { method: 'DELETE' });
                window.location.assign('/collabspace');
            } catch (err) { notify(err.message, 'error'); }
        });

        document.getElementById('cs-leave-space-btn').addEventListener('click', async () => {
            if (!confirm('Leave this CollabSpace?')) return;
            try {
                const prof = await api('/api/profile/');
                await api(`/api/collabspace/spaces/${SPACE_ID}/members/${prof.id}`, { method: 'DELETE' });
                window.location.assign('/collabspace');
            } catch (err) { notify(err.message, 'error'); }
        });

        await loadOverview();
        const params = new URLSearchParams(window.location.search);
        const startTab = params.get('tab');
        if (startTab && document.querySelector(`[data-sp-tab="${startTab}"]`)) {
            switchTab(startTab);
        }
    });
})();
