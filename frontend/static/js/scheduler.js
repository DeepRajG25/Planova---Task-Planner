// static/js/scheduler.js
(function () {
    const OPTIONS = window.PLANOVA_SCHEDULER_OPTIONS || {
        categories: ['Personal', 'Health & Fitness', 'Academics', 'Household', 'Work', 'Finance', 'Meals', 'Other'],
        meal_types: ['Breakfast', 'Lunch', 'Evening Snacks', 'Dinner', 'Custom Meal'],
        weekdays: [
            { value: 0, name: 'Monday', short: 'Mon' },
            { value: 1, name: 'Tuesday', short: 'Tue' },
            { value: 2, name: 'Wednesday', short: 'Wed' },
            { value: 3, name: 'Thursday', short: 'Thu' },
            { value: 4, name: 'Friday', short: 'Fri' },
            { value: 5, name: 'Saturday', short: 'Sat' },
            { value: 6, name: 'Sunday', short: 'Sun' },
        ],
    };

    const state = {
        tab: 'weekly',
        anchorDate: todayLocal(),
        routines: [],
        occurrences: [],
        selectedOccParentId: null,
        editingMealId: null,
    };

    function todayLocal() {
        const now = new Date();
        return new Date(now.getFullYear(), now.getMonth(), now.getDate());
    }

    function toIso(d) {
        const y = d.getFullYear();
        const m = String(d.getMonth() + 1).padStart(2, '0');
        const day = String(d.getDate()).padStart(2, '0');
        return `${y}-${m}-${day}`;
    }

    function toDmy(iso) {
        if (!iso || typeof iso !== 'string') return '';
        const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
        return m ? `${m[3]}/${m[2]}/${m[1]}` : iso;
    }

    function startOfWeek(d) {
        const copy = new Date(d.getFullYear(), d.getMonth(), d.getDate());
        const jsDay = copy.getDay(); // 0=Sun..6=Sat
        const diff = jsDay === 0 ? -6 : 1 - jsDay; // Monday start
        copy.setDate(copy.getDate() + diff);
        return copy;
    }

    function addDays(d, n) {
        const copy = new Date(d.getFullYear(), d.getMonth(), d.getDate());
        copy.setDate(copy.getDate() + n);
        return copy;
    }

    function escapeHtml(str) {
        return String(str ?? '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function notify(msg, type = 'info') {
        if (typeof window.showToast === 'function') {
            window.showToast(msg, type);
        } else {
            alert(msg);
        }
    }

    async function api(url, options = {}) {
        const resp = await fetch(url, {
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
            ...options,
        });
        let data = {};
        try {
            data = await resp.json();
        } catch (e) {
            data = {};
        }
        if (!resp.ok) {
            const err = new Error(data.error || `Request failed (${resp.status})`);
            err.status = resp.status;
            err.details = data.details || data;
            throw err;
        }
        return data;
    }

    // ---- Overview ----
    async function loadOverview() {
        try {
            const data = await api('/api/scheduler/overview');
            document.getElementById('sched-stat-active').textContent = data.active_routines;
            document.getElementById('sched-stat-today').textContent = data.todays_scheduled;
            document.getElementById('sched-stat-today-sub').textContent =
                `${data.todays_routines.length} routines · ${data.todays_meals.length} meals`;
            document.getElementById('sched-stat-completed').textContent = data.completed_this_week;
            document.getElementById('sched-stat-rate').textContent =
                `${data.weekly_completion_pct}% of ${data.total_this_week} this week`;
            document.getElementById('sched-stat-upcoming').textContent = data.upcoming_count;
        } catch (err) {
            notify(err.message, 'error');
        }
    }

    // ---- Period Label & Navigation ----
    function updatePeriodLabel() {
        const el = document.getElementById('sched-period-label');
        if (!el) return;
        if (state.tab === 'monthly') {
            el.textContent = state.anchorDate.toLocaleDateString(undefined, { month: 'long', year: 'numeric' });
        } else {
            const ws = startOfWeek(state.anchorDate);
            const we = addDays(ws, 6);
            el.textContent = `${toDmy(toIso(ws))} – ${toDmy(toIso(we))}`;
        }
    }

    async function refreshCurrentView() {
        updatePeriodLabel();
        await Promise.all([loadOverview(), loadAllRoutines()]);
        if (state.tab === 'weekly') {
            await loadWeeklyView();
        } else if (state.tab === 'monthly') {
            await loadMonthlyView();
        } else {
            await loadMealView();
        }
    }

    async function loadAllRoutines() {
        try {
            state.routines = await api('/api/scheduler/routines');
        } catch (err) {
            notify(err.message, 'error');
            state.routines = [];
        }
    }

    // ---- Weekly View ----
    async function loadWeeklyView() {
        const ws = startOfWeek(state.anchorDate);
        const we = addDays(ws, 6);
        const grid = document.getElementById('sched-weekly-grid');
        grid.innerHTML = '<div class="sched-empty" style="grid-column:1/-1;">Loading weekly schedule...</div>';

        try {
            const occs = await api(`/api/scheduler/occurrences?start=${toIso(ws)}&end=${toIso(we)}`);
            state.occurrences = occs;
            renderWeeklyGrid(ws, occs);
            renderWeeklyRoutinesList();
        } catch (err) {
            grid.innerHTML = `<div class="sched-empty" style="grid-column:1/-1;">${escapeHtml(err.message)}</div>`;
        }
    }

    function renderWeeklyGrid(ws, occs) {
        const grid = document.getElementById('sched-weekly-grid');
        const todayStr = toIso(todayLocal());
        grid.innerHTML = '';

        for (let i = 0; i < 7; i++) {
            const dayDate = addDays(ws, i);
            const iso = toIso(dayDate);
            const dayItems = occs.filter((o) => o.scheduled_date === iso);

            const col = document.createElement('div');
            col.className = `sched-day-col${iso === todayStr ? ' is-today' : ''}`;
            const dayName = OPTIONS.weekdays[i].short;

            col.innerHTML = `
                <div class="sched-day-header">
                    <span class="sched-day-name">${escapeHtml(dayName)}</span>
                    <span class="sched-day-date">${escapeHtml(toDmy(iso).slice(0, 5))}</span>
                </div>
            `;

            if (!dayItems.length) {
                const empty = document.createElement('p');
                empty.className = 'sched-stat-sub';
                empty.style.marginTop = '8px';
                empty.textContent = 'No activities scheduled.';
                col.appendChild(empty);
            } else {
                dayItems.forEach((occ) => col.appendChild(buildOccurrenceCard(occ)));
            }
            grid.appendChild(col);
        }
    }

    function buildOccurrenceCard(occ) {
        const card = document.createElement('div');
        const statusCls = occ.status === 'Completed' ? ' is-completed' : (occ.status === 'Skipped' ? ' is-skipped' : '');
        card.className = `sched-occ-card${statusCls}`;
        card.style.borderLeftColor = occ.color || '#7b2cbf';

        const timeLabel = occ.start_time
            ? (occ.end_time ? `${occ.start_time}–${occ.end_time}` : occ.start_time)
            : 'Anytime';
        const typeBadge = occ.entry_type === 'meal'
            ? `<span class="sched-badge sched-badge-meal">${escapeHtml(occ.meal_type || 'Meal')}</span>`
            : `<span class="sched-badge">${escapeHtml(occ.category)}</span>`;

        card.innerHTML = `
            <div class="sched-occ-top">
                <button type="button" class="sched-occ-title" data-open-occ="${occ.id}">${escapeHtml(occ.title)}</button>
            </div>
            <div class="sched-occ-meta">
                <span>${escapeHtml(timeLabel)}</span>
                ${typeBadge}
            </div>
            <div class="sched-occ-actions">
                <button type="button" class="sched-mini-btn${occ.status === 'Completed' ? ' is-done' : ''}" data-occ-action="${occ.status === 'Completed' ? 'reset' : 'complete'}" data-occ-id="${occ.id}">
                    ${occ.status === 'Completed' ? 'Done ✓' : 'Complete'}
                </button>
                <button type="button" class="sched-mini-btn${occ.status === 'Skipped' ? ' is-skip' : ''}" data-occ-action="${occ.status === 'Skipped' ? 'reset' : 'skip'}" data-occ-id="${occ.id}">
                    ${occ.status === 'Skipped' ? 'Skipped' : 'Skip'}
                </button>
            </div>
        `;
        return card;
    }

    function renderWeeklyRoutinesList() {
        const list = document.getElementById('sched-weekly-routines-list');
        const catFilter = document.getElementById('sched-category-filter').value;
        const filtered = state.routines.filter((r) => {
            if (r.entry_type !== 'routine' || r.recurrence_type !== 'weekly') return false;
            if (catFilter && r.category !== catFilter) return false;
            return true;
        });

        if (!filtered.length) {
            list.innerHTML = `
                <div class="sched-empty" style="grid-column:1/-1;">
                    <h3>No weekly routines yet</h3>
                    <p>Create a routine like Gym (Mon, Wed, Fri) or use Bulk Weekly Setup to plan your week.</p>
                </div>`;
            return;
        }
        list.innerHTML = '';
        filtered.forEach((r) => list.appendChild(buildRoutineCard(r)));
    }

    function buildRoutineCard(r) {
        const card = document.createElement('div');
        card.className = `sched-routine-card${r.is_active ? '' : ' is-paused'}`;
        card.style.borderLeftColor = r.is_active ? (r.color || '#7b2cbf') : '';

        const timeLabel = r.start_time
            ? (r.end_time ? `${r.start_time}–${r.end_time}` : r.start_time)
            : 'Flexible time';
        const statusBadge = r.is_active
            ? '<span class="sched-badge sched-badge-active">Active</span>'
            : '<span class="sched-badge sched-badge-paused">Paused</span>';

        card.innerHTML = `
            <div class="sched-routine-card-header">
                <span class="sched-routine-title">${escapeHtml(r.title)}</span>
                ${statusBadge}
            </div>
            <div class="sched-occ-meta">
                <span class="sched-badge">${escapeHtml(r.category)}</span>
                <span>${escapeHtml(r.recurrence_summary)}</span>
                <span>· ${escapeHtml(timeLabel)}</span>
            </div>
            ${r.description ? `<p class="sched-stat-sub">${escapeHtml(r.description)}</p>` : ''}
            <div class="sched-routine-actions">
                <button type="button" class="sched-mini-btn" data-routine-edit="${r.id}">Edit</button>
                <button type="button" class="sched-mini-btn" data-routine-toggle="${r.id}" data-active="${r.is_active ? '1' : '0'}">${r.is_active ? 'Pause' : 'Resume'}</button>
                <button type="button" class="sched-mini-btn" data-routine-delete="${r.id}" style="color:var(--danger);">Delete</button>
            </div>
        `;
        return card;
    }

    // ---- Monthly View ----
    async function loadMonthlyView() {
        const routinesList = document.getElementById('sched-monthly-routines-list');
        const occList = document.getElementById('sched-monthly-occurrences-list');

        const monthlyRoutines = state.routines.filter(
            (r) => r.entry_type === 'routine' && r.recurrence_type === 'monthly'
        );
        if (!monthlyRoutines.length) {
            routinesList.innerHTML = `
                <div class="sched-empty" style="grid-column:1/-1;">
                    <h3>No monthly routines yet</h3>
                    <p>Schedule recurring monthly activities like paying bills on the 5th or deep cleaning on the last Sunday.</p>
                </div>`;
        } else {
            routinesList.innerHTML = '';
            monthlyRoutines.forEach((r) => routinesList.appendChild(buildRoutineCard(r)));
        }

        const firstDay = new Date(state.anchorDate.getFullYear(), state.anchorDate.getMonth(), 1);
        const lastDay = new Date(state.anchorDate.getFullYear(), state.anchorDate.getMonth() + 1, 0);
        try {
            const occs = await api(`/api/scheduler/occurrences?start=${toIso(firstDay)}&end=${toIso(lastDay)}&entry_type=routine`);
            state.occurrences = occs;
            const monthlyOccs = occs.filter((o) => o.recurrence_type === 'monthly');
            if (!monthlyOccs.length) {
                occList.innerHTML = '<div class="sched-empty" style="grid-column:1/-1;">No monthly routine occurrences in this month.</div>';
            } else {
                occList.innerHTML = '';
                monthlyOccs.forEach((occ) => {
                    const wrap = buildOccurrenceCard(occ);
                    const dateEl = document.createElement('span');
                    dateEl.className = 'sched-badge';
                    dateEl.textContent = toDmy(occ.scheduled_date);
                    wrap.querySelector('.sched-occ-meta').prepend(dateEl);
                    occList.appendChild(wrap);
                });
            }
        } catch (err) {
            occList.innerHTML = `<div class="sched-empty" style="grid-column:1/-1;">${escapeHtml(err.message)}</div>`;
        }
    }

    // ---- Meal Planner View ----
    async function loadMealView() {
        const ws = startOfWeek(state.anchorDate);
        const wrap = document.getElementById('sched-meal-matrix-wrap');
        wrap.innerHTML = '<div class="sched-empty">Loading meal plan...</div>';
        try {
            const plan = await api(`/api/scheduler/meals/weekly?week_start=${toIso(ws)}`);
            state.occurrences = plan.days.flatMap((d) => d.meals);
            renderMealMatrix(plan);
        } catch (err) {
            wrap.innerHTML = `<div class="sched-empty">${escapeHtml(err.message)}</div>`;
        }
    }

    function renderMealMatrix(plan) {
        const wrap = document.getElementById('sched-meal-matrix-wrap');
        const mealTypes = plan.meal_types || OPTIONS.meal_types;

        const thead = `
            <thead>
                <tr>
                    <th>Day</th>
                    ${mealTypes.map((mt) => `<th>${escapeHtml(mt)}</th>`).join('')}
                </tr>
            </thead>
        `;

        const tbodyRows = plan.days.map((day) => {
            const cells = mealTypes.map((mt) => {
                const items = day.by_type[mt] || [];
                const chips = items.map((m) => {
                    const stCls = m.status === 'Completed' ? ' is-completed' : (m.status === 'Skipped' ? ' is-skipped' : '');
                    return `
                        <div class="meal-chip${stCls}" data-open-occ="${m.id}" title="${escapeHtml(m.title)}">
                            <strong>${escapeHtml(m.title)}</strong>
                            ${m.start_time ? `<div class="sched-stat-sub">${escapeHtml(m.start_time)}</div>` : ''}
                        </div>`;
                }).join('');
                return `
                    <td>
                        ${chips}
                        <button type="button" class="meal-add-slot-btn" data-add-meal-day="${day.weekday}" data-add-meal-type="${escapeHtml(mt)}">+ Add</button>
                    </td>`;
            }).join('');

            return `
                <tr>
                    <td class="meal-day-cell">
                        <div>${escapeHtml(day.name)}</div>
                        <div class="sched-stat-sub">${escapeHtml(toDmy(day.date))}</div>
                    </td>
                    ${cells}
                </tr>`;
        }).join('');

        wrap.innerHTML = `<table class="meal-matrix">${thead}<tbody>${tbodyRows}</tbody></table>`;
    }

    // ---- Routine Modal ----
    function syncRecurrenceFields() {
        const freq = document.getElementById('routine-recurrence-type').value;
        document.getElementById('routine-weekly-fields').style.display = freq === 'weekly' ? 'block' : 'none';
        document.getElementById('routine-monthly-fields').style.display = freq === 'monthly' ? 'block' : 'none';
        const mode = document.getElementById('routine-monthly-mode').value;
        document.getElementById('routine-monthly-dom-group').style.display = mode === 'day_of_month' ? 'block' : 'none';
        document.getElementById('routine-monthly-nth-group').style.display = mode === 'nth_weekday' ? 'grid' : 'none';
    }

    function openRoutineModal(routine = null, defaultFreq = 'weekly') {
        const form = document.getElementById('routine-form');
        form.reset();
        document.getElementById('routine-id').value = routine ? routine.id : '';
        document.getElementById('routine-modal-title').textContent = routine ? 'Edit Routine' : 'Create Routine';
        document.getElementById('delete-routine-btn').style.display = routine ? 'inline-flex' : 'none';
        document.getElementById('routine-scope-group').style.display = routine ? 'block' : 'none';

        document.querySelectorAll('#routine-weekdays-group input[type="checkbox"]').forEach((cb) => {
            cb.checked = false;
        });

        if (routine) {
            document.getElementById('routine-title').value = routine.title || '';
            document.getElementById('routine-desc').value = routine.description || '';
            document.getElementById('routine-category').value = routine.category || 'Personal';
            document.getElementById('routine-recurrence-type').value = routine.recurrence_type || 'weekly';
            document.getElementById('routine-start-time').value = routine.start_time || '';
            document.getElementById('routine-end-time').value = routine.end_time || '';
            document.getElementById('routine-start-date').value = routine.start_date || toIso(todayLocal());
            document.getElementById('routine-end-date').value = routine.end_date || '';
            document.getElementById('routine-reminder-enabled').checked = Boolean(routine.reminder_enabled);
            document.getElementById('routine-reminder-minutes').value = routine.reminder_minutes ?? 15;
            document.getElementById('routine-is-active').checked = Boolean(routine.is_active);

            const cfg = routine.recurrence_config || {};
            if (routine.recurrence_type === 'weekly') {
                const days = new Set(cfg.weekdays || []);
                document.querySelectorAll('#routine-weekdays-group input[type="checkbox"]').forEach((cb) => {
                    cb.checked = days.has(Number(cb.value));
                });
                document.getElementById('routine-interval-weeks').value = cfg.interval_weeks || 1;
            } else {
                const mode = cfg.mode || 'day_of_month';
                document.getElementById('routine-monthly-mode').value = mode;
                document.getElementById('routine-interval-months').value = cfg.interval_months || 1;
                if (mode === 'day_of_month') {
                    document.getElementById('routine-monthly-day').value = String(cfg.day ?? 1);
                } else {
                    document.getElementById('routine-monthly-week').value = String(cfg.week ?? 1);
                    document.getElementById('routine-monthly-weekday').value = String(cfg.weekday ?? 0);
                }
            }
        } else {
            document.getElementById('routine-recurrence-type').value = defaultFreq;
            document.getElementById('routine-start-date').value = toIso(todayLocal());
            document.getElementById('routine-end-date').value = '';
            document.getElementById('routine-is-active').checked = true;
            document.getElementById('routine-reminder-enabled').checked = false;
            document.getElementById('routine-reminder-minutes').value = 15;
        }

        syncRecurrenceFields();
        document.getElementById('routine-modal').style.display = 'flex';
    }

    function closeRoutineModal() {
        document.getElementById('routine-modal').style.display = 'none';
    }

    async function handleRoutineSubmit(e) {
        e.preventDefault();
        const id = document.getElementById('routine-id').value;
        const freq = document.getElementById('routine-recurrence-type').value;

        let recurrence_config;
        if (freq === 'weekly') {
            const weekdays = Array.from(
                document.querySelectorAll('#routine-weekdays-group input[type="checkbox"]:checked')
            ).map((cb) => Number(cb.value));
            if (!weekdays.length) {
                notify('Please select at least one weekday.', 'warning');
                return;
            }
            recurrence_config = {
                weekdays,
                interval_weeks: Number(document.getElementById('routine-interval-weeks').value) || 1,
            };
        } else {
            const mode = document.getElementById('routine-monthly-mode').value;
            const interval_months = Number(document.getElementById('routine-interval-months').value) || 1;
            if (mode === 'day_of_month') {
                const rawDay = document.getElementById('routine-monthly-day').value;
                recurrence_config = {
                    mode: 'day_of_month',
                    day: rawDay === 'last' ? 'last' : Number(rawDay),
                    interval_months,
                };
            } else {
                recurrence_config = {
                    mode: 'nth_weekday',
                    week: Number(document.getElementById('routine-monthly-week').value),
                    weekday: Number(document.getElementById('routine-monthly-weekday').value),
                    interval_months,
                };
            }
        }

        const payload = {
            entry_type: 'routine',
            title: document.getElementById('routine-title').value.trim(),
            description: document.getElementById('routine-desc').value.trim(),
            category: document.getElementById('routine-category').value,
            recurrence_type: freq,
            recurrence_config,
            start_time: document.getElementById('routine-start-time').value || null,
            end_time: document.getElementById('routine-end-time').value || null,
            start_date: document.getElementById('routine-start-date').value,
            end_date: document.getElementById('routine-end-date').value || null,
            reminder_enabled: document.getElementById('routine-reminder-enabled').checked,
            reminder_minutes: Number(document.getElementById('routine-reminder-minutes').value) || 15,
            is_active: document.getElementById('routine-is-active').checked,
        };

        try {
            if (id) {
                payload.apply_scope = document.getElementById('routine-apply-scope').value;
                await api(`/api/scheduler/routines/${id}`, { method: 'PATCH', body: JSON.stringify(payload) });
                notify('Routine updated!', 'success');
            } else {
                await api('/api/scheduler/routines', { method: 'POST', body: JSON.stringify(payload) });
                notify('Routine created!', 'success');
            }
            closeRoutineModal();
            await refreshCurrentView();
        } catch (err) {
            notify(err.message, 'error');
        }
    }

    // ---- Meal Modal ----
    function openMealModal(opts = {}) {
        const form = document.getElementById('meal-form');
        form.reset();
        const routine = opts.routine || null;
        state.editingMealId = routine ? routine.id : null;
        document.getElementById('meal-id').value = routine ? routine.id : '';
        document.getElementById('meal-modal-title').textContent = routine ? 'Edit Meal' : 'Add Meal';
        document.getElementById('delete-meal-btn').style.display = routine ? 'inline-flex' : 'none';

        document.querySelectorAll('#meal-weekdays-group input[type="checkbox"]').forEach((cb) => {
            cb.checked = false;
        });

        if (routine) {
            document.getElementById('meal-name').value = routine.title || '';
            document.getElementById('meal-type').value = routine.meal_type || 'Breakfast';
            document.getElementById('meal-time').value = routine.start_time || '';
            document.getElementById('meal-notes').value = routine.description || '';
            document.getElementById('meal-reminder-enabled').checked = Boolean(routine.reminder_enabled);
            const cfg = routine.recurrence_config || {};
            const days = new Set(cfg.weekdays || []);
            document.querySelectorAll('#meal-weekdays-group input[type="checkbox"]').forEach((cb) => {
                cb.checked = days.has(Number(cb.value));
            });
            document.getElementById('meal-single-week').checked = Boolean(cfg.specific_week_start);
        } else {
            if (opts.mealType) document.getElementById('meal-type').value = opts.mealType;
            if (opts.weekday !== undefined && opts.weekday !== null) {
                const cb = document.querySelector(`#meal-weekdays-group input[value="${opts.weekday}"]`);
                if (cb) cb.checked = true;
            }
        }
        document.getElementById('meal-modal').style.display = 'flex';
    }

    function closeMealModal() {
        document.getElementById('meal-modal').style.display = 'none';
    }

    async function handleMealSubmit(e) {
        e.preventDefault();
        const id = document.getElementById('meal-id').value;
        const weekdays = Array.from(
            document.querySelectorAll('#meal-weekdays-group input[type="checkbox"]:checked')
        ).map((cb) => Number(cb.value));
        if (!weekdays.length) {
            notify('Select at least one day for this meal.', 'warning');
            return;
        }
        const singleWeek = document.getElementById('meal-single-week').checked;
        const recCfg = { weekdays, interval_weeks: 1 };
        if (singleWeek) {
            recCfg.specific_week_start = toIso(startOfWeek(state.anchorDate));
        }

        const payload = {
            entry_type: 'meal',
            title: document.getElementById('meal-name').value.trim(),
            meal_type: document.getElementById('meal-type').value,
            description: document.getElementById('meal-notes').value.trim(),
            category: 'Meals',
            recurrence_type: 'weekly',
            recurrence_config: recCfg,
            start_time: document.getElementById('meal-time').value || null,
            start_date: toIso(startOfWeek(state.anchorDate)),
            reminder_enabled: document.getElementById('meal-reminder-enabled').checked,
            reminder_minutes: 15,
            is_active: true,
        };

        try {
            if (id) {
                await api(`/api/scheduler/routines/${id}`, { method: 'PATCH', body: JSON.stringify(payload) });
                notify('Meal updated!', 'success');
            } else {
                await api('/api/scheduler/routines', { method: 'POST', body: JSON.stringify(payload) });
                notify('Meal added to your plan!', 'success');
            }
            closeMealModal();
            await refreshCurrentView();
        } catch (err) {
            notify(err.message, 'error');
        }
    }

    // ---- Bulk Timetable Modal ----
    function buildBulkRow(index) {
        const row = document.createElement('div');
        row.className = 'bulk-row-card';
        const catOptions = OPTIONS.categories
            .map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`)
            .join('');
        const dayPills = OPTIONS.weekdays
            .map((wd) => `
                <label class="weekday-pill">
                    <input type="checkbox" data-bulk-day value="${wd.value}">
                    <span>${escapeHtml(wd.short)}</span>
                </label>`)
            .join('');

        row.innerHTML = `
            <div class="bulk-row-grid">
                <div>
                    <label>Activity Title *</label>
                    <input type="text" data-bulk-title maxlength="200" placeholder="e.g. Morning Walk" required>
                </div>
                <div>
                    <label>Category</label>
                    <select data-bulk-category>${catOptions}</select>
                </div>
                <div>
                    <label>Start Time</label>
                    <input type="time" data-bulk-start>
                </div>
                <div>
                    <label>End Time</label>
                    <input type="time" data-bulk-end>
                </div>
                <button type="button" class="btn-secondary btn-sm" data-bulk-remove aria-label="Remove row">Remove</button>
            </div>
            <div class="weekday-pill-grid">${dayPills}</div>
        `;
        row.querySelector('[data-bulk-remove]').addEventListener('click', () => {
            if (document.querySelectorAll('#bulk-rows-container .bulk-row-card').length > 1) {
                row.remove();
            } else {
                notify('At least one row is required.', 'info');
            }
        });
        return row;
    }

    function openBulkModal() {
        const container = document.getElementById('bulk-rows-container');
        container.innerHTML = '';
        container.appendChild(buildBulkRow(0));
        container.appendChild(buildBulkRow(1));
        const cbox = document.getElementById('bulk-conflicts-box');
        cbox.style.display = 'none';
        cbox.innerHTML = '';
        document.getElementById('bulk-modal').style.display = 'flex';
    }

    function closeBulkModal() {
        document.getElementById('bulk-modal').style.display = 'none';
    }

    async function handleBulkSubmit(e) {
        e.preventDefault();
        const cbox = document.getElementById('bulk-conflicts-box');
        cbox.style.display = 'none';
        cbox.innerHTML = '';

        const rows = Array.from(document.querySelectorAll('#bulk-rows-container .bulk-row-card'));
        const items = [];
        const todayIso = toIso(todayLocal());

        for (let i = 0; i < rows.length; i++) {
            const row = rows[i];
            const title = row.querySelector('[data-bulk-title]').value.trim();
            const weekdays = Array.from(row.querySelectorAll('[data-bulk-day]:checked')).map((cb) => Number(cb.value));
            if (!title) {
                notify(`Row #${i + 1}: Activity title is required.`, 'warning');
                return;
            }
            if (!weekdays.length) {
                notify(`Row #${i + 1}: Select at least one weekday.`, 'warning');
                return;
            }
            items.push({
                entry_type: 'routine',
                title,
                category: row.querySelector('[data-bulk-category]').value,
                recurrence_type: 'weekly',
                recurrence_config: { weekdays, interval_weeks: 1 },
                start_time: row.querySelector('[data-bulk-start]').value || null,
                end_time: row.querySelector('[data-bulk-end]').value || null,
                start_date: todayIso,
                is_active: true,
            });
        }

        try {
            const res = await api('/api/scheduler/routines/bulk', {
                method: 'POST',
                body: JSON.stringify({ items, check_conflicts: true }),
            });
            notify(`Added ${res.created_count} routines to your weekly schedule!`, 'success');
            closeBulkModal();
            await refreshCurrentView();
        } catch (err) {
            if (err.status === 409 && err.details && Array.isArray(err.details.conflicts)) {
                cbox.innerHTML = `<strong>Time conflicts found:</strong><ul>${err.details.conflicts.map((c) => `<li>${escapeHtml(c)}</li>`).join('')}</ul>`;
                cbox.style.display = 'block';
            } else {
                notify(err.message, 'error');
            }
        }
    }

    // ---- Occurrence Details Modal ----
    function openOccurrenceModal(occId) {
        const occ = state.occurrences.find((o) => o.id === Number(occId));
        if (!occ) return;
        state.selectedOccParentId = occ.routine_id;
        document.getElementById('occ-id').value = occ.id;
        document.getElementById('occ-modal-title').textContent = occ.title;
        document.getElementById('occ-meta').textContent =
            `${toDmy(occ.scheduled_date)} · ${occ.category} · ${occ.recurrence_summary}`;
        document.getElementById('occ-title-override').value = occ.title;
        document.getElementById('occ-start-time').value = occ.start_time || '';
        document.getElementById('occ-end-time').value = occ.end_time || '';
        document.getElementById('occ-status').value = occ.status;
        document.getElementById('occ-notes').value = occ.notes || '';
        document.getElementById('occ-modal').style.display = 'flex';
    }

    function closeOccurrenceModal() {
        document.getElementById('occ-modal').style.display = 'none';
    }

    async function handleOccSubmit(e) {
        e.preventDefault();
        const occId = document.getElementById('occ-id').value;
        try {
            await api(`/api/scheduler/occurrences/${occId}`, {
                method: 'PATCH',
                body: JSON.stringify({
                    title: document.getElementById('occ-title-override').value.trim(),
                    start_time: document.getElementById('occ-start-time').value || null,
                    end_time: document.getElementById('occ-end-time').value || null,
                    status: document.getElementById('occ-status').value,
                    notes: document.getElementById('occ-notes').value.trim(),
                }),
            });
            notify('Occurrence updated.', 'success');
            closeOccurrenceModal();
            await refreshCurrentView();
        } catch (err) {
            notify(err.message, 'error');
        }
    }

    // ---- Tab Switching ----
    function switchTab(tabName) {
        state.tab = tabName;
        document.querySelectorAll('.sched-tab').forEach((btn) => {
            const active = btn.dataset.schedTab === tabName;
            btn.classList.toggle('active', active);
            btn.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        document.getElementById('sched-panel-weekly').hidden = tabName !== 'weekly';
        document.getElementById('sched-panel-monthly').hidden = tabName !== 'monthly';
        document.getElementById('sched-panel-meals').hidden = tabName !== 'meals';
        refreshCurrentView();
    }

    // ---- Delegated Click Events ----
    document.addEventListener('click', async (e) => {
        const occOpen = e.target.closest('[data-open-occ]');
        if (occOpen) {
            openOccurrenceModal(occOpen.dataset.openOcc);
            return;
        }

        const occAction = e.target.closest('[data-occ-action]');
        if (occAction) {
            const id = occAction.dataset.occId;
            const action = occAction.dataset.occAction;
            try {
                await api(`/api/scheduler/occurrences/${id}/${action}`, { method: 'POST' });
                notify(
                    action === 'complete' ? 'Marked as completed.' : action === 'skip' ? 'Occurrence skipped.' : 'Reset to pending.',
                    'success'
                );
                await refreshCurrentView();
            } catch (err) {
                notify(err.message, 'error');
            }
            return;
        }

        const editBtn = e.target.closest('[data-routine-edit]');
        if (editBtn) {
            const routine = state.routines.find((r) => r.id === Number(editBtn.dataset.routineEdit));
            if (routine) {
                if (routine.entry_type === 'meal') openMealModal({ routine });
                else openRoutineModal(routine);
            }
            return;
        }

        const toggleBtn = e.target.closest('[data-routine-toggle]');
        if (toggleBtn) {
            const id = toggleBtn.dataset.routineToggle;
            const isActive = toggleBtn.dataset.active === '1';
            try {
                await api(`/api/scheduler/routines/${id}/${isActive ? 'pause' : 'resume'}`, { method: 'POST' });
                notify(isActive ? 'Routine paused.' : 'Routine resumed.', 'info');
                await refreshCurrentView();
            } catch (err) {
                notify(err.message, 'error');
            }
            return;
        }

        const delBtn = e.target.closest('[data-routine-delete]');
        if (delBtn) {
            if (!confirm('Delete this routine and all its scheduled occurrences?')) return;
            try {
                await api(`/api/scheduler/routines/${delBtn.dataset.routineDelete}`, { method: 'DELETE' });
                notify('Routine deleted.', 'success');
                await refreshCurrentView();
            } catch (err) {
                notify(err.message, 'error');
            }
            return;
        }

        const mealSlotBtn = e.target.closest('[data-add-meal-day]');
        if (mealSlotBtn) {
            openMealModal({
                weekday: Number(mealSlotBtn.dataset.addMealDay),
                mealType: mealSlotBtn.dataset.addMealType,
            });
        }
    });

    // ---- Init ----
    document.addEventListener('DOMContentLoaded', async () => {
        document.querySelectorAll('.sched-tab').forEach((btn) => {
            btn.addEventListener('click', () => switchTab(btn.dataset.schedTab));
        });

        document.getElementById('sched-prev-btn').addEventListener('click', () => {
            if (state.tab === 'monthly') {
                state.anchorDate = new Date(state.anchorDate.getFullYear(), state.anchorDate.getMonth() - 1, 1);
            } else {
                state.anchorDate = addDays(state.anchorDate, -7);
            }
            refreshCurrentView();
        });
        document.getElementById('sched-next-btn').addEventListener('click', () => {
            if (state.tab === 'monthly') {
                state.anchorDate = new Date(state.anchorDate.getFullYear(), state.anchorDate.getMonth() + 1, 1);
            } else {
                state.anchorDate = addDays(state.anchorDate, 7);
            }
            refreshCurrentView();
        });
        document.getElementById('sched-today-btn').addEventListener('click', () => {
            state.anchorDate = todayLocal();
            refreshCurrentView();
        });

        document.getElementById('create-routine-btn').addEventListener('click', () => openRoutineModal(null, 'weekly'));
        document.getElementById('create-monthly-btn').addEventListener('click', () => openRoutineModal(null, 'monthly'));
        document.getElementById('create-meal-btn').addEventListener('click', () => openMealModal());
        document.getElementById('meal-panel-add-btn').addEventListener('click', () => openMealModal());
        document.getElementById('bulk-schedule-btn').addEventListener('click', openBulkModal);
        document.getElementById('bulk-add-row-btn').addEventListener('click', () => {
            const container = document.getElementById('bulk-rows-container');
            container.appendChild(buildBulkRow(container.children.length));
        });

        document.getElementById('routine-recurrence-type').addEventListener('change', syncRecurrenceFields);
        document.getElementById('routine-monthly-mode').addEventListener('change', syncRecurrenceFields);
        document.getElementById('sched-category-filter').addEventListener('change', renderWeeklyRoutinesList);

        document.getElementById('close-routine-modal').addEventListener('click', closeRoutineModal);
        document.getElementById('cancel-routine-btn').addEventListener('click', closeRoutineModal);
        document.getElementById('routine-form').addEventListener('submit', handleRoutineSubmit);
        document.getElementById('delete-routine-btn').addEventListener('click', async () => {
            const id = document.getElementById('routine-id').value;
            if (!id || !confirm('Delete this routine and all its scheduled occurrences?')) return;
            try {
                await api(`/api/scheduler/routines/${id}`, { method: 'DELETE' });
                notify('Routine deleted.', 'success');
                closeRoutineModal();
                await refreshCurrentView();
            } catch (err) {
                notify(err.message, 'error');
            }
        });

        document.getElementById('close-meal-modal').addEventListener('click', closeMealModal);
        document.getElementById('cancel-meal-btn').addEventListener('click', closeMealModal);
        document.getElementById('meal-form').addEventListener('submit', handleMealSubmit);
        document.getElementById('delete-meal-btn').addEventListener('click', async () => {
            const id = document.getElementById('meal-id').value;
            if (!id || !confirm('Delete this meal from your schedule?')) return;
            try {
                await api(`/api/scheduler/routines/${id}`, { method: 'DELETE' });
                notify('Meal deleted.', 'success');
                closeMealModal();
                await refreshCurrentView();
            } catch (err) {
                notify(err.message, 'error');
            }
        });

        document.getElementById('close-bulk-modal').addEventListener('click', closeBulkModal);
        document.getElementById('cancel-bulk-btn').addEventListener('click', closeBulkModal);
        document.getElementById('bulk-form').addEventListener('submit', handleBulkSubmit);

        document.getElementById('close-occ-modal').addEventListener('click', closeOccurrenceModal);
        document.getElementById('cancel-occ-btn').addEventListener('click', closeOccurrenceModal);
        document.getElementById('occ-form').addEventListener('submit', handleOccSubmit);
        document.getElementById('occ-edit-parent-btn').addEventListener('click', () => {
            const parent = state.routines.find((r) => r.id === Number(state.selectedOccParentId));
            closeOccurrenceModal();
            if (parent) {
                if (parent.entry_type === 'meal') openMealModal({ routine: parent });
                else openRoutineModal(parent);
            }
        });

        await refreshCurrentView();

        // Deep link: /scheduler?routine=<id>
        const params = new URLSearchParams(window.location.search);
        const targetId = params.get('routine');
        if (targetId) {
            const found = state.routines.find((r) => r.id === Number(targetId));
            if (found) {
                if (found.entry_type === 'meal') openMealModal({ routine: found });
                else openRoutineModal(found);
            }
        }
    });
})();
