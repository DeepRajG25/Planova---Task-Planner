// static/js/tasks.js
/**
 * Simple vanilla‑JS client for the Task Management API
 * - Loads the list of tasks on page load
 * - Submits the quick‑add form to create a new task
 * - Supports delete and inline‑edit (basic implementation)
 */

document.addEventListener('DOMContentLoaded', () => {
    loadTasks();
    const form = document.getElementById('new-task-form');
    form.addEventListener('submit', createTask);
});

// ---------------------------------------------------------------------
// Load tasks from the API and render them as a list
// ---------------------------------------------------------------------
async function loadTasks() {
    try {
        const resp = await fetch('/api/tasks');
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const tasks = await resp.json();
        const ul = document.getElementById('task-list');
        ul.innerHTML = '';
        tasks.forEach(renderTaskItem);
    } catch (e) {
        console.error('Failed to load tasks:', e);
    }
}

function renderTaskItem(task) {
    const li = document.createElement('li');
    li.className = 'task-item';
    li.dataset.id = task.id;
    li.innerHTML = `
        <span class="title">${escapeHtml(task.title)}</span>
        <span class="deadline">${task.deadline ? new Date(task.deadline).toLocaleDateString() : ''}</span>
        <button class="edit-btn">Edit</button>
        <button class="del-btn">Delete</button>
    `;
    // Delete button
    li.querySelector('.del-btn').addEventListener('click', () => deleteTask(task.id));
    // Edit button – simple prompt for title & deadline
    li.querySelector('.edit-btn').addEventListener('click', async () => {
        const newTitle = prompt('New title', task.title);
        if (newTitle === null) return; // cancelled
        const newDeadline = prompt('New deadline (YYYY‑MM‑DD) or leave empty', task.deadline ? task.deadline.split('T')[0] : '');
        const payload = {title: newTitle};
        if (newDeadline) payload.deadline = newDeadline;
        await updateTask(task.id, payload);
    });
    document.getElementById('task-list').appendChild(li);
}

// ---------------------------------------------------------------------
// Create a new task from the quick‑add form
// ---------------------------------------------------------------------
async function createTask(event) {
    event.preventDefault();
    const form = event.target;
    const title = form.title.value.trim();
    const deadline = form.deadline.value;
    if (!title) return alert('Title is required');
    const payload = {title};
    if (deadline) payload.deadline = deadline; // YYYY‑MM‑DD works for ISO‑8601
    try {
        const resp = await fetch('/api/tasks', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload)
        });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        form.reset();
        loadTasks();
    } catch (e) {
        console.error('Failed to create task:', e);
    }
}

// ---------------------------------------------------------------------
// PATCH request to update a task (partial update)
// ---------------------------------------------------------------------
async function updateTask(taskId, data) {
    try {
        const resp = await fetch(`/api/tasks/${taskId}`,
            {method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        loadTasks();
    } catch (e) {
        console.error('Failed to update task:', e);
    }
}

// ---------------------------------------------------------------------
// DELETE request to remove a task
// ---------------------------------------------------------------------
async function deleteTask(taskId) {
    if (!confirm('Delete this task?')) return;
    try {
        const resp = await fetch(`/api/tasks/${taskId}`, {method: 'DELETE'});
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        loadTasks();
    } catch (e) {
        console.error('Failed to delete task:', e);
    }
}

// Simple HTML escaping to avoid XSS when rendering titles
function escapeHtml(str) {
    const div = document.createElement('div');
    div.appendChild(document.createTextNode(str));
    return div.innerHTML;
}

