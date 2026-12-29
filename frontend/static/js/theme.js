// static/js/theme.js
/**
 * Planova Theme Switcher:
 * - Toggles dark/light theme immediately on <html data-theme="...">
 * - Persists choice to localStorage and backend User.theme via PATCH /api/profile/
 * - Emits 'planova:themechange' so Chart.js widgets adapt colors without reload
 */
(function () {
    const scriptEl = document.currentScript;
    const isAuthenticated = scriptEl ? scriptEl.getAttribute('data-authenticated') === '1' : true;

    document.addEventListener('DOMContentLoaded', () => {
        const btn = document.getElementById('theme-toggle-btn');
        if (!btn) return;

        syncButtonState(btn, getCurrentTheme());

        btn.addEventListener('click', async () => {
            const current = getCurrentTheme();
            const nextTheme = current === 'light' ? 'dark' : 'light';
            applyTheme(nextTheme);
            syncButtonState(btn, nextTheme);

            if (!isAuthenticated) {
                return;
            }

            try {
                const resp = await fetch('/api/profile/', {
                    method: 'PATCH',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ theme: nextTheme }),
                });
                if (!resp.ok) {
                    console.warn('Theme preference could not be saved to server.');
                }
            } catch (err) {
                console.error('Failed to persist theme preference:', err);
            }
        });
    });

    function getCurrentTheme() {
        return document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
    }

    function applyTheme(theme) {
        document.documentElement.setAttribute('data-theme', theme);
        try {
            localStorage.setItem('planova-theme', theme);
        } catch (e) {
            // ignore storage errors
        }
        window.dispatchEvent(new CustomEvent('planova:themechange', { detail: { theme } }));
    }

    function syncButtonState(btn, theme) {
        const isLight = theme === 'light';
        btn.setAttribute('aria-pressed', isLight ? 'true' : 'false');
        btn.setAttribute('title', isLight ? 'Switch to dark mode' : 'Switch to light mode');
        btn.setAttribute('aria-label', isLight ? 'Switch to dark mode' : 'Switch to light mode');
    }
})();
