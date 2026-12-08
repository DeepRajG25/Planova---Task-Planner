// static/js/admin_analytics.js
/**
 * Planova Admin Feedback Analytics client:
 * - Fetches live database-computed analytics from /api/admin/feedback/analytics
 * - Renders 5 summary cards, 4 Chart.js visualizations, and paginated comments
 * - Handles empty datasets gracefully and escapes all user-generated text
 */
(function () {
    const state = {
        granularity: 'day',
        page: 1,
        perPage: 8,
        totalPages: 1,
        charts: {},
    };

    document.addEventListener('DOMContentLoaded', () => {
        const granSel = document.getElementById('trend-granularity');
        const refreshBtn = document.getElementById('refresh-analytics-btn');
        const prevBtn = document.getElementById('prev-feedback-page');
        const nextBtn = document.getElementById('next-feedback-page');

        if (granSel) {
            granSel.addEventListener('change', () => {
                state.granularity = granSel.value;
                state.page = 1;
                loadAnalytics();
            });
        }
        if (refreshBtn) {
            refreshBtn.addEventListener('click', loadAnalytics);
        }
        if (prevBtn) {
            prevBtn.addEventListener('click', () => {
                if (state.page > 1) {
                    state.page -= 1;
                    loadAnalytics();
                }
            });
        }
        if (nextBtn) {
            nextBtn.addEventListener('click', () => {
                if (state.page < state.totalPages) {
                    state.page += 1;
                    loadAnalytics();
                }
            });
        }

        loadAnalytics();
        window.addEventListener('planova:themechange', loadAnalytics);
    });

    async function loadAnalytics() {
        const loading = document.getElementById('recent-feedback-loading');
        const errorBanner = document.getElementById('analytics-error-banner');
        const emptyBanner = document.getElementById('analytics-empty-banner');
        if (loading) loading.style.display = 'block';
        if (errorBanner) errorBanner.style.display = 'none';

        try {
            const params = new URLSearchParams({
                granularity: state.granularity,
                page: String(state.page),
                per_page: String(state.perPage),
            });
            const resp = await fetch(`/api/admin/feedback/analytics?${params.toString()}`);
            const data = await resp.json();
            if (!resp.ok) {
                throw new Error(data.error || `HTTP ${resp.status}`);
            }

            const summary = data.summary || {};
            const total = Number(summary.total_responses || 0);
            if (emptyBanner) emptyBanner.style.display = total === 0 ? 'block' : 'none';

            renderSummaryCards(summary);
            renderRecommendationSummary(data.recommendation_distribution || {});
            renderStarDistributionChart(data.star_distribution || {}, total);
            renderTrendsChart(data.trends || {});
            renderHorizontalBarChart(
                'likedFeaturesChart',
                'liked-chart-wrap',
                'liked-chart-empty',
                data.most_appreciated_features || [],
                'Selections',
                'rgba(59, 130, 246, 0.85)'
            );
            renderHorizontalBarChart(
                'improvementsChart',
                'improvements-chart-wrap',
                'improvements-chart-empty',
                data.most_requested_improvements || [],
                'Requests',
                'rgba(245, 158, 11, 0.85)'
            );
            renderRecentFeedback(data.recent_feedback || [], data.pagination || {});
        } catch (err) {
            console.error('Failed to load admin analytics:', err);
            if (errorBanner) {
                errorBanner.textContent = err.message || 'Unable to load analytics.';
                errorBanner.style.display = 'block';
            }
        } finally {
            if (loading) loading.style.display = 'none';
        }
    }

    function renderSummaryCards(summary) {
        const formatAvg = (v) => (Number(v || 0) > 0 ? `${Number(v).toFixed(2)} / 5` : '0.00');
        document.getElementById('metric-overall-avg').textContent = formatAvg(summary.overall_avg);
        document.getElementById('metric-total-responses').textContent = String(summary.total_responses ?? 0);
        document.getElementById('metric-ease-avg').textContent = formatAvg(summary.ease_of_use_avg);
        document.getElementById('metric-features-avg').textContent = formatAvg(summary.features_avg);
        document.getElementById('metric-performance-avg').textContent = formatAvg(summary.performance_avg);
    }

    function renderRecommendationSummary(rec) {
        const el = document.getElementById('recommendation-summary');
        if (!el) return;
        el.textContent = `Recommend: Yes (${rec.Yes || 0}) · Maybe (${rec.Maybe || 0}) · No (${rec.No || 0})`;
    }

    function destroyChart(id) {
        if (state.charts[id]) {
            state.charts[id].destroy();
            delete state.charts[id];
        }
    }

    function getChartPalette() {
        const isLight = document.documentElement.getAttribute('data-theme') === 'light';
        return {
            tick: isLight ? '#475569' : '#cbd5e1',
            grid: isLight ? 'rgba(15, 23, 42, 0.08)' : 'rgba(148, 163, 184, 0.12)',
            ratingLine: isLight ? '#d97706' : '#fbbf24',
        };
    }

    function renderStarDistributionChart(dist, total) {
        const wrap = document.getElementById('star-dist-wrap');
        const empty = document.getElementById('star-dist-empty');
        if (!total) {
            destroyChart('starDistChart');
            if (wrap) wrap.style.display = 'none';
            if (empty) empty.style.display = 'block';
            return;
        }
        if (wrap) wrap.style.display = 'block';
        if (empty) empty.style.display = 'none';

        destroyChart('starDistChart');
        const pal = getChartPalette();
        const ctx = document.getElementById('starDistChart').getContext('2d');
        state.charts.starDistChart = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: ['1 Star', '2 Stars', '3 Stars', '4 Stars', '5 Stars'],
                datasets: [{
                    label: 'Responses',
                    data: [1, 2, 3, 4, 5].map((s) => Number(dist[String(s)] || 0)),
                    backgroundColor: ['#ef4444', '#f97316', '#eab308', '#3b82f6', '#22c55e'],
                    borderRadius: 6,
                }],
            },
            options: {
                responsive: true,
                plugins: { legend: { display: false } },
                scales: {
                    x: { ticks: { color: pal.tick }, grid: { color: pal.grid } },
                    y: { beginAtZero: true, ticks: { stepSize: 1, color: pal.tick }, grid: { color: pal.grid } },
                },
            },
        });
    }

    function renderTrendsChart(trends) {
        const labels = trends.labels || [];
        const wrap = document.getElementById('trends-wrap');
        const empty = document.getElementById('trends-empty');
        if (!labels.length) {
            destroyChart('trendsChart');
            if (wrap) wrap.style.display = 'none';
            if (empty) empty.style.display = 'block';
            return;
        }
        if (wrap) wrap.style.display = 'block';
        if (empty) empty.style.display = 'none';

        destroyChart('trendsChart');
        const pal = getChartPalette();
        const ctx = document.getElementById('trendsChart').getContext('2d');
        state.charts.trendsChart = new Chart(ctx, {
            type: 'line',
            data: {
                labels,
                datasets: [
                    {
                        label: 'Responses',
                        data: trends.counts || [],
                        borderColor: '#3b82f6',
                        backgroundColor: 'rgba(59, 130, 246, 0.18)',
                        tension: 0.25,
                        fill: true,
                        yAxisID: 'y',
                    },
                    {
                        label: 'Avg Rating',
                        data: trends.average_ratings || [],
                        borderColor: pal.ratingLine,
                        backgroundColor: 'rgba(251, 191, 36, 0.15)',
                        tension: 0.25,
                        fill: false,
                        yAxisID: 'y1',
                    },
                ],
            },
            options: {
                responsive: true,
                plugins: {
                    legend: { labels: { color: pal.tick } },
                },
                scales: {
                    x: { ticks: { color: pal.tick }, grid: { color: pal.grid } },
                    y: { beginAtZero: true, position: 'left', ticks: { stepSize: 1, color: pal.tick }, grid: { color: pal.grid } },
                    y1: { min: 0, max: 5, position: 'right', ticks: { stepSize: 1, color: pal.ratingLine }, grid: { drawOnChartArea: false } },
                },
            },
        });
    }

    function renderHorizontalBarChart(canvasId, wrapId, emptyId, items, label, color) {
        const wrap = document.getElementById(wrapId);
        const empty = document.getElementById(emptyId);
        if (!items.length) {
            destroyChart(canvasId);
            if (wrap) wrap.style.display = 'none';
            if (empty) empty.style.display = 'block';
            return;
        }
        if (wrap) wrap.style.display = 'block';
        if (empty) empty.style.display = 'none';

        destroyChart(canvasId);
        const pal = getChartPalette();
        const ctx = document.getElementById(canvasId).getContext('2d');
        state.charts[canvasId] = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: items.map((i) => i.label),
                datasets: [{
                    label,
                    data: items.map((i) => i.count),
                    backgroundColor: color,
                    borderRadius: 6,
                }],
            },
            options: {
                indexAxis: 'y',
                responsive: true,
                plugins: { legend: { display: false } },
                scales: {
                    x: { beginAtZero: true, ticks: { stepSize: 1, color: pal.tick }, grid: { color: pal.grid } },
                    y: { ticks: { color: pal.tick }, grid: { color: pal.grid } },
                },
            },
        });
    }

    function renderRecentFeedback(items, pagination) {
        const list = document.getElementById('recent-feedback-list');
        const empty = document.getElementById('recent-feedback-empty');
        const pager = document.getElementById('feedback-pagination');
        const pageInfo = document.getElementById('feedback-page-info');
        const prevBtn = document.getElementById('prev-feedback-page');
        const nextBtn = document.getElementById('next-feedback-page');

        list.innerHTML = '';
        if (!items.length) {
            empty.style.display = 'block';
            pager.style.display = 'none';
            return;
        }
        empty.style.display = 'none';

        state.totalPages = Number(pagination.total_pages || 1);
        state.page = Number(pagination.page || 1);

        items.forEach((item) => {
            const li = document.createElement('li');
            li.className = 'recent-feedback-item';

            const authorText = item.is_anonymous ? 'Anonymous' : item.author;
            const dateText = formatDate(item.created_at);
            const recClass = item.recommendation === 'Yes'
                ? 'priority-low'
                : (item.recommendation === 'Maybe' ? 'priority-medium' : 'priority-critical');

            const likedBadges = (item.liked_features || [])
                .map((f) => `<span class="badge badge-category">${escapeHtml(f)}</span>`)
                .join(' ');
            const impBadges = (item.improvement_areas || [])
                .map((f) => `<span class="badge">${escapeHtml(f)}</span>`)
                .join(' ');

            li.innerHTML = `
                <div class="recent-fb-head">
                    <div class="recent-fb-author">
                        <strong>${escapeHtml(authorText)}</strong>
                        ${item.is_anonymous ? '<span class="badge badge-anon">Anonymous</span>' : ''}
                        <span class="badge ${recClass}">Recommend: ${escapeHtml(item.recommendation)}</span>
                    </div>
                    <time class="recent-fb-date">${escapeHtml(dateText)}</time>
                </div>
                <div class="recent-fb-ratings">
                    <span>Overall: <strong>${item.overall_rating}/5</strong></span>
                    <span>Ease of Use: <strong>${item.ease_of_use_rating}/5</strong></span>
                    <span>Features: <strong>${item.features_rating}/5</strong></span>
                    <span>Performance: <strong>${item.performance_rating}/5</strong></span>
                </div>
                ${item.suggestions ? `<p class="recent-fb-comment">${escapeHtml(item.suggestions)}</p>` : '<p class="recent-fb-comment muted-italic">No written comment provided.</p>'}
                ${(likedBadges || impBadges) ? `<div class="recent-fb-tags">${likedBadges} ${impBadges}</div>` : ''}
            `;
            list.appendChild(li);
        });

        pager.style.display = state.totalPages > 1 ? 'flex' : 'none';
        if (pageInfo) pageInfo.textContent = `Page ${state.page} of ${state.totalPages}`;
        if (prevBtn) prevBtn.disabled = state.page <= 1;
        if (nextBtn) nextBtn.disabled = state.page >= state.totalPages;
    }

    function formatDate(iso) {
        if (!iso) return '';
        const normalized = iso.endsWith('Z') ? iso : `${iso}Z`;
        const d = new Date(normalized);
        if (Number.isNaN(d.getTime())) return iso;
        return d.toLocaleString(undefined, { month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' });
    }

    function escapeHtml(str) {
        const div = document.createElement('div');
        div.appendChild(document.createTextNode(String(str ?? '')));
        return div.innerHTML;
    }
})();
