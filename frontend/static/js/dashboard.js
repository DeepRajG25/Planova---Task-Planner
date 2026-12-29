// static/js/dashboard.js
/**
 * Dashboard client script (Light Mode Neumorphic UI):
 * - Populates KPI stats, Critical & High priority summaries
 * - Renders date-filtered productivity with a numerical scale and period comparison
 * - Renders Priority Overview bars, Today's Focus, Upcoming Deadlines with pagination
 * - Supports quick completion & click-to-edit task modal directly from Dashboard
 */

const PRIORITY_META = [
    { key: 'Critical', code: 'P1', barColor: '#BA1830', pillClass: 'bg-error/10 text-error' },
    { key: 'High', code: 'P2', barColor: '#AC58E9', pillClass: 'bg-vibe-purple/15 text-accent-text' },
    { key: 'Medium', code: 'P3', barColor: '#50606E', pillClass: 'bg-surface-dim text-on-surface-variant' },
    { key: 'Low', code: 'P4', barColor: '#047F52', pillClass: 'bg-success/10 text-success' },
];

const PAGE_SIZE = 2;
let dashState = {
    focusTasks: [],
    upcomingTasks: [],
    page: 1,
    totalPages: 2,
};
let productivityRange = { range: '7' };
let productivityDemo = false;
let summaryRequestId = 0;

document.addEventListener('DOMContentLoaded', () => {
    bindDashboardModal();
    bindDashboardFeedback();
    bindPagination();
    bindProductivityFilters();
    fetchSummary();
    setInterval(fetchSummary, 30_000);
});

function bindProductivityFilters() {
    const select = document.getElementById('range-filter-btn');
    const form = document.getElementById('productivity-custom-form');
    const start = document.getElementById('productivity-start');
    const end = document.getElementById('productivity-end');
    const demoToggle = document.getElementById('productivity-demo-toggle');
    demoToggle?.addEventListener('click', () => {
        productivityDemo = !productivityDemo;
        demoToggle.setAttribute('aria-pressed', String(productivityDemo));
        demoToggle.textContent = productivityDemo ? 'Show real data' : 'Show demo data';
        document.getElementById('productivity-demo-label').hidden = !productivityDemo;
        loadProductivityRange();
    });
    if (!select || !form || !start || !end) return;
    const today = new Date();
    const localDate = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
    start.max = end.max = localDate;
    select.addEventListener('change', () => {
        const custom = select.value === 'custom';
        form.hidden = !custom;
        form.style.display = custom ? 'flex' : 'none';
        if (!custom) {
            productivityRange = { range: select.value };
            loadProductivityRange();
        }
    });
    form.addEventListener('submit', e => {
        e.preventDefault();
        const days = (Date.parse(end.value) - Date.parse(start.value)) / 86400000 + 1;
        if (days < 1 || days > 90) {
            end.setCustomValidity('Choose a date range of 1 to 90 days.');
            end.reportValidity();
            return;
        }
        productivityRange = { range: 'custom', start: start.value, end: end.value };
        loadProductivityRange();
    });
    [start, end].forEach(input => input.addEventListener('input', () => end.setCustomValidity('')));
}

function loadProductivityRange() {
    document.getElementById('weekly-pill-bars').replaceChildren();
    setText('weekly-total-label', '—');
    setText('productivity-comparison', '');
    setText('weekly-empty-msg', 'Loading productivity data…');
    fetchSummary();
}

function bindDashboardModal() {
    const closeBtn = document.getElementById('close-dash-modal');
    const cancelBtn = document.getElementById('cancel-dash-modal');
    const form = document.getElementById('dash-task-form');
    if (closeBtn) closeBtn.addEventListener('click', closeDashModal);
    if (cancelBtn) cancelBtn.addEventListener('click', closeDashModal);
    if (form) form.addEventListener('submit', saveDashTask);
}

function bindPagination() {
    const prevBtn = document.getElementById('focus-prev-btn');
    const nextBtn = document.getElementById('focus-next-btn');
    if (prevBtn) {
        prevBtn.addEventListener('click', () => {
            if (dashState.page > 1) {
                dashState.page -= 1;
                renderPagedBottomLists();
            }
        });
    }
    if (nextBtn) {
        nextBtn.addEventListener('click', () => {
            if (dashState.page < dashState.totalPages) {
                dashState.page += 1;
                renderPagedBottomLists();
            }
        });
    }
}

async function fetchSummary() {
    const requestId = ++summaryRequestId;
    try {
        const resp = await fetch(`/summary?${new URLSearchParams({ ...productivityRange, demo: productivityDemo ? '1' : '0' })}`);
        const data = await resp.json();
        if (requestId !== summaryRequestId) return;
        if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);

        const total = Number(data.total_tasks || 0);
        const completed = Number(data.completed_tasks || 0);
        const pending = Number(data.pending_tasks || 0);
        const overdue = Number(data.overdue_tasks || 0);
        const critical = Number(data.critical_tasks || 0);
        const high = Number(data.high_tasks || 0);

        document.querySelector('#total-tasks .value').textContent = total;
        document.querySelector('#completed-tasks .value').textContent = completed;
        document.querySelector('#pending-tasks .value').textContent = pending;
        document.querySelector('#overdue-tasks .value').textContent = overdue;
        document.querySelector('#critical-tasks .value').textContent = critical;
        document.querySelector('#high-tasks .value').textContent = high;

        const rate = total > 0 ? Math.round((completed / total) * 100) : 0;
        setText('total-tasks-sub', total > 0 ? `${total} tracked` : 'Ready to plan');
        setText('completed-tasks-sub', `${rate}% rate`);
        setText('pending-tasks-sub', `${pending} active`);
        setText('overdue-tasks-sub', `${overdue} overdue`);
        setText('critical-tasks-sub', `${critical} urgent`);
        setText('high-tasks-sub', `${high} queued`);

        dashState.focusTasks = Array.isArray(data.todays_focus) ? data.todays_focus : [];
        dashState.upcomingTasks = Array.isArray(data.upcoming_deadlines) ? data.upcoming_deadlines : [];

        const maxItems = Math.max(dashState.focusTasks.length, dashState.upcomingTasks.length);
        dashState.totalPages = Math.max(2, Math.ceil(maxItems / PAGE_SIZE));
        if (dashState.page > dashState.totalPages) dashState.page = 1;

        renderPagedBottomLists();
        renderPriorityOverview(data.priority_distribution || {}, total);
        renderWeeklySection(data.productivity);
        renderSchedulerWidget(data.scheduler || null);
    } catch (e) {
        if (requestId !== summaryRequestId) return;
        document.getElementById('weekly-pill-bars')?.replaceChildren();
        setText('weekly-total-label', '—');
        setText('productivity-comparison', '');
        setText('weekly-empty-msg', `Unable to load productivity: ${e.message}`);
        console.error('Failed to load dashboard summary:', e);
    }
}

function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
}

function renderPagedBottomLists() {
    const indicator = document.getElementById('focus-page-indicator');
    if (indicator) {
        indicator.textContent = `${dashState.page} / ${dashState.totalPages}`;
    }
    const start = (dashState.page - 1) * PAGE_SIZE;
    const end = start + PAGE_SIZE;

    const focusSlice = dashState.focusTasks.slice(start, end);
    const upcomingSlice = dashState.upcomingTasks.slice(start, end);

    renderFocusList(focusSlice, dashState.focusTasks.length > 0 && focusSlice.length === 0);
    renderUpcomingList(upcomingSlice, dashState.upcomingTasks.length > 0 && upcomingSlice.length === 0);
}

function renderFocusList(tasks, isEmptyPage) {
    const ul = document.getElementById('todays-focus-list');
    const empty = document.getElementById('todays-focus-empty');
    if (!ul || !empty) return;
    ul.innerHTML = '';

    if (!tasks.length) {
        empty.textContent = isEmptyPage
            ? 'No more focus tasks on this page.'
            : 'No active tasks to focus on right now. Create a task to get started.';
        empty.style.display = 'block';
        return;
    }
    empty.style.display = 'none';

    tasks.forEach(task => {
        const li = document.createElement('li');
        li.className = 'neu-sm bg-surface rounded-DEFAULT px-2.5 py-1.5 flex items-center gap-2 cursor-pointer hover:bg-surface-container-high transition-colors duration-state-change';
        const meta = PRIORITY_META.find(p => p.key === task.priority) || PRIORITY_META[2];
        const dueText = task.deadline ? formatShortDate(task.deadline).replace(/, \d{4}$/, '') : 'No date';
        li.innerHTML = `
            <input type="checkbox" class="task-check rounded border-outline-soft text-vibe-purple focus:ring-accent cursor-pointer shrink-0" aria-label="Complete task">
            <span class="font-label text-[12px] text-on-surface truncate flex-1">${escapeHtml(task.title)}</span>
            <span class="px-1.5 py-0.5 rounded-full text-[10px] font-semibold shrink-0 ${meta.pillClass}">${escapeHtml(task.priority_code || meta.code)}</span>
            <span class="text-[10px] shrink-0 ${task.is_overdue ? 'text-error font-medium' : 'text-on-surface-variant'}">${escapeHtml(dueText)}</span>
        `;
        li.querySelector('.task-check').addEventListener('click', e => e.stopPropagation());
        li.querySelector('.task-check').addEventListener('change', async () => {
            await completeTask(task.id);
        });
        li.addEventListener('click', () => openDashModal(task));
        ul.appendChild(li);
    });
}

function renderUpcomingList(tasks, isEmptyPage) {
    const ul = document.getElementById('upcoming-deadlines-list');
    const empty = document.getElementById('upcoming-deadlines-empty');
    if (!ul || !empty) return;
    ul.innerHTML = '';

    if (!tasks.length) {
        empty.textContent = isEmptyPage
            ? 'No more upcoming deadlines on this page.'
            : 'No upcoming deadlines scheduled.';
        empty.style.display = 'block';
        return;
    }
    empty.style.display = 'none';

    tasks.forEach(task => {
        const li = document.createElement('li');
        li.className = 'neu-sm bg-surface rounded-DEFAULT px-2.5 py-1.5 flex items-center gap-2 cursor-pointer hover:bg-surface-container-high transition-colors duration-state-change';
        const meta = PRIORITY_META.find(p => p.key === task.priority) || PRIORITY_META[2];
        const dueText = task.deadline ? formatShortDate(task.deadline).replace(/, \d{4}$/, '') : '';
        const statusTag = task.is_overdue
            ? '<span class="px-1.5 py-0.5 rounded-full text-[10px] font-semibold bg-error/10 text-error shrink-0">Overdue</span>'
            : (task.approaching ? '<span class="px-1.5 py-0.5 rounded-full text-[10px] font-semibold bg-vibe-purple/15 text-accent-text shrink-0">Soon</span>' : '');
        li.innerHTML = `
            <span class="font-label text-[12px] text-on-surface truncate flex-1">${escapeHtml(task.title)}</span>
            <span class="px-1.5 py-0.5 rounded-full text-[10px] font-semibold shrink-0 ${meta.pillClass}">${escapeHtml(task.priority_code || meta.code)}</span>
            ${statusTag}
            <span class="text-[10px] text-on-surface-variant shrink-0">${escapeHtml(dueText)}</span>
        `;
        li.addEventListener('click', () => openDashModal(task));
        ul.appendChild(li);
    });
}

function renderPriorityOverview(dist, totalTasks) {
    const container = document.getElementById('priority-overview');
    const empty = document.getElementById('priority-overview-empty');
    setText('priority-total-badge', `${totalTasks} total`);
    if (!container || !empty) return;
    container.innerHTML = '';

    if (!totalTasks) {
        empty.style.display = 'block';
        return;
    }
    empty.style.display = 'none';

    PRIORITY_META.forEach(meta => {
        const info = dist[meta.key] || { total: 0, active: 0, completed: 0 };
        const pct = totalTasks ? Math.round((info.total / totalTasks) * 100) : 0;
        const row = document.createElement('div');
        row.className = 'flex flex-col gap-1';
        row.innerHTML = `
            <div class="flex items-center justify-between gap-1 text-[11px]">
                <span class="font-label font-medium text-on-surface">${meta.code} &middot; ${meta.key}</span>
                <span class="font-mono text-[10px] text-on-surface-variant tabular-nums">${info.total} (${info.active})</span>
            </div>
            <div class="neu-inset bg-surface-dim h-2 w-full rounded-full p-0.5 overflow-hidden">
                <div class="h-full rounded-full transition-all duration-300" style="width: ${pct}%; background-color: ${meta.barColor};"></div>
            </div>
        `;
        container.appendChild(row);
    });
}

function renderWeeklySection(productivity) {
    const container = document.getElementById('weekly-pill-bars');
    const emptyMsg = document.getElementById('weekly-empty-msg');
    if (!container || !productivity) return;
    const { buckets, total, previous_total: previous, days, undated } = productivity;
    const taskLabel = count => `${count} ${count === 1 ? 'task' : 'tasks'}`;
    const dateLabel = (iso, options = { month: 'short', day: 'numeric' }) =>
        new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, options);
    const period = (first, last) => `${dateLabel(first)} – ${dateLabel(last, { month: 'short', day: 'numeric', year: 'numeric' })}`;
    setText('productivity-heading', days === 7 ? 'Weekly Productivity Overview' : 'Productivity Overview');
    setText('weekly-total-label', taskLabel(total));
    const delta = total - previous;
    const change = delta === 0 ? 'No change' : `${delta > 0 ? '+' : ''}${delta} ${Math.abs(delta) === 1 ? 'task' : 'tasks'}`;
    const percent = previous > 0 && delta !== 0 ? ` (${delta > 0 ? '+' : ''}${Math.round(delta / previous * 100)}%)` : '';
    setText('productivity-comparison', `${change}${percent} vs ${days === 7 ? 'previous week' : 'previous period'} (${period(productivity.previous_start, productivity.previous_end)}: ${taskLabel(previous)})`);

    emptyMsg.textContent = `${period(productivity.start, productivity.end)} · ${total ? `${taskLabel(total)} completed` : 'No tasks completed'}${days > 14 ? ' · Grouped in 7-day periods' : ''}${undated ? ` · ${taskLabel(undated)} without completion dates excluded` : ''}.`;
    const peak = Math.max(0, ...buckets.map(bucket => bucket.count));
    const tickStep = Math.max(1, Math.ceil(peak / 4));
    const axisMax = tickStep * 4;
    // Reserve the same plot height for each column; zero values have no purple fill.
    container.style.minWidth = `${32 + buckets.length * (days > 14 ? 82 : 38)}px`;
    const ticks = [4, 3, 2, 1, 0].map(tick => `<div style="position:absolute;left:0;right:0;top:${(4 - tick) * 25}%;border-top:1px dashed #B5BFC6"><span style="position:absolute;right:100%;margin-right:6px;transform:translateY(-50%);font-size:11px;color:#50606E">${tick * tickStep}</span></div>`).join('');
    const columns = buckets.map(bucket => {
        const label = days === 7 ? dateLabel(bucket.start, { weekday: 'short' }) : dateLabel(bucket.start);
        const fullLabel = bucket.start === bucket.end ? dateLabel(bucket.start, { month: 'short', day: 'numeric', year: 'numeric' }) : period(bucket.start, bucket.end);
        return `<div role="listitem" class="flex flex-col items-center min-w-0" title="${escapeHtml(fullLabel)}: ${taskLabel(bucket.count)}" aria-label="${escapeHtml(fullLabel)}: ${taskLabel(bucket.count)}">
            <div class="neu-inset bg-surface-dim rounded-full flex items-end justify-center relative" style="width:12px;height:112px;">
              ${bucket.count ? `<div class="bg-vibe-purple rounded-full w-full" style="height:${bucket.count / axisMax * 100}%"></div>` : ''}
            </div>
            <span class="font-label text-body-sm text-on-surface-variant mt-2 whitespace-nowrap">${escapeHtml(label)}</span>
            <span class="font-mono text-mono-sm text-on-surface tabular-nums">${bucket.count}</span>
        </div>`;
    }).join('');
    container.innerHTML = `<div style="padding-left:32px;padding-top:8px"><div style="position:relative;height:112px"><div aria-hidden="true" style="position:absolute;inset:0;pointer-events:none">${ticks}</div><div style="position:relative;display:grid;grid-template-columns:repeat(${buckets.length},minmax(0,1fr))">${columns}</div></div><div style="height:44px" aria-hidden="true"></div></div>`;
}

async function completeTask(taskId) {
    try {
        const resp = await fetch(`/api/tasks/${taskId}`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: 'Completed' }),
        });
        if (resp.ok) {
            if (typeof showToast === 'function') showToast('Task marked as completed.', 'success');
            fetchSummary();
        }
    } catch (e) {
        console.error('Failed to complete task:', e);
    }
}

function openDashModal(task) {
    const form = document.getElementById('dash-task-form');
    if (!form) return;
    form.id.value = task.id;
    form.title.value = task.title;
    form.description.value = task.description || '';
    form.priority.value = task.priority || 'Medium';
    form.status.value = task.status === 'Overdue' ? 'Pending' : (task.status || 'Pending');

    const catSel = form.category;
    const catVal = task.category || 'Other';
    if (!Array.from(catSel.options).some(o => o.value === catVal)) {
        const opt = document.createElement('option');
        opt.value = catVal;
        opt.textContent = catVal;
        catSel.appendChild(opt);
    }
    catSel.value = catVal;
    form.deadline.value = task.deadline ? task.deadline.split('T')[0] : '';
    document.getElementById('dash-task-modal').style.display = 'flex';
}

function closeDashModal() {
    const modal = document.getElementById('dash-task-modal');
    if (modal) modal.style.display = 'none';
}

async function saveDashTask(e) {
    e.preventDefault();
    const form = e.target;
    const taskId = form.id.value;
    const payload = {
        title: form.title.value.trim(),
        description: form.description.value.trim() || null,
        priority: form.priority.value,
        status: form.status.value,
        category: form.category.value,
        deadline: form.deadline.value || null,
    };
    try {
        const resp = await fetch(`/api/tasks/${taskId}`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) {
            if (typeof showToast === 'function') showToast(data.error || 'Update failed.', 'error');
            return;
        }
        closeDashModal();
        if (typeof showToast === 'function') showToast('Task updated.', 'success');
        fetchSummary();
    } catch (err) {
        console.error('Failed to save task:', err);
    }
}

function renderSchedulerWidget(sched) {
    const container = document.getElementById('dash-scheduler-list');
    const summaryEl = document.getElementById('dash-scheduler-summary');
    const barEl = document.getElementById('dash-scheduler-bar');
    if (!container || !summaryEl) return;

    if (!sched) {
        summaryEl.textContent = 'No routines scheduled yet.';
        container.innerHTML = '';
        return;
    }

    const pct = Number(sched.weekly_completion_pct || 0);
    summaryEl.textContent = `${sched.completed_this_week} of ${sched.total_this_week} completed this week (${pct}%) · ${sched.pending_this_week} pending`;
    if (barEl) barEl.style.width = `${Math.max(0, Math.min(100, pct))}%`;

    const items = [...(sched.todays_routines || []), ...(sched.todays_meals || [])];
    const display = items.length ? items.slice(0, 6) : (sched.upcoming_activities || []).slice(0, 5);

    if (!display.length) {
        container.innerHTML = '<li class="text-body-sm text-on-surface-variant">No routines or meals scheduled today. Use Scheduler to plan your week.</li>';
        return;
    }

    container.innerHTML = display.map((item) => {
        const icon = item.entry_type === 'meal' ? '🍽' : '🔁';
        const timeText = item.start_time ? item.start_time : 'Anytime';
        const statusColor = item.status === 'Completed' ? 'text-success' : 'text-on-surface-variant';
        return `
            <li class="neu-sm bg-surface rounded-DEFAULT px-3 py-2 flex items-center justify-between gap-2">
                <a href="/scheduler?routine=${item.routine_id}" class="flex items-center gap-2 min-w-0 text-on-surface hover:text-accent-text">
                    <span aria-hidden="true">${icon}</span>
                    <span class="truncate font-medium">${escapeHtml(item.title)}</span>
                </a>
                <span class="text-label-md whitespace-nowrap ${statusColor}">${escapeHtml(timeText)} · ${escapeHtml(item.status)}</span>
            </li>`;
    }).join('');
}

function formatShortDate(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function escapeHtml(str) {
    const div = document.createElement('div');
    div.appendChild(document.createTextNode(String(str ?? '')));
    return div.innerHTML;
}

function bindDashboardFeedback() {
    const toggleBtn = document.getElementById('dash-feedback-toggle-btn');
    const panel = document.getElementById('dash-feedback-panel');
    const form = document.getElementById('dash-feedback-form');
    if (!toggleBtn || !panel || !form) return;

    const ratings = {
        overall_rating: 0,
        ease_of_use_rating: 0,
        features_rating: 0,
        performance_rating: 0,
    };
    let submitting = false;
    let idempotencyKey = (window.crypto && typeof window.crypto.randomUUID === 'function')
        ? window.crypto.randomUUID()
        : `dfb-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;

    toggleBtn.addEventListener('click', () => {
        const isOpen = panel.style.display === 'block';
        panel.style.display = isOpen ? 'none' : 'block';
        toggleBtn.setAttribute('aria-expanded', isOpen ? 'false' : 'true');
        toggleBtn.textContent = isOpen ? 'Give Feedback' : 'Hide Form';
    });

    form.querySelectorAll('.dash-star-group').forEach(group => {
        const field = group.dataset.field;
        const buttons = Array.from(group.querySelectorAll('.star-btn'));
        const paint = (hoverVal = 0) => {
            const active = hoverVal || ratings[field] || 0;
            buttons.forEach(btn => {
                const val = Number(btn.dataset.value);
                btn.classList.toggle('is-filled', val <= active);
                btn.classList.toggle('is-hover', hoverVal > 0 && val <= hoverVal);
                btn.setAttribute('aria-checked', val === ratings[field] ? 'true' : 'false');
            });
        };
        buttons.forEach(btn => {
            btn.addEventListener('mouseenter', () => paint(Number(btn.dataset.value)));
            btn.addEventListener('click', () => {
                ratings[field] = Number(btn.dataset.value);
                paint(0);
            });
        });
        group.addEventListener('mouseleave', () => paint(0));
    });

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (submitting) return;

        const missingRating = Object.values(ratings).some(v => v < 1 || v > 5);
        const rec = form.querySelector('input[name="dash_recommendation"]:checked')?.value || '';
        if (missingRating || !rec) {
            if (typeof showToast === 'function') {
                showToast('Please rate all 4 star criteria and select Yes, Maybe, or No.', 'error');
            }
            return;
        }

        const submitBtn = document.getElementById('dash-feedback-submit-btn');
        submitting = true;
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.textContent = 'Submitting...';
        }

        try {
            const resp = await fetch('/api/feedback/', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    ...ratings,
                    recommendation: rec,
                    suggestions: (form.suggestions?.value || '').trim() || null,
                    is_anonymous: Boolean(document.getElementById('dash-feedback-anonymous')?.checked),
                    idempotency_key: idempotencyKey,
                }),
            });
            const data = await resp.json();
            if (!resp.ok) {
                if (typeof showToast === 'function') showToast(data.error || 'Could not submit feedback.', 'error');
                return;
            }

            if (typeof showToast === 'function') showToast('Thank you for your feedback!', 'success', { title: 'Feedback Submitted' });
            form.reset();
            Object.keys(ratings).forEach(k => { ratings[k] = 0; });
            form.querySelectorAll('.star-btn').forEach(b => {
                b.classList.remove('is-filled', 'is-hover');
                b.setAttribute('aria-checked', 'false');
            });
            idempotencyKey = (window.crypto && typeof window.crypto.randomUUID === 'function')
                ? window.crypto.randomUUID()
                : `dfb-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
            panel.style.display = 'none';
            toggleBtn.setAttribute('aria-expanded', 'false');
            toggleBtn.textContent = 'Give Feedback';
        } catch (err) {
            console.error('Dashboard feedback submission failed:', err);
            if (typeof showToast === 'function') showToast('Network error submitting feedback.', 'error');
        } finally {
            submitting = false;
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.textContent = 'Submit Feedback';
            }
        }
    });
}
