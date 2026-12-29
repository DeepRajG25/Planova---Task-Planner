// static/js/date-format.js
/**
 * Planova DD/MM/YYYY Date Input Enhancer
 *
 * Wraps native <input type="date"> controls with a locale-independent text input
 * that displays and accepts DD/MM/YYYY while keeping the underlying native input
 * (and its YYYY-MM-DD value) intact for existing JS, FormData, and backend APIs.
 * Clicking the calendar icon opens the browser's native date picker.
 */
(function () {
    const CALENDAR_SVG =
        '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" ' +
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        '<rect x="3" y="4" width="18" height="18" rx="2" ry="2"/>' +
        '<line x1="16" y1="2" x2="16" y2="6"/>' +
        '<line x1="8" y1="2" x2="8" y2="6"/>' +
        '<line x1="3" y1="10" x2="21" y2="10"/>' +
        '</svg>';

    const nativeValueDescriptor = Object.getOwnPropertyDescriptor(
        HTMLInputElement.prototype,
        'value'
    );

    function pad2(n) {
        return String(n).padStart(2, '0');
    }

    function isoToDmy(iso) {
        if (!iso || typeof iso !== 'string') return '';
        const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso.trim());
        if (!m) return '';
        return `${m[3]}/${m[2]}/${m[1]}`;
    }

    function dmyToIso(dmy) {
        if (!dmy || typeof dmy !== 'string') return '';
        const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(dmy.trim());
        if (!m) return null;
        const day = Number(m[1]);
        const month = Number(m[2]);
        const year = Number(m[3]);
        if (year < 1 || month < 1 || month > 12 || day < 1 || day > 31) {
            return null;
        }
        const dt = new Date(year, month - 1, day);
        if (
            dt.getFullYear() !== year ||
            dt.getMonth() !== month - 1 ||
            dt.getDate() !== day
        ) {
            return null;
        }
        return `${String(year).padStart(4, '0')}-${pad2(month)}-${pad2(day)}`;
    }

    function formatDigitsAsDmy(raw) {
        const digits = String(raw || '').replace(/\D/g, '').slice(0, 8);
        if (digits.length <= 2) return digits;
        if (digits.length <= 4) return `${digits.slice(0, 2)}/${digits.slice(2)}`;
        return `${digits.slice(0, 2)}/${digits.slice(2, 4)}/${digits.slice(4)}`;
    }

    function getNativeValue(input) {
        return nativeValueDescriptor.get.call(input);
    }

    function setNativeValue(input, val) {
        nativeValueDescriptor.set.call(input, val);
    }

    function dispatchValueEvents(input) {
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.dispatchEvent(new Event('change', { bubbles: true }));
    }

    function enhanceInput(nativeInput) {
        if (!nativeInput || nativeInput.dataset.dmyEnhanced === '1') return;
        if (nativeInput.type !== 'date') return;

        nativeInput.dataset.dmyEnhanced = '1';

        const wrapper = document.createElement('span');
        wrapper.className = 'dmy-date-field';

        const textInput = document.createElement('input');
        textInput.type = 'text';
        textInput.inputMode = 'numeric';
        textInput.maxLength = 10;
        textInput.autocomplete = 'off';
        textInput.spellcheck = false;
        textInput.placeholder = 'DD/MM/YYYY';
        if (nativeInput.className) {
            textInput.className = `${nativeInput.className} dmy-date-input`;
        } else {
            textInput.className = 'dmy-date-input';
        }
        if (nativeInput.id) {
            textInput.id = `${nativeInput.id}-dmy`;
            const labels = document.querySelectorAll(`label[for="${CSS.escape(nativeInput.id)}"]`);
            labels.forEach((lbl) => {
                lbl.htmlFor = textInput.id;
            });
        }
        if (nativeInput.disabled) {
            textInput.disabled = true;
        }
        if (nativeInput.required) {
            textInput.required = true;
        }
        const ariaLabel = nativeInput.getAttribute('aria-label');
        if (ariaLabel) {
            textInput.setAttribute('aria-label', ariaLabel);
        }

        const pickerBtn = document.createElement('button');
        pickerBtn.type = 'button';
        pickerBtn.className = 'dmy-date-picker-btn';
        pickerBtn.setAttribute('aria-label', 'Open calendar picker');
        pickerBtn.title = 'Choose date';
        pickerBtn.innerHTML = CALENDAR_SVG;
        if (nativeInput.disabled) {
            pickerBtn.disabled = true;
        }

        // Insert wrapper right where the native input sits
        nativeInput.parentNode.insertBefore(wrapper, nativeInput);
        wrapper.appendChild(textInput);
        wrapper.appendChild(pickerBtn);
        wrapper.appendChild(nativeInput);

        // Visually hide native input while keeping it usable for showPicker() & form submission
        nativeInput.classList.add('dmy-native-date');
        nativeInput.setAttribute('tabindex', '-1');
        nativeInput.setAttribute('aria-hidden', 'true');

        // Initial value sync
        textInput.value = isoToDmy(getNativeValue(nativeInput));

        // Intercept programmatic value assignments to nativeInput (e.g. el.value = '2026-12-28')
        let syncing = false;
        Object.defineProperty(nativeInput, 'value', {
            configurable: true,
            enumerable: true,
            get() {
                return getNativeValue(this);
            },
            set(val) {
                setNativeValue(this, val);
                if (!syncing) {
                    textInput.value = isoToDmy(val);
                    textInput.setCustomValidity('');
                }
            },
        });

        // Typing into the visible DD/MM/YYYY field
        textInput.addEventListener('input', () => {
            const raw = textInput.value;
            const formatted = formatDigitsAsDmy(raw);
            if (textInput.value !== formatted) {
                textInput.value = formatted;
            }

            if (formatted === '') {
                textInput.setCustomValidity('');
                syncing = true;
                const prev = getNativeValue(nativeInput);
                setNativeValue(nativeInput, '');
                syncing = false;
                if (prev !== '') dispatchValueEvents(nativeInput);
                return;
            }

            if (formatted.length === 10) {
                const iso = dmyToIso(formatted);
                if (iso) {
                    textInput.setCustomValidity('');
                    syncing = true;
                    const prev = getNativeValue(nativeInput);
                    setNativeValue(nativeInput, iso);
                    syncing = false;
                    if (prev !== iso) dispatchValueEvents(nativeInput);
                } else {
                    textInput.setCustomValidity('Please enter a valid date as DD/MM/YYYY.');
                }
            } else {
                // Partially entered; clear hidden value until complete
                textInput.setCustomValidity('Please enter a valid date as DD/MM/YYYY.');
                syncing = true;
                setNativeValue(nativeInput, '');
                syncing = false;
            }
        });

        textInput.addEventListener('blur', () => {
            const val = textInput.value.trim();
            if (val === '') {
                textInput.setCustomValidity('');
                return;
            }
            const iso = dmyToIso(val);
            if (!iso) {
                textInput.setCustomValidity('Please enter a valid date as DD/MM/YYYY.');
            } else {
                textInput.setCustomValidity('');
            }
        });

        // Calendar popup selection updates the visible DD/MM/YYYY text field
        nativeInput.addEventListener('change', () => {
            if (syncing) return;
            const iso = getNativeValue(nativeInput);
            textInput.value = isoToDmy(iso);
            textInput.setCustomValidity('');
        });

        // Open native picker on calendar icon click
        pickerBtn.addEventListener('click', () => {
            if (nativeInput.disabled) return;
            if (typeof nativeInput.showPicker === 'function') {
                try {
                    nativeInput.showPicker();
                    return;
                } catch (e) {
                    // Fallback below if browser blocks showPicker
                }
            }
            nativeInput.focus();
            nativeInput.click();
        });

        // Re-sync after form reset
        if (nativeInput.form) {
            nativeInput.form.addEventListener('reset', () => {
                setTimeout(() => {
                    textInput.value = isoToDmy(getNativeValue(nativeInput));
                    textInput.setCustomValidity('');
                }, 0);
            });
        }
    }

    function enhanceAll(root = document) {
        root.querySelectorAll('input[type="date"]').forEach(enhanceInput);
    }

    window.PlanovaDateFormat = {
        enhanceAll,
        enhanceInput,
        isoToDmy,
        dmyToIso,
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => enhanceAll(document));
    } else {
        enhanceAll(document);
    }
})();
