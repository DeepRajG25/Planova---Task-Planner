// static/js/calendar.js
/**
 * Planova Calendar client:
 * - Monthly, Weekly, and Daily views with Prev / Today / Next navigation
 * - Standalone CalendarEvent CRUD (Add / Edit / Delete)
 * - Automatic live display of Tasks with deadlines (no duplicate entries)
 */

const calState = {
    view: 'month',
    currentDate: new Date(),
    items: [],
    selectedTask: null,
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
            const completedClass = (item.source === 'task' && item.status === 'Completed') ? ' cal-item-completed' : '';
            pill.className = `cal-item ${item.source === 'task' ? 'cal-item-task' : 'cal-item-event'}${completedClass}`;
            pill.style.borderLeftColor = item.color || '#1e3a8a';
            const prefix = item.source === 'task' ? '✓ ' : '';
            pill.textContent = `${prefix}${item.title}`;
            pill.addEventListener('click', e => {
                e.stopPropagation();
                if (item.source === 'event') openEventModal(item);
                else openTaskPreview(item);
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
        empty.textContent = 'No events or task deadlines scheduled for this day.';
        wrap.appendChild(empty);
    } else {
        const ul = document.createElement('ul');
        ul.className = 'day-item-list';
        items.forEach(item => {
            const li = document.createElement('li');
            li.className = 'day-item-card';
            li.style.borderLeftColor = item.color || '#1e3a8a';
            const timeLabel = formatItemTime(item);
            li.innerHTML = `
                <div class="day-item-main">
                    <strong>${escapeHtml(item.title)}</strong>
                    <span class="badge">${escapeHtml(item.category || item.source)}</span>
                </div>
                <div class="day-item-sub">${escapeHtml(timeLabel)}</div>
                ${item.description ? `<p class="task-desc">${escapeHtml(item.description)}</p>` : ''}
            `;
            li.addEventListener('click', () => {
                if (item.source === 'event') openEventModal(item);
                else openTaskPreview(item);
            });
            ul.appendChild(li);
        });
        wrap.appendChild(ul);
    }
    container.appendChild(wrap);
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
        li.className = 'upcoming-item';
        li.style.borderLeftColor = item.color || '#1e3a8a';
        li.innerHTML = `
            <div class="upcoming-title">${item.source === 'task' ? 'Task: ' : ''}${escapeHtml(item.title)}</div>
            <div class="upcoming-time">${escapeHtml(formatItemTime(item))}</div>
        `;
        li.addEventListener('click', () => {
            if (item.source === 'event') openEventModal(item);
            else openTaskPreview(item);
        });
        ul.appendChild(li);
    });
}

function formatItemTime(item) {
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

