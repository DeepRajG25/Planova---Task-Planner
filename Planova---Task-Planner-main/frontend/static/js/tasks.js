// static/js/tasks.js
/**
 * Client for Planova Task Management:
 * - Four-level priority (Critical P1, High P2, Medium P3, Low P4)
 * - Default & custom task categories
 * - Smart sorting (Most Urgent First, Priority, Nearest Deadline, Recently Updated, etc.)
 * - Date-wise presets & range filtering
 */

const state = {
    filter: 'all',
    priority: '',
    category: '',
    search: '',
    fromDate: '',
    toDate: '',
    sort: 'created_at:desc',
};

document.addEventListener('DOMContentLoaded', () => {
    const initialFilter = new URLSearchParams(window.location.search).get('filter');
    if (initialFilter) {
        const matchBtn = document.querySelector(`#filter-tabs .tab-btn[data-filter="${CSS.escape(initialFilter)}"]`);
        if (matchBtn) {
            document.querySelectorAll('#filter-tabs .tab-btn').forEach(b => b.classList.remove('active'));
            matchBtn.classList.add('active');
            state.filter = initialFilter;
        }
    }
    bindEvents();
    loadCategories();
    loadTasks();
});

function bindEvents() {
    document.getElementById('new-task-form').addEventListener('submit', createTask);

    setupCustomCategoryToggle('new-category', 'new-custom-category');
    setupCustomCategoryToggle('edit-category', 'edit-custom-category');

    document.querySelectorAll('#filter-tabs .tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('#filter-tabs .tab-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            state.filter = btn.dataset.filter;
            loadTasks();
        });
    });

    document.getElementById('search-input').addEventListener('input', e => {
        state.search = e.target.value.trim();
        loadTasks();
    });

    document.getElementById('priority-filter').addEventListener('change', e => {
        state.priority = e.target.value;
        loadTasks();
    });

    document.getElementById('category-filter').addEventListener('change', e => {
        state.category = e.target.value;
        loadTasks();
    });

    document.getElementById('from-date').addEventListener('change', e => {
        state.fromDate = e.target.value;
        loadTasks();
    });

    document.getElementById('to-date').addEventListener('change', e => {
        state.toDate = e.target.value;
        loadTasks();
    });

    document.getElementById('clear-dates-btn').addEventListener('click', () => {
        state.fromDate = '';
        state.toDate = '';
        document.getElementById('from-date').value = '';
        document.getElementById('to-date').value = '';
        loadTasks();
    });

    document.getElementById('sort-select').addEventListener('change', e => {
        state.sort = e.target.value;
        loadTasks();
    });

    document.getElementById('close-edit-modal').addEventListener('click', closeEditModal);
    document.getElementById('cancel-edit-btn').addEventListener('click', closeEditModal);
    document.getElementById('edit-task-form').addEventListener('submit', submitEditTask);
}

function setupCustomCategoryToggle(selectId, inputId) {
    const sel = document.getElementById(selectId);
    const inp = document.getElementById(inputId);
    sel.addEventListener('change', () => {
        const isCustom = sel.value === '__custom__';
        inp.style.display = isCustom ? 'block' : 'none';
        inp.required = isCustom;
        if (isCustom) inp.focus();
    });
}

function resolveCategoryValue(selectEl, customInputEl) {
    if (selectEl.value === '__custom__') {
        return customInputEl.value.trim() || 'Other';
    }
    return selectEl.value || 'Other';
}

function syncCategorySelect(selectEl, customInputEl, categoryName) {
    const target = categoryName || 'Other';
    const match = Array.from(selectEl.options).find(opt => opt.value.toLowerCase() === target.toLowerCase());
    if (match) {
        selectEl.value = match.value;
        customInputEl.style.display = 'none';
        customInputEl.required = false;
        customInputEl.value = '';
    } else {
        selectEl.value = '__custom__';
        customInputEl.style.display = 'block';
        customInputEl.required = true;
        customInputEl.value = target;
    }
}

async function loadCategories() {
    try {
        const resp = await fetch('/api/tasks/categories');
        if (!resp.ok) return;
        const categories = await resp.json();

        const filterSelect = document.getElementById('category-filter');
        const current = filterSelect.value;
        filterSelect.innerHTML = '<option value="">All Categories</option>';
        categories.forEach(cat => {
            const opt = document.createElement('option');
            opt.value = cat;
            opt.textContent = cat;
            filterSelect.appendChild(opt);
        });
        if (current) filterSelect.value = current;

        // Ensure custom categories also appear in create/edit dropdowns
        ['new-category', 'edit-category'].forEach(selId => {
            const sel = document.getElementById(selId);
            const customOpt = sel.querySelector('option[value="__custom__"]');
            const existing = new Set(Array.from(sel.options).map(o => o.value.toLowerCase()));
            categories.forEach(cat => {
                if (!existing.has(cat.toLowerCase())) {
                    const opt = document.createElement('option');
                    opt.value = cat;
                    opt.textContent = cat;
                    sel.insertBefore(opt, customOpt);
                }
            });
        });
    } catch (e) {
        console.error('Failed to load categories:', e);
    }
}

function buildDeadlineValue(dateStr, timeStr) {
    if (!dateStr) return null;
    if (timeStr) return `${dateStr}T${timeStr}:00`;
    return dateStr;
}

function getBrowserTimezone() {
    try {
        return Intl.DateTimeFormat().resolvedOptions().timeZone || '';
    } catch (_) {
        return '';
    }
}

function getEmptyTasksMessage() {
    const hasExtra = Boolean(state.priority || state.category || state.search || state.fromDate || state.toDate);
    if (hasExtra) return 'No tasks match your current filters.';
    const labels = {
        today: 'No tasks scheduled for today.',
        tomorrow: 'No tasks scheduled for tomorrow.',
        this_week: 'No tasks scheduled for this week.',
        this_month: 'No tasks scheduled for this month.',
        upcoming: 'No upcoming tasks found.',
        overdue: 'No overdue tasks. You are all caught up.',
        high_priority: 'No high-priority tasks found.',
        completed: 'No completed tasks yet.',
    };
    return labels[state.filter] || 'No tasks match your current filters.';
}

async function loadTasks() {
    const params = new URLSearchParams();
    if (state.filter && state.filter !== 'all') params.set('filter', state.filter);
    if (state.priority) params.set('priority', state.priority);
    if (state.category) params.set('category', state.category);
    if (state.search) params.set('search', state.search);
    if (state.fromDate) params.set('from_date', state.fromDate);
    if (state.toDate) params.set('to_date', state.toDate);
    const tz = getBrowserTimezone();
    if (tz) params.set('tz', tz);
    const [sortField, sortDir] = state.sort.split(':');
    params.set('sort', sortField);
    params.set('dir', sortDir);

    const loadingEl = document.getElementById('tasks-loading');
    const ul = document.getElementById('task-list');
    const emptyMsg = document.getElementById('empty-tasks-msg');
    loadingEl.style.display = 'block';

    try {
        const resp = await fetch(`/api/tasks/?${params.toString()}`);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const tasks = await resp.json();
        ul.innerHTML = '';

        if (!tasks.length) {
            emptyMsg.textContent = getEmptyTasksMessage();
            emptyMsg.style.display = 'block';
            return;
        }
        emptyMsg.style.display = 'none';
        tasks.forEach(renderTaskItem);
    } catch (e) {
        console.error('Failed to load tasks:', e);
        showToast('Failed to load tasks.', 'error');
    } finally {
        loadingEl.style.display = 'none';
    }
}

function formatDateLabel(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    const datePart = d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
    const hasCustomTime = !(iso.endsWith('T23:59:59') || iso.endsWith('T00:00:00'));
    if (hasCustomTime) {
        return `${datePart} · ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
    }
    return datePart;
}

function renderTaskItem(task) {
    const li = document.createElement('li');
    const isCompleted = task.status === 'Completed';
    li.className = `task-item${isCompleted ? ' is-completed' : ''}${task.is_overdue ? ' is-overdue' : ''}`;
    li.dataset.id = task.id;

    const priorityClass = `priority-${task.priority.toLowerCase()}`;
    const startLabel = task.start_date ? `Start: ${formatDateLabel(task.start_date)}` : '';
    const deadlineLabel = task.deadline ? `Due: ${formatDateLabel(task.deadline)}` : 'No deadline';
    const overdueTag = task.is_overdue ? '<span class="badge badge-overdue">Overdue</span>' : '';
    const repeatTag = task.recurrence_rule
        ? `<span class="badge badge-repeat" title="Repeats ${escapeHtml(task.recurrence_label || task.recurrence_rule)}">`
            + '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="17 1 21 5 17 9"></polyline><path d="M3 11V9a4 4 0 0 1 4-4h14"></path><polyline points="7 23 3 19 7 15"></polyline><path d="M21 13v2a4 4 0 0 1-4 4H3"></path></svg>'
            + ` Repeats ${escapeHtml(task.recurrence_label || task.recurrence_rule)}</span>`
        : '';

    li.innerHTML = `
        <input type="checkbox" class="task-check" ${isCompleted ? 'checked' : ''} aria-label="Mark completed">
        <div class="task-body">
            <div class="task-top">
                <span class="title">${escapeHtml(task.title)}</span>
                <span class="badge ${priorityClass}">${escapeHtml(task.priority_code || '')} · ${escapeHtml(task.priority)}</span>
                <span class="badge badge-category">${escapeHtml(task.category || 'Other')}</span>
                <span class="badge badge-status">${escapeHtml(task.status)}</span>
                ${repeatTag}
                ${overdueTag}
            </div>
            ${task.description ? `<p class="task-desc">${escapeHtml(task.description)}</p>` : ''}
            <div class="task-meta">
                ${startLabel ? `<span>${escapeHtml(startLabel)}</span>` : ''}
                <span>${escapeHtml(deadlineLabel)}</span>
            </div>
        </div>
        <div class="task-actions">
            <button type="button" class="btn-secondary btn-sm edit-btn">Edit</button>
            <button type="button" class="btn-danger btn-sm del-btn">Delete</button>
        </div>
    `;

    li.querySelector('.task-check').addEventListener('change', e => {
        updateTask(task.id, { status: e.target.checked ? 'Completed' : 'Pending' });
    });
    li.querySelector('.edit-btn').addEventListener('click', () => openEditModal(task));
    li.querySelector('.del-btn').addEventListener('click', () => deleteTask(task.id));
    document.getElementById('task-list').appendChild(li);
}

async function createTask(event) {
    event.preventDefault();
    const form = event.target;
    const title = form.title.value.trim();
    if (!title) return showToast('Task title is required.', 'error');

    const startDate = form.start_date.value || null;
    const deadlineDate = form.deadline.value || null;
    const deadlineTime = form.deadline_time.value || null;
    if (deadlineTime && !deadlineDate) {
        return showToast('Please select a deadline date when specifying a deadline time.', 'error');
    }
    if (startDate && deadlineDate && deadlineDate < startDate) {
        return showToast('Deadline date cannot be earlier than start date.', 'error');
    }

    const category = resolveCategoryValue(form.category, document.getElementById('new-custom-category'));
    const payload = {
        title,
        description: form.description.value.trim() || null,
        priority: form.priority.value,
        category,
        start_date: startDate,
        deadline: buildDeadlineValue(deadlineDate, deadlineTime),
        recurrence_rule: form.recurrence_rule ? (form.recurrence_rule.value || null) : null,
        tz: getBrowserTimezone() || null,
    };

    try {
        const resp = await fetch('/api/tasks/', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) return showToast(data.error || `HTTP ${resp.status}`, 'error');
        form.reset();
        form.priority.value = 'Medium';
        form.category.value = 'Other';
        document.getElementById('new-custom-category').style.display = 'none';
        showToast('Task added.', 'success');
        window.dispatchEvent(new CustomEvent('planova:refreshnotifications'));
        await loadCategories();
        loadTasks();
    } catch (e) {
        console.error('Failed to create task:', e);
        showToast('Failed to create task.', 'error');
    }
}

function openEditModal(task) {
    const form = document.getElementById('edit-task-form');
    form.id.value = task.id;
    form.title.value = task.title;
    form.description.value = task.description || '';
    form.priority.value = task.priority || 'Medium';
    form.status.value = task.status === 'Overdue' ? 'Pending' : (task.status || 'Pending');
    syncCategorySelect(form.category, document.getElementById('edit-custom-category'), task.category || 'Other');
    form.start_date.value = task.start_date ? task.start_date.split('T')[0] : '';
    if (task.deadline) {
        const [dPart, tPart] = task.deadline.split('T');
        form.deadline.value = dPart;
        form.deadline_time.value = (tPart && !tPart.startsWith('23:59')) ? tPart.slice(0, 5) : '';
    } else {
        form.deadline.value = '';
        form.deadline_time.value = '';
    }
    if (form.recurrence_rule) {
        form.recurrence_rule.value = task.recurrence_rule || '';
    }
    document.getElementById('edit-modal').style.display = 'flex';
}

function closeEditModal() {
    document.getElementById('edit-modal').style.display = 'none';
}

async function submitEditTask(event) {
    event.preventDefault();
    const form = event.target;
    const taskId = form.id.value;
    const startDate = form.start_date.value || null;
    const deadlineDate = form.deadline.value || null;
    const deadlineTime = form.deadline_time.value || null;
    if (deadlineTime && !deadlineDate) {
        return showToast('Please select a deadline date when specifying a deadline time.', 'error');
    }
    if (startDate && deadlineDate && deadlineDate < startDate) {
        return showToast('Deadline date cannot be earlier than start date.', 'error');
    }

    const payload = {
        title: form.title.value.trim(),
        description: form.description.value.trim() || null,
        priority: form.priority.value,
        status: form.status.value,
        category: resolveCategoryValue(form.category, document.getElementById('edit-custom-category')),
        start_date: startDate,
        deadline: buildDeadlineValue(deadlineDate, deadlineTime),
        recurrence_rule: form.recurrence_rule ? (form.recurrence_rule.value || null) : null,
        tz: getBrowserTimezone() || null,
    };
    const ok = await updateTask(taskId, payload, 'Task updated.');
    if (ok) {
        closeEditModal();
        loadCategories();
    }
}

async function updateTask(taskId, data, successMsg = null) {
    const payload = { ...data };
    if (!payload.tz) {
        const tz = getBrowserTimezone();
        if (tz) payload.tz = tz;
    }
    try {
        const resp = await fetch(`/api/tasks/${taskId}`, {
            method: 'PATCH',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload),
        });
        const body = await resp.json();
        if (!resp.ok) {
            showToast(body.error || `HTTP ${resp.status}`, 'error');
            return false;
        }
        if (body.next_occurrence) {
            const nextRef = body.next_occurrence.deadline || body.next_occurrence.start_date;
            const nextDateStr = nextRef ? formatDateLabel(nextRef) : 'next cycle';
            showToast(`Task completed! Next occurrence scheduled (${nextDateStr}).`, 'success');
        } else if (successMsg) {
            showToast(successMsg, 'success');
        }
        window.dispatchEvent(new CustomEvent('planova:refreshnotifications'));
        loadTasks();
        return true;
    } catch (e) {
        console.error('Failed to update task:', e);
        showToast('Failed to update task.', 'error');
        return false;
    }
}

async function deleteTask(taskId) {
    if (!confirm('Are you sure you want to delete this task?')) return;
    try {
        const resp = await fetch(`/api/tasks/${taskId}`, { method: 'DELETE' });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        showToast('Task deleted.', 'success');
        loadTasks();
    } catch (e) {
        console.error('Failed to delete task:', e);
        showToast('Failed to delete task.', 'error');
    }
}

function escapeHtml(str) {
    const div = document.createElement('div');
    div.appendChild(document.createTextNode(String(str ?? '')));
    return div.innerHTML;
}
