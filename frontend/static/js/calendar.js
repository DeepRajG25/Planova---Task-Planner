// static/js/calendar.js
/**
 * Planova Calendar client:
 * - Monthly, Weekly, and Daily views with Prev / Today / Next navigation
 * - Standalone CalendarEvent CRUD (Add / Edit / Delete)
 * - Automatic live display of Tasks with deadlines (no duplicate entries)
 * - Yearly recurring Birthday Reminders with cake icon, gold indicator, and detail/edit/delete modals
 */

const calState = {
    view: 'month',
    currentDate: new Date(),
    items: [],
    selectedTask: null,
    selectedBirthday: null,
    savingBirthday: false,
};

const REMINDER_LABELS = {
    0: 'On the birthday',
    1: '1 day before',
    3: '3 days before',
    7: '7 days before',
};

document.addEventListener('DOMContentLoaded', () => {
    bindCalendarControls();
    refreshCalendar();
});

function bindCalendarControls() {
    document.getElementById('cal-prev').addEventListener('click', () => shiftPeriod(-1));
    document.getElementById('cal-next').addEventListener('click', () => shiftPeriod(1));
    document.getElementById('cal-today').addEventListener('click', () => {
        calState.currentDate = new Date();
        refreshCalendar();
    });

    document.querySelectorAll('.view-switcher .tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.view-switcher .tab-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            calState.view = btn.dataset.view;
            refreshCalendar();
        });
    });

    document.getElementById('add-event-btn').addEventListener('click', () => openEventModal(null));
    document.getElementById('close-event-modal').addEventListener('click', closeEventModal);
    document.getElementById('cancel-event-btn').addEventListener('click', closeEventModal);
    document.getElementById('event-form').addEventListener('submit', saveEvent);
    document.getElementById('delete-event-btn').addEventListener('click', deleteCurrentEvent);

    document.getElementById('close-cal-task-modal').addEventListener('click', () => {
        document.getElementById('cal-task-modal').style.display = 'none';
    });
    document.getElementById('cal-task-complete-btn').addEventListener('click', completeSelectedTask);

    // Birthday modal controls
    document.getElementById('add-birthday-btn').addEventListener('click', () => openBirthdayModal(null));
    document.getElementById('close-birthday-modal').addEventListener('click', closeBirthdayModal);
    document.getElementById('cancel-birthday-btn').addEventListener('click', closeBirthdayModal);
    document.getElementById('birthday-form').addEventListener('submit', saveBirthday);
    document.getElementById('delete-birthday-btn').addEventListener('click', () => {
        const id = document.getElementById('birthday-form').id.value;
        if (id) deleteBirthdayById(id);
    });

    // Birthday detail modal controls
    document.getElementById('close-bday-view-modal').addEventListener('click', closeBirthdayViewModal);
    document.getElementById('bday-view-close-btn').addEventListener('click', closeBirthdayViewModal);
    document.getElementById('bday-view-edit-btn').addEventListener('click', () => {
        const current = calState.selectedBirthday;
        closeBirthdayViewModal();
        if (current) openBirthdayModal(current);
    });
    document.getElementById('bday-view-delete-btn').addEventListener('click', () => {
        if (calState.selectedBirthday) {
            deleteBirthdayById(calState.selectedBirthday.birthday_id);
        }
    });

    // Set max birth date to today
    const dobInput = document.getElementById('bday-dob');
    if (dobInput) dobInput.max = toYMD(new Date());
}

function shiftPeriod(delta) {
    const d = new Date(calState.currentDate);
    if (calState.view === 'month') d.setMonth(d.getMonth() + delta);
    else if (calState.view === 'week') d.setDate(d.getDate() + delta * 7);
    else d.setDate(d.getDate() + delta);
    calState.currentDate = d;
    refreshCalendar();
}

function toYMD(date) {
    const y = date.getFullYear();
    const m = String(date.getMonth() + 1).padStart(2, '0');
    const d = String(date.getDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
}

function getVisibleRange() {
    const d = new Date(calState.currentDate);
    if (calState.view === 'month') {
        const first = new Date(d.getFullYear(), d.getMonth(), 1);
        const last = new Date(d.getFullYear(), d.getMonth() + 1, 0);
        const start = new Date(first);
        start.setDate(first.getDate() - first.getDay());
        const end = new Date(last);
        end.setDate(last.getDate() + (6 - last.getDay()));
        return { start, end };
    }
    if (calState.view === 'week') {
        const start = new Date(d);
        start.setDate(d.getDate() - d.getDay());
        const end = new Date(start);
        end.setDate(start.getDate() + 6);
        return { start, end };
    }
    return { start: new Date(d), end: new Date(d) };
}

async function refreshCalendar() {
    const { start, end } = getVisibleRange();
    updatePeriodLabel(start, end);

    try {
        const [evResp, upResp] = await Promise.all([
            fetch(`/api/calendar/events?start=${toYMD(start)}&end=${toYMD(end)}`),
            fetch('/api/calendar/upcoming'),
        ]);
        if (!evResp.ok) throw new Error(`Events HTTP ${evResp.status}`);
        calState.items = await evResp.json();
        renderCurrentView(start, end);

        if (upResp.ok) {
            const upcoming = await upResp.json();
            renderUpcoming(upcoming);
        }
    } catch (e) {
        console.error('Failed to load calendar:', e);
    }
}

function updatePeriodLabel(start, end) {
    const label = document.getElementById('cal-period-label');
    const d = calState.currentDate;
    if (calState.view === 'month') {
        label.textContent = d.toLocaleDateString(undefined, { month: 'long', year: 'numeric' });
    } else if (calState.view === 'week') {
        const s = start.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
        const e = end.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
        label.textContent = `${s} – ${e}`;
    } else {
        label.textContent = d.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' });
    }
}

function itemsForDay(ymd) {
    return calState.items.filter(item => {
        const s = item.start.slice(0, 10);
        const e = item.end.slice(0, 10);
        return ymd >= s && ymd <= e;
    });
}

function renderCurrentView(start, end) {
    const container = document.getElementById('calendar-view');
    container.innerHTML = '';
    if (calState.view === 'month') renderMonthOrWeekGrid(container, start, end, true);
    else if (calState.view === 'week') renderMonthOrWeekGrid(container, start, end, false);
    else renderDayView(container, calState.currentDate);
}

function openCalendarItem(item) {
    if (item.source === 'event') openEventModal(item);
    else if (item.source === 'birthday') openBirthdayView(item);
    else if (item.source === 'routine' || item.source === 'meal') openRoutinePreview(item);
    else openTaskPreview(item);
}

let activeCalRoutineOcc = null;

function openRoutinePreview(item) {
    activeCalRoutineOcc = item;
    const modal = document.getElementById('cal-routine-modal');
    if (!modal) return;
    const icon = item.source === 'meal' ? '🍽' : '🔁';
    document.getElementById('cal-routine-title').textContent = `${icon} ${item.title}`;
    const timeLabel = item.start_time
        ? (item.end_time ? `${item.start_time}–${item.end_time}` : item.start_time)
        : 'Flexible time';
    document.getElementById('cal-routine-meta').textContent =
        `${item.scheduled_date || ''} · ${timeLabel} · ${item.category || ''} · Status: ${item.status || 'Pending'}`;
    document.getElementById('cal-routine-desc').textContent =
        item.notes || item.description || item.recurrence_summary || '';
    const link = document.getElementById('cal-routine-open-link');
    if (link) link.href = `/scheduler?routine=${item.routine_id}`;

    const compBtn = document.getElementById('cal-routine-complete-btn');
    const skipBtn = document.getElementById('cal-routine-skip-btn');
    if (compBtn) compBtn.textContent = item.status === 'Completed' ? 'Mark Pending' : 'Mark Completed';
    if (skipBtn) skipBtn.style.display = item.status === 'Skipped' ? 'none' : 'inline-flex';
    modal.style.display = 'flex';
}

function closeRoutinePreview() {
    const modal = document.getElementById('cal-routine-modal');
    if (modal) modal.style.display = 'none';
    activeCalRoutineOcc = null;
}

document.addEventListener('DOMContentLoaded', () => {
    const closeBtn = document.getElementById('close-cal-routine-modal');
    if (closeBtn) closeBtn.addEventListener('click', closeRoutinePreview);
    const compBtn = document.getElementById('cal-routine-complete-btn');
    if (compBtn) {
        compBtn.addEventListener('click', async () => {
            if (!activeCalRoutineOcc) return;
            const action = activeCalRoutineOcc.status === 'Completed' ? 'reset' : 'complete';
            const resp = await fetch(`/api/scheduler/occurrences/${activeCalRoutineOcc.source_id}/${action}`, { method: 'POST' });
            if (resp.ok) {
                closeRoutinePreview();
                refreshCalendar();
            }
        });
    }
    const skipBtn = document.getElementById('cal-routine-skip-btn');
    if (skipBtn) {
        skipBtn.addEventListener('click', async () => {
            if (!activeCalRoutineOcc) return;
            const resp = await fetch(`/api/scheduler/occurrences/${activeCalRoutineOcc.source_id}/skip`, { method: 'POST' });
            if (resp.ok) {
                closeRoutinePreview();
                refreshCalendar();
            }
        });
    }
});

function renderMonthOrWeekGrid(container, start, end, isMonth) {
    const grid = document.createElement('div');
    grid.className = isMonth ? 'cal-grid cal-month' : 'cal-grid cal-week';

    const dayNames = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
    dayNames.forEach(name => {
        const head = document.createElement('div');
        head.className = 'cal-weekday-head';
        head.textContent = name;
        grid.appendChild(head);
    });

    const todayYmd = toYMD(new Date());
    const activeMonth = calState.currentDate.getMonth();
    const cursor = new Date(start);

    while (cursor <= end) {
        const ymd = toYMD(cursor);
        const cell = document.createElement('div');
        cell.className = 'cal-cell';
        if (ymd === todayYmd) cell.classList.add('is-today');
        if (isMonth && cursor.getMonth() !== activeMonth) cell.classList.add('is-outside');

        const dayNum = document.createElement('button');
        dayNum.type = 'button';
        dayNum.className = 'cal-day-num';
        dayNum.textContent = isMonth
            ? cursor.getDate()
            : cursor.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
        dayNum.title = 'Click to add event on this day';
        dayNum.addEventListener('click', () => openEventModal(null, ymd));
        cell.appendChild(dayNum);

        const list = document.createElement('div');
        list.className = 'cal-cell-items';
        itemsForDay(ymd).forEach(item => {
            const pill = document.createElement('button');
            pill.type = 'button';
            const completedClass = ((item.source === 'task' || item.source === 'routine' || item.source === 'meal') && item.status === 'Completed') ? ' cal-item-completed' : '';
            const sourceClass = item.source === 'birthday'
                ? 'cal-item-birthday'
                : item.source === 'routine'
                    ? 'cal-item-routine'
                    : item.source === 'meal'
                        ? 'cal-item-meal'
                        : (item.source === 'task' ? 'cal-item-task' : 'cal-item-event');
            pill.className = `cal-item ${sourceClass}${completedClass}`;
            pill.style.borderLeftColor = item.color || '#1e3a8a';

            if (item.source === 'birthday') {
                pill.textContent = `🎂 ${item.person_name || item.title}`;
            } else if (item.source === 'routine') {
                pill.textContent = `🔁 ${item.title}`;
            } else if (item.source === 'meal') {
                pill.textContent = `🍽 ${item.title}`;
            } else if (item.source === 'task') {
                pill.textContent = `✓ ${item.title}`;
            } else {
                pill.textContent = item.title;
            }

            pill.addEventListener('click', e => {
                e.stopPropagation();
                openCalendarItem(item);
            });
            list.appendChild(pill);
        });
        cell.appendChild(list);
        grid.appendChild(cell);

        cursor.setDate(cursor.getDate() + 1);
    }

    container.appendChild(grid);
}

function renderDayView(container, day) {
    const ymd = toYMD(day);
    const items = itemsForDay(ymd);
    const wrap = document.createElement('div');
    wrap.className = 'cal-day-view';

    const topBar = document.createElement('div');
    topBar.className = 'cal-day-actions';
    const addBtn = document.createElement('button');
    addBtn.type = 'button';
    addBtn.className = 'btn-secondary btn-sm';
    addBtn.textContent = `+ Add event for ${ymd}`;
    addBtn.addEventListener('click', () => openEventModal(null, ymd));
    topBar.appendChild(addBtn);
    wrap.appendChild(topBar);

    if (!items.length) {
        const empty = document.createElement('p');
        empty.className = 'empty-state';
        empty.textContent = 'No events, task deadlines, or birthdays scheduled for this day.';
        wrap.appendChild(empty);
    } else {
        const ul = document.createElement('ul');
        ul.className = 'day-item-list';
        items.forEach(item => {
            const li = document.createElement('li');
            li.className = `day-item-card${item.source === 'birthday' ? ' is-birthday' : ''}`;
            li.style.borderLeftColor = item.color || '#1e3a8a';
            const timeLabel = formatItemTime(item);
            const displayTitle = item.source === 'birthday'
                ? `🎂 ${item.title}`
                : item.source === 'routine'
                    ? `🔁 ${item.title}`
                    : item.source === 'meal'
                        ? `🍽 ${item.title}`
                        : item.title;
            const badgeText = item.source === 'birthday'
                ? 'Yearly Birthday'
                : item.source === 'routine'
                    ? `Routine · ${item.status || 'Pending'}`
                    : item.source === 'meal'
                        ? `${item.meal_type || 'Meal'} · ${item.status || 'Pending'}`
                        : (item.category || item.source);
            const badgeClass = item.source === 'birthday'
                ? ' badge-birthday'
                : item.source === 'routine'
                    ? ' badge-routine'
                    : item.source === 'meal'
                        ? ' badge-meal'
                        : '';
            li.innerHTML = `
                <div class="day-item-main">
                    <strong>${escapeHtml(displayTitle)}</strong>
                    <span class="badge${badgeClass}">${escapeHtml(badgeText)}</span>
                </div>
                <div class="day-item-sub">${escapeHtml(timeLabel)}</div>
                ${item.description ? `<p class="task-desc">${escapeHtml(item.description)}</p>` : ''}
            `;
            li.addEventListener('click', () => openCalendarItem(item));
            ul.appendChild(li);
        });
        wrap.appendChild(ul);
    }
    container.appendChild(wrap);
}

function formatDaysRemaining(days) {
    if (days === 0) return 'Today';
    if (days === 1) return 'In 1 day';
    return `In ${days} days`;
}

function renderUpcoming(items) {
    const ul = document.getElementById('upcoming-list');
    ul.innerHTML = '';
    if (!items.length) {
        ul.innerHTML = '<li class="empty-state">Nothing upcoming.</li>';
        return;
    }
    items.forEach(item => {
        const li = document.createElement('li');
        li.className = `upcoming-item${item.source === 'birthday' ? ' is-birthday' : ''}`;
        li.style.borderLeftColor = item.color || '#1e3a8a';

        if (item.source === 'birthday') {
            const occDate = formatShortCalendarDate(item.occurrence_date || item.start.slice(0, 10));
            const daysText = formatDaysRemaining(Number(item.days_remaining ?? 0));
            li.innerHTML = `
                <div class="upcoming-bday-head">
                    <span class="upcoming-title">🎂 ${escapeHtml(item.person_name || item.title)}</span>
                    <span class="badge badge-recurring">Yearly</span>
                </div>
                <div class="upcoming-time">${escapeHtml(occDate)} &middot; <strong>${escapeHtml(daysText)}</strong></div>
            `;
        } else {
            const prefix = item.source === 'task'
                ? 'Task: '
                : item.source === 'routine'
                    ? '🔁 '
                    : item.source === 'meal'
                        ? '🍽 '
                        : '';
            li.innerHTML = `
                <div class="upcoming-title">${prefix}${escapeHtml(item.title)}</div>
                <div class="upcoming-time">${escapeHtml(formatItemTime(item))}</div>
            `;
        }

        li.addEventListener('click', () => openCalendarItem(item));
        ul.appendChild(li);
    });
}

function formatShortCalendarDate(ymd) {
    if (!ymd) return '';
    const [y, m, d] = ymd.split('-').map(Number);
    const dt = new Date(y, (m || 1) - 1, d || 1);
    return dt.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function formatItemTime(item) {
    if (item.source === 'birthday') {
        const occ = formatShortCalendarDate(item.occurrence_date || item.start.slice(0, 10));
        return `${occ} · Repeats yearly`;
    }
    const start = new Date(item.start);
    const dateStr = start.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
    if (item.source === 'task') {
        const isEod = item.start.endsWith('T23:59:59');
        return isEod ? `${dateStr} · Due (${item.status})` : `${dateStr} ${start.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} (${item.status})`;
    }
    const end = new Date(item.end);
    return `${dateStr} · ${start.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} – ${end.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
}

function openEventModal(eventObj, defaultDateYmd = null) {
    const modal = document.getElementById('event-modal');
    const form = document.getElementById('event-form');
    const delBtn = document.getElementById('delete-event-btn');
    const titleEl = document.getElementById('event-modal-title');

    if (eventObj) {
        titleEl.textContent = 'Edit Event';
        form.id.value = eventObj.id;
        form.title.value = eventObj.title;
        form.description.value = eventObj.description || '';
        form.start.value = eventObj.start.slice(0, 16);
        form.end.value = eventObj.end.slice(0, 16);
        form.category.value = eventObj.category || 'General';
        form.color.value = eventObj.color || '#1e3a8a';
        delBtn.style.display = 'inline-block';
    } else {
        titleEl.textContent = 'Add Event';
        form.reset();
        form.id.value = '';
        const baseDate = defaultDateYmd || toYMD(calState.currentDate);
        form.start.value = `${baseDate}T09:00`;
        form.end.value = `${baseDate}T10:00`;
        form.color.value = '#1e3a8a';
        delBtn.style.display = 'none';
    }
    modal.style.display = 'flex';
}

function closeEventModal() {
    document.getElementById('event-modal').style.display = 'none';
}

async function saveEvent(e) {
    e.preventDefault();
    const form = e.target;
    const id = form.id.value;
    const payload = {
        title: form.title.value.trim(),
        description: form.description.value.trim() || null,
        start: form.start.value,
        end: form.end.value,
        category: form.category.value,
        color: form.color.value,
    };

    const url = id ? `/api/calendar/events/${id}` : '/api/calendar/events';
    const method = id ? 'PATCH' : 'POST';
    const resp = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (!resp.ok) {
        if (typeof showToast === 'function') showToast(data.error || `HTTP ${resp.status}`, 'error');
        return;
    }
    closeEventModal();
    refreshCalendar();
}

async function deleteCurrentEvent() {
    const id = document.getElementById('event-form').id.value;
    if (!id || !confirm('Delete this calendar event?')) return;
    const resp = await fetch(`/api/calendar/events/${id}`, { method: 'DELETE' });
    if (resp.ok) {
        closeEventModal();
        refreshCalendar();
    }
}

function openBirthdayModal(bdayItem) {
    const modal = document.getElementById('birthday-modal');
    const form = document.getElementById('birthday-form');
    const titleEl = document.getElementById('birthday-modal-title');
    const delBtn = document.getElementById('delete-birthday-btn');
    const errEl = document.getElementById('birthday-form-error');
    if (errEl) {
        errEl.textContent = '';
        errEl.style.display = 'none';
    }

    const checkboxes = form.querySelectorAll('input[name="reminder_days"]');
    if (bdayItem) {
        titleEl.textContent = '🎂 Edit Birthday';
        form.id.value = bdayItem.birthday_id || bdayItem.id;
        form.person_name.value = bdayItem.person_name || '';
        form.date_of_birth.value = bdayItem.date_of_birth || '';
        form.notes.value = bdayItem.notes || '';
        const selected = new Set((bdayItem.reminder_days || [0]).map(Number));
        checkboxes.forEach(cb => {
            cb.checked = selected.has(Number(cb.value));
        });
        delBtn.style.display = 'inline-block';
    } else {
        titleEl.textContent = '🎂 Add Birthday';
        form.reset();
        form.id.value = '';
        checkboxes.forEach(cb => {
            cb.checked = Number(cb.value) === 0;
        });
        delBtn.style.display = 'none';
    }
    modal.style.display = 'flex';
}

function closeBirthdayModal() {
    document.getElementById('birthday-modal').style.display = 'none';
}

function openBirthdayView(item) {
    calState.selectedBirthday = item;
    document.getElementById('bday-view-title').textContent = `🎂 ${item.person_name}'s Birthday`;
    document.getElementById('bday-view-countdown').textContent = formatDaysRemaining(Number(item.days_remaining ?? 0));

    const dobText = formatShortCalendarDate(item.date_of_birth);
    const nextText = formatShortCalendarDate(item.occurrence_date || item.start.slice(0, 10));
    document.getElementById('bday-view-meta').textContent = `Date of Birth: ${dobText} · Next Celebration: ${nextText}`;

    const prefs = (item.reminder_days || [0]).map(d => REMINDER_LABELS[d] || `${d} days before`);
    document.getElementById('bday-view-reminders').textContent = `Reminders: ${prefs.join(', ')}`;

    const notesEl = document.getElementById('bday-view-notes');
    notesEl.textContent = item.notes || 'No notes added.';
    notesEl.className = item.notes ? 'bday-view-notes' : 'bday-view-notes muted-italic';

    document.getElementById('birthday-view-modal').style.display = 'flex';
}

function closeBirthdayViewModal() {
    document.getElementById('birthday-view-modal').style.display = 'none';
}

async function saveBirthday(e) {
    e.preventDefault();
    if (calState.savingBirthday) return;

    const form = e.target;
    const errEl = document.getElementById('birthday-form-error');
    const saveBtn = document.getElementById('save-birthday-btn');
    const id = form.id.value;

    const personName = form.person_name.value.trim();
    const dob = form.date_of_birth.value;
    const reminderDays = Array.from(form.querySelectorAll('input[name="reminder_days"]:checked'))
        .map(cb => Number(cb.value));
    const notes = form.notes.value.trim() || null;

    const showErr = (msg) => {
        if (errEl) {
            errEl.textContent = msg;
            errEl.style.display = 'block';
        }
    };

    if (!personName) return showErr("Person's name is required.");
    if (!dob) return showErr('Date of birth is required.');
    if (dob > toYMD(new Date())) return showErr('Date of birth cannot be in the future.');
    if (!reminderDays.length) return showErr('Please select at least one reminder preference.');

    if (errEl) {
        errEl.textContent = '';
        errEl.style.display = 'none';
    }

    calState.savingBirthday = true;
    if (saveBtn) {
        saveBtn.disabled = true;
        saveBtn.textContent = 'Saving...';
    }

    try {
        const url = id ? `/api/calendar/birthdays/${id}` : '/api/calendar/birthdays';
        const method = id ? 'PATCH' : 'POST';
        const resp = await fetch(url, {
            method,
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                person_name: personName,
                date_of_birth: dob,
                reminder_days: reminderDays,
                notes,
            }),
        });
        const data = await resp.json();
        if (!resp.ok) {
            showErr(data.error || 'Could not save birthday reminder.');
            if (typeof showToast === 'function') showToast(data.error || 'Could not save birthday.', 'error');
            return;
        }
        closeBirthdayModal();
        if (typeof showToast === 'function') {
            showToast(id ? 'Birthday reminder updated!' : 'Birthday reminder added!', 'success');
        }
        refreshCalendar();
    } catch (err) {
        console.error('Failed to save birthday:', err);
        showErr('Network error while saving birthday.');
    } finally {
        calState.savingBirthday = false;
        if (saveBtn) {
            saveBtn.disabled = false;
            saveBtn.textContent = 'Save Birthday';
        }
    }
}

async function deleteBirthdayById(birthdayId) {
    if (!birthdayId || !confirm('Delete this birthday reminder?')) return;
    try {
        const resp = await fetch(`/api/calendar/birthdays/${birthdayId}`, { method: 'DELETE' });
        if (!resp.ok) {
            const data = await resp.json().catch(() => ({}));
            if (typeof showToast === 'function') showToast(data.error || 'Failed to delete birthday.', 'error');
            return;
        }
        closeBirthdayModal();
        closeBirthdayViewModal();
        if (typeof showToast === 'function') showToast('Birthday reminder deleted.', 'success');
        refreshCalendar();
    } catch (err) {
        console.error('Failed to delete birthday:', err);
        if (typeof showToast === 'function') showToast('Failed to delete birthday.', 'error');
    }
}

function openTaskPreview(item) {
    calState.selectedTask = item;
    document.getElementById('cal-task-title').textContent = item.title;
    document.getElementById('cal-task-meta').textContent = `Priority: ${item.priority} · Status: ${item.status} · ${formatItemTime(item)}`;
    document.getElementById('cal-task-desc').textContent = item.description || 'No description.';
    const btn = document.getElementById('cal-task-complete-btn');
    btn.style.display = item.status === 'Completed' ? 'none' : 'inline-block';
    document.getElementById('cal-task-modal').style.display = 'flex';
}

async function completeSelectedTask() {
    if (!calState.selectedTask) return;
    const resp = await fetch(`/api/tasks/${calState.selectedTask.task_id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: 'Completed' }),
    });
    if (resp.ok) {
        document.getElementById('cal-task-modal').style.display = 'none';
        refreshCalendar();
    }
}

function escapeHtml(str) {
    const div = document.createElement('div');
    div.appendChild(document.createTextNode(String(str ?? '')));
    return div.innerHTML;
}
