// static/js/feedback.js
/**
 * Planova Feedback & Suggestions client:
 * - Manages Overall Experience + 3 individual criteria star ratings (1-5)
 * - Handles multi-select "Other" inputs, character limit counter, and anonymous toggle
 * - Prevents accidental duplicate submissions via button locking and idempotency key
 */
(function () {
    const RATING_FIELDS = [
        'overall_rating',
        'ease_of_use_rating',
        'features_rating',
        'performance_rating',
    ];

    const state = {
        ratings: {
            overall_rating: 0,
            ease_of_use_rating: 0,
            features_rating: 0,
            performance_rating: 0,
        },
        submitting: false,
        idempotencyKey: generateIdempotencyKey(),
    };

    document.addEventListener('DOMContentLoaded', () => {
        bindStarGroups();
        bindOtherToggles();
        bindCharacterCounter();
        bindFormSubmission();
    });

    function generateIdempotencyKey() {
        if (window.crypto && typeof window.crypto.randomUUID === 'function') {
            return window.crypto.randomUUID();
        }
        return `fb-${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;
    }

    function bindStarGroups() {
        document.querySelectorAll('.star-rating-group').forEach((group) => {
            const field = group.dataset.field;
            const buttons = Array.from(group.querySelectorAll('.star-btn'));

            const paint = (hoverVal = 0) => {
                const activeVal = hoverVal || state.ratings[field] || 0;
                buttons.forEach((btn) => {
                    const val = Number(btn.dataset.value);
                    btn.classList.toggle('is-filled', val <= activeVal);
                    btn.classList.toggle('is-hover', hoverVal > 0 && val <= hoverVal);
                    btn.setAttribute('aria-checked', val === state.ratings[field] ? 'true' : 'false');
                });
                const readout = document.getElementById(`readout-${field}`);
                if (readout) {
                    readout.textContent = state.ratings[field] ? `${state.ratings[field]} / 5` : 'Not rated';
                    readout.classList.toggle('is-rated', state.ratings[field] > 0);
                }
            };

            buttons.forEach((btn) => {
                btn.addEventListener('mouseenter', () => paint(Number(btn.dataset.value)));
                btn.addEventListener('focus', () => paint(Number(btn.dataset.value)));
                btn.addEventListener('click', () => {
                    state.ratings[field] = Number(btn.dataset.value);
                    clearFieldError(field);
                    paint(0);
                });
            });

            group.addEventListener('mouseleave', () => paint(0));
            group.addEventListener('focusout', () => paint(0));
            paint(0);
        });
    }

    function bindOtherToggles() {
        const likedOtherCb = document.querySelector('#liked-features-group input[value="Other"]');
        const likedWrap = document.getElementById('liked-other-wrap');
        const likedInput = document.getElementById('liked-other-input');
        if (likedOtherCb && likedWrap) {
            likedOtherCb.addEventListener('change', () => {
                likedWrap.style.display = likedOtherCb.checked ? 'block' : 'none';
                if (!likedOtherCb.checked && likedInput) likedInput.value = '';
            });
        }

        const impOtherCb = document.querySelector('#improvement-areas-group input[value="Other"]');
        const impWrap = document.getElementById('improvement-other-wrap');
        const impInput = document.getElementById('improvement-other-input');
        if (impOtherCb && impWrap) {
            impOtherCb.addEventListener('change', () => {
                impWrap.style.display = impOtherCb.checked ? 'block' : 'none';
                if (!impOtherCb.checked && impInput) impInput.value = '';
            });
        }
    }

    function bindCharacterCounter() {
        const textarea = document.getElementById('feedback-suggestions');
        const counter = document.getElementById('suggestions-char-count');
        if (!textarea || !counter) return;
        const maxLen = Number(textarea.getAttribute('maxlength') || 2000);
        const update = () => {
            counter.textContent = `${textarea.value.length} / ${maxLen}`;
        };
        textarea.addEventListener('input', update);
        update();
    }

    function bindFormSubmission() {
        const form = document.getElementById('feedback-form');
        const anotherBtn = document.getElementById('submit-another-btn');
        if (form) {
            form.addEventListener('submit', handleSubmit);
        }
        if (anotherBtn) {
            anotherBtn.addEventListener('click', resetFormForNewSubmission);
        }
    }

    function showFieldError(field, message) {
        const el = document.getElementById(`error-${field}`);
        if (el) {
            el.textContent = message;
            el.style.display = 'block';
        }
    }

    function clearFieldError(field) {
        const el = document.getElementById(`error-${field}`);
        if (el) {
            el.textContent = '';
            el.style.display = 'none';
        }
    }

    function clearAllErrors() {
        ['overall_rating', 'ease_of_use_rating', 'features_rating', 'performance_rating', 'recommendation', 'suggestions'].forEach(clearFieldError);
        const errBanner = document.getElementById('feedback-error-banner');
        if (errBanner) {
            errBanner.textContent = '';
            errBanner.style.display = 'none';
        }
    }

    function validateClientForm() {
        clearAllErrors();
        let valid = true;

        const labels = {
            overall_rating: 'Overall Experience',
            ease_of_use_rating: 'Ease of Use',
            features_rating: 'Features',
            performance_rating: 'Performance',
        };

        RATING_FIELDS.forEach((field) => {
            const val = state.ratings[field];
            if (!val || val < 1 || val > 5) {
                showFieldError(field, `Please select a 1–5 star rating for ${labels[field]}.`);
                valid = false;
            }
        });

        const recChecked = document.querySelector('input[name="recommendation"]:checked');
        if (!recChecked) {
            showFieldError('recommendation', 'Please select Yes, Maybe, or No.');
            valid = false;
        }

        const suggestions = (document.getElementById('feedback-suggestions')?.value || '').trim();
        if (suggestions.length > 2000) {
            showFieldError('suggestions', 'Suggestions cannot exceed 2000 characters.');
            valid = false;
        }

        if (!valid) {
            const errBanner = document.getElementById('feedback-error-banner');
            if (errBanner) {
                errBanner.textContent = 'Please complete all required ratings and recommendation fields before submitting.';
                errBanner.style.display = 'block';
            }
        }
        return valid;
    }

    async function handleSubmit(e) {
        e.preventDefault();
        if (state.submitting) return;
        if (!validateClientForm()) return;

        const submitBtn = document.getElementById('submit-feedback-btn');
        const errBanner = document.getElementById('feedback-error-banner');
        const successBanner = document.getElementById('feedback-success-banner');

        state.submitting = true;
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.textContent = 'Submitting...';
        }

        const likedFeatures = Array.from(document.querySelectorAll('input[name="liked_features"]:checked')).map((el) => el.value);
        const improvementAreas = Array.from(document.querySelectorAll('input[name="improvement_areas"]:checked')).map((el) => el.value);
        const rec = document.querySelector('input[name="recommendation"]:checked')?.value || '';

        const payload = {
            overall_rating: state.ratings.overall_rating,
            ease_of_use_rating: state.ratings.ease_of_use_rating,
            features_rating: state.ratings.features_rating,
            performance_rating: state.ratings.performance_rating,
            liked_features: likedFeatures,
            liked_other: (document.getElementById('liked-other-input')?.value || '').trim() || null,
            improvement_areas: improvementAreas,
            improvement_other: (document.getElementById('improvement-other-input')?.value || '').trim() || null,
            suggestions: (document.getElementById('feedback-suggestions')?.value || '').trim() || null,
            recommendation: rec,
            is_anonymous: Boolean(document.getElementById('feedback-anonymous')?.checked),
            idempotency_key: state.idempotencyKey,
        };

        try {
            const resp = await fetch('/api/feedback/', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload),
            });
            const data = await resp.json();
            if (!resp.ok) {
                if (errBanner) {
                    errBanner.textContent = data.error || 'Could not submit feedback.';
                    errBanner.style.display = 'block';
                }
                if (typeof showToast === 'function') showToast(data.error || 'Submission failed.', 'error');
                return;
            }

            if (successBanner) successBanner.style.display = 'flex';
            const form = document.getElementById('feedback-form');
            if (form) form.style.display = 'none';
            if (typeof showToast === 'function') showToast('Feedback submitted! Thank you.', 'success');
        } catch (err) {
            console.error('Feedback submission failed:', err);
            if (errBanner) {
                errBanner.textContent = 'Network error while submitting feedback. Please try again.';
                errBanner.style.display = 'block';
            }
            if (typeof showToast === 'function') showToast('Network error submitting feedback.', 'error');
        } finally {
            state.submitting = false;
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.textContent = 'Submit Feedback';
            }
        }
    }

    function resetFormForNewSubmission() {
        const form = document.getElementById('feedback-form');
        const successBanner = document.getElementById('feedback-success-banner');
        if (successBanner) successBanner.style.display = 'none';
        if (form) {
            form.reset();
            form.style.display = 'flex';
        }
        RATING_FIELDS.forEach((f) => {
            state.ratings[f] = 0;
        });
        state.idempotencyKey = generateIdempotencyKey();
        document.getElementById('liked-other-wrap').style.display = 'none';
        document.getElementById('improvement-other-wrap').style.display = 'none';
        clearAllErrors();

        document.querySelectorAll('.star-rating-group').forEach((group) => {
            const field = group.dataset.field;
            group.querySelectorAll('.star-btn').forEach((btn) => {
                btn.classList.remove('is-filled', 'is-hover');
                btn.setAttribute('aria-checked', 'false');
            });
            const readout = document.getElementById(`readout-${field}`);
            if (readout) {
                readout.textContent = 'Not rated';
                readout.classList.remove('is-rated');
            }
        });
        const counter = document.getElementById('suggestions-char-count');
        if (counter) counter.textContent = '0 / 2000';
    }
})();
