// static/js/dashboard.js
/**
 * Dashboard client script – fetches summary JSON and updates the UI.
 * Runs on page load and refreshes every 30 seconds.
 */

document.addEventListener('DOMContentLoaded', () => {
    fetchSummary();
    // Refresh periodically so the stats stay up‑to‑date.
    setInterval(fetchSummary, 30_000);
});

async function fetchSummary() {
    try {
        const resp = await fetch('/summary');
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();

        // Update the simple statistic cards
        document.querySelector('#total-tasks .value').textContent = data.total_tasks;
        document.querySelector('#completed-tasks .value').textContent = data.completed_tasks;
        document.querySelector('#pending-tasks .value').textContent = data.pending_tasks;
        document.querySelector('#overdue-tasks .value').textContent = data.overdue_tasks;

        // Render the weekly Chart.js line chart using Chart.js
        renderChart(data.weekly.labels, data.weekly.data);
    } catch (e) {
        console.error('Failed to load dashboard summary:', e);
    }
}

let chartInstance = null;
function renderChart(labels, data) {
    const ctx = document.getElementById('weeklyChart').getContext('2d');
    if (chartInstance) chartInstance.destroy();
    chartInstance = new Chart(ctx, {
        type: 'line',
        data: {
            labels: labels,
            datasets: [{
                label: 'Tasks completed',
                data: data,
                borderColor: '#1e3a8a',   // deep blue (primary accent)
                backgroundColor: 'rgba(30,58,138,0.1)',
                tension: 0.2,
                fill: true,
            }]
        },
        options: {
            responsive: true,
            plugins: {
                legend: { display: false },
                tooltip: { mode: 'index', intersect: false }
            },
            scales: {
                y: { beginAtZero: true, ticks: { stepSize: 1 } }
            }
        }
    });
}

