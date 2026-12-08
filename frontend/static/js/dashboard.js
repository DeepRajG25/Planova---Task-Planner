// static/js/dashboard.js
/**
 * Dashboard client script:
 * - Populates task stats (including Critical & High priority counts)
 * - Renders Priority Overview bars, Today's Focus, Upcoming Deadlines, and Weekly Chart
 * - Supports quick completion & click-to-edit task modal directly from Dashboard
 */

const PRIORITY_META = [
    { key: 'Critical', code: 'P1', colorClass: 'bar-critical', badgeClass: 'priority-critical' },
    { key: 'High', code: 'P2', colorClass: 'bar-high', badgeClass: 'priority-high' },
    { key: 'Medium', code: 'P3', colorClass: 'bar-medium', badgeClass: 'priority-medium' },
    { key: 'Low', code: 'P4', colorClass: 'bar-low', badgeClass: 'priority-low' },
];

let chartInstance = null;
let lastWeeklyPayload = null;

document.addEventListener('DOMContentLoaded', () => {
    bindDashboardModal();
    bindDashboardFeedback();
    fetchSummary();
    setInterval(fetchSummary, 30_000);
    window.addEventListener('planova:themechange', () => {
        if (lastWeeklyPayload) renderWeeklySection(lastWeeklyPayload);
    });
});

function bindDashboardModal() {
    document.getElementById('close-dash-modal').addEventListener('click', closeDashModal);
    document.getElementById('cancel-dash-modal').addEventListener('click', closeDashModal);
    document.getElementById('dash-task-form').addEventListener('submit', saveDashTask);
}

async function fetchSummary() {
    try {
        const resp = await fetch('/summary');
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();

        document.querySelector('#total-tasks .value').textContent = data.total_tasks;
        document.querySelector('#completed-tasks .value').textContent = data.completed_tasks;
        document.querySelector('#pending-tasks .value').textContent = data.pending_tasks;
        document.querySelector('#overdue-tasks .value').textContent = data.overdue_tasks;
        document.querySelector('#critical-tasks .value').textContent = data.critical_tasks;
        document.querySelector('#high-tasks .value').textContent = data.high_tasks;

        renderFocusList(data.todays_focus || []);
        renderUpcomingList(data.upcoming_deadlines || []);
        renderPriorityOverview(data.priority_distribution || {}, data.total_tasks);
        renderWeeklySection(data.weekly || { labels: [], data: [], total_completed_last_7_days: 0 });
    } catch (e) {
        console.error('Failed to load dashboard summary:', e);
    }
}

function renderFocusList(tasks) {
    const ul = document.getElementById('todays-focus-list');
    const empty = document.getElementById('todays-focus-empty');
    ul.innerHTML = '';

    if (!tasks.length) {
        empty.style.display = 'block';
        return;
    }
    empty.style.display = 'none';

    tasks.forEach(task => {
        const li = document.createElement('li');
        li.className = `dash-task-item${task.is_overdue ? ' is-overdue' : ''}`;
        const pClass = `priority-${task.priority.toLowerCase()}`;
        const dueText = task.deadline ? formatShortDate(task.deadline) : 'No deadline';
        const repeatBadge = task.recurrence_rule
            ? `<span class="badge badge-repeat">${escapeHtml(task.recurrence_label || task.recurrence_rule)}</span>`
            : '';
        li.innerHTML = `
            <input type="checkbox" class="task-check" aria-label="Complete task">
            <div class="dash-task-info">
                <div class="dash-task-top">
                    <span class="dash-task-title">${escapeHtml(task.title)}</span>
                    <span class="badge ${pClass}">${escapeHtml(task.priority_code)} · ${escapeHtml(task.priority)}</span>
                    ${repeatBadge}
                    ${task.is_overdue ? '<span class="badge badge-overdue">Overdue</span>' : ''}
                </div>
                <div class="dash-task-meta">
                    <span>${escapeHtml(task.category || 'Other')}</span>
                    <span>Due: ${escapeHtml(dueText)}</span>
                </div>
            </div>
        `;
        li.querySelector('.task-check').addEventListener('click', e => e.stopPropagation());
        li.querySelector('.task-check').addEventListener('change', async () => {
            await completeTask(task.id);
        });
        li.addEventListener('click', () => openDashModal(task));
        ul.appendChild(li);
    });
}

function renderUpcomingList(tasks) {
    const ul = document.getElementById('upcoming-deadlines-list');
    const empty = document.getElementById('upcoming-deadlines-empty');
    ul.innerHTML = '';

    if (!tasks.length) {
        empty.style.display = 'block';
        return;
    }
    empty.style.display = 'none';

    tasks.forEach(task => {
        const li = document.createElement('li');
        li.className = `dash-task-item${task.approaching ? ' is-approaching' : ''}`;
        const pClass = `priority-${task.priority.toLowerCase()}`;
        const badgeLabel = task.is_overdue ? 'Overdue' : (task.approaching ? 'Due Soon' : '');
        const repeatBadge = task.recurrence_rule
            ? `<span class="badge badge-repeat">${escapeHtml(task.recurrence_label || task.recurrence_rule)}</span>`
            : '';
        li.innerHTML = `
            <div class="dash-task-info">
                <div class="dash-task-top">
                    <span class="dash-task-title">${escapeHtml(task.title)}</span>
                    <span class="badge ${pClass}">${escapeHtml(task.priority_code)} · ${escapeHtml(task.priority)}</span>
                    ${repeatBadge}
                    ${badgeLabel ? `<span class="badge badge-overdue">${badgeLabel}</span>` : ''}
                </div>
                <div class="dash-task-meta">
                    <span>${escapeHtml(task.category || 'Other')}</span>
                    <span>Deadline: ${escapeHtml(formatShortDate(task.deadline))}</span>
                </div>
            </div>
        `;
        li.addEventListener('click', () => openDashModal(task));
        ul.appendChild(li);
    });
}

function renderPriorityOverview(dist, totalTasks) {
    const container = document.getElementById('priority-overview');
    const empty = document.getElementById('priority-overview-empty');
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
        row.className = 'priority-row';
        row.innerHTML = `
            <div class="priority-row-head">
                <span><span class="badge ${meta.badgeClass}">${meta.code} · ${meta.key}</span></span>
                <span class="priority-counts">${info.total} total (${info.active} active)</span>
            </div>
            <div class="progress-track">
                <div class="progress-fill ${meta.colorClass}" style="width: ${pct}%;"></div>
            </div>
        `;
        container.appendChild(row);
    });
}

function renderWeeklySection(weekly) {
    lastWeeklyPayload = weekly;
    const wrap = document.getElementById('weekly-chart-wrap');
    const empty = document.getElementById('weekly-empty-msg');
    if (!weekly.total_completed_last_7_days) {
        wrap.style.display = 'none';
        empty.style.display = 'block';
        return;
    }
    wrap.style.display = 'block';
    empty.style.display = 'none';
    renderChart(weekly.labels, weekly.data);
}

function renderChart(labels, data) {
    const ctx = document.getElementById('weeklyChart').getContext('2d');
    if (chartInstance) chartInstance.destroy();
    const isLight = document.documentElement.getAttribute('data-theme') === 'light';
    const tickColor = isLight ? '#475569' : '#cbd5e1';
    const gridColor = isLight ? 'rgba(15, 23, 42, 0.08)' : 'rgba(148, 163, 184, 0.12)';
    chartInstance = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [{
                label: 'Tasks completed',
                data: data,
                backgroundColor: isLight ? 'rgba(30, 58, 138, 0.85)' : 'rgba(59, 130, 246, 0.85)',
                hoverBackgroundColor: isLight ? 'rgba(37, 99, 235, 0.95)' : 'rgba(96, 165, 250, 0.95)',
                borderRadius: 6,
            }]
        },
        options: {
            responsive: true,
            plugins: {
                legend: { display: false },
                tooltip: { mode: 'index', intersect: false }
            },
            scales: {
                x: {
                    ticks: { color: tickColor },
                    grid: { color: gridColor }
                },
                y: {
                    beginAtZero: true,
                    ticks: { stepSize: 1, color: tickColor },
                    grid: { color: gridColor }
                }
            }
        }
    });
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
    document.getElementById('dash-task-modal').style.display = 'none';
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
