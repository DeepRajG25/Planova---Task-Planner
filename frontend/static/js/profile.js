// static/js/profile.js
/**
 * Planova Profile & Account Settings client:
 * - Updates profile fields via PATCH /api/profile/ without page reload
 * - Displays consistent success/error popups backed by server confirmation
 * - Manages Delete Account confirmation modal, password re-auth, loading locks, and session exit
 */
(function () {

    const state = {
        savingProfile: false,
        savingAvatar: false,
        deletingAccount: false,
        hasCustomAvatar: false,
        updateKey: generateKey(),
        avatarKey: generateKey(),
        deleteKey: generateKey(),
        pendingPhoto: null,
        previewUrl: null,
        savedAvatarUrl: null,
    };

    document.addEventListener('DOMContentLoaded', () => {
        const card = document.getElementById('profile-avatar-card');
        const previewImg = document.getElementById('profile-avatar-preview');
        state.hasCustomAvatar = card?.dataset.hasCustom === 'true';
        state.savedAvatarUrl = previewImg?.getAttribute('src') || '';
        bindAvatarPicker();
        bindPhotoUpload();
        bindProfileForm();
        bindNotificationPreferences();
        loadProfileConnections();
        bindDeleteModal();
    });

    function bindAvatarPicker() {
        const grid = document.getElementById('avatar-picker-grid');
        if (!grid) return;

        grid.querySelectorAll('.avatar-tile').forEach((tile) => {
            tile.addEventListener('click', async () => {
                if (state.savingAvatar) return;
                const avatarId = tile.dataset.avatar;
                if (!avatarId || (tile.classList.contains('is-selected') && !state.hasCustomAvatar)) return;

                clearPendingPhoto();
                await saveAvatarSelection(avatarId, grid);
            });
        });
    }

    function updateAvatarDisplay(user, refresh = false) {
        const src = user.avatar_url + (refresh ? `${user.avatar_url.includes('?') ? '&' : '?'}v=${Date.now()}` : '');
        state.hasCustomAvatar = Boolean(user.has_custom_avatar);
        const removeBtn = document.getElementById('remove-custom-avatar-btn');
        if (removeBtn) removeBtn.hidden = !state.hasCustomAvatar;
        state.savedAvatarUrl = src;
        clearPendingPhoto();
        ['#profile-avatar-preview', '#profile-summary-avatar', '.user-avatar img'].forEach(selector => {
            const img = document.querySelector(selector);
            if (img) img.src = src;
        });
        document.querySelectorAll('.avatar-tile').forEach(tile => {
            const selected = !user.has_custom_avatar && tile.dataset.avatar === user.avatar;
            tile.classList.toggle('is-selected', selected);
            tile.setAttribute('aria-pressed', String(selected));
        });
    }

    function clearPendingPhoto() {
        if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
        state.previewUrl = null;
        state.pendingPhoto = null;
        const preview = document.getElementById('profile-avatar-preview');
        if (preview && state.savedAvatarUrl) preview.src = state.savedAvatarUrl;
        const form = document.getElementById('profile-photo-form');
        if (!form) return;
        form.reset();
        document.getElementById('save-photo-btn').disabled = true;
        document.getElementById('cancel-photo-btn').hidden = true;
        document.getElementById('profile-photo-status').textContent = 'JPG, PNG or WebP · Up to 10 MB';
    }

    function lockAvatarControls(locked) {
        state.savingAvatar = locked;
        document.querySelectorAll('.avatar-tile, #choose-photo-btn, #cancel-photo-btn, #remove-custom-avatar-btn').forEach(btn => { btn.disabled = locked; });
        const save = document.getElementById('save-photo-btn');
        if (save) save.disabled = locked || !state.pendingPhoto;
    }

    async function preparePhoto(file) {
        if (!file || file.size > 10 * 1024 * 1024 || !/\.(jpe?g|png|webp)$/i.test(file.name)) {
            throw new Error('Choose a JPG, PNG or WebP image up to 10 MB.');
        }
        const url = URL.createObjectURL(file);
        try {
            const image = new Image();
            image.src = url;
            await image.decode();
            if (!image.naturalWidth || !image.naturalHeight || image.naturalWidth * image.naturalHeight > 40_000_000) {
                throw new Error('Image dimensions are too large. Choose a smaller image.');
            }
            const canvas = document.createElement('canvas');
            canvas.width = canvas.height = 256;
            const ctx = canvas.getContext('2d');
            const side = Math.min(image.naturalWidth, image.naturalHeight);
            ctx.drawImage(image, (image.naturalWidth - side) / 2, (image.naturalHeight - side) / 2, side, side, 0, 0, 256, 256);
            const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
            if (!blob) throw new Error('Unable to prepare this image.');
            return blob;
        } finally {
            URL.revokeObjectURL(url);
        }
    }

    function bindPhotoUpload() {
        const form = document.getElementById('profile-photo-form');
        if (!form) return;
        const fileInput = document.getElementById('profile-photo-file');
        const preview = document.getElementById('profile-avatar-preview');
        const status = document.getElementById('profile-photo-status');
        const save = document.getElementById('save-photo-btn');
        state.savedAvatarUrl = preview.src;
        document.getElementById('choose-photo-btn').addEventListener('click', () => fileInput.click());
        document.getElementById('cancel-photo-btn').addEventListener('click', clearPendingPhoto);
        fileInput.addEventListener('change', async () => {
            const file = fileInput.files[0];
            if (!file || state.savingAvatar) return;
            clearPendingPhoto();
            lockAvatarControls(true);
            status.textContent = 'Preparing photo…';
            try {
                state.pendingPhoto = await preparePhoto(file);
                state.previewUrl = URL.createObjectURL(state.pendingPhoto);
                preview.src = state.previewUrl;
                document.getElementById('cancel-photo-btn').hidden = false;
                status.textContent = 'Preview ready. Save photo to apply it to your profile.';
            } catch (error) {
                clearPendingPhoto();
                status.textContent = error.message || 'Unable to open this image.';
            } finally {
                lockAvatarControls(false);
            }
        });
        document.getElementById('remove-custom-avatar-btn')?.addEventListener('click', async () => {
            if (state.savingAvatar) return;
            lockAvatarControls(true);
            try {
                const resp = await fetch('/api/profile/avatar', { method: 'DELETE' });
                const result = await resp.json();
                if (!resp.ok) throw new Error(result.error || 'Unable to remove photo.');
                updateAvatarDisplay(result.user);
                showToast(result.message, 'success');
            } catch (error) {
                showToast(error.message, 'error');
            } finally {
                lockAvatarControls(false);
            }
        });
        form.addEventListener('submit', async event => {
            event.preventDefault();
            if (!state.pendingPhoto || state.savingAvatar) return;
            lockAvatarControls(true);
            save.textContent = 'Saving…';
            try {
                const data = new FormData();
                data.append('photo', state.pendingPhoto, 'profile.png');
                const resp = await fetch('/api/profile/photo', { method: 'POST', body: data, credentials: 'same-origin' });
                const result = await resp.json();
                if (!resp.ok) throw new Error(result.error || 'Unable to save your photo.');
                updateAvatarDisplay(result.user, true);
                status.textContent = 'Profile photo saved.';
                showToast(result.message, 'success', { title: 'Profile Updated' });
            } catch (error) {
                status.textContent = error.message || 'Upload failed. Please try again.';
                showToast(status.textContent, 'error', { title: 'Upload Error' });
            } finally {
                save.textContent = 'Save photo';
                lockAvatarControls(false);
            }
        });
    }

    async function saveAvatarSelection(avatarId, grid) {
        lockAvatarControls(true);

        try {
            const resp = await fetch('/api/profile/', {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    avatar: avatarId,
                    idempotency_key: state.avatarKey,
                }),
            });
            const data = await resp.json();
            if (!resp.ok) {
                showToast(data.error || 'Unable to update your profile picture.', 'error', { title: 'Update Error' });
                return;
            }

            state.avatarKey = generateKey();
            updateAvatarDisplay(data.user);

            showToast(data.message || 'Profile picture updated successfully!', 'success', { title: 'Profile Updated' });
        } catch (err) {
            console.error('Avatar update error:', err);
            showToast('Something went wrong. Please try again.', 'error', { title: 'Update Error' });
        } finally {
            lockAvatarControls(false);
        }
    }

    function generateKey() {
        if (window.crypto && typeof window.crypto.randomUUID === 'function') {
            return window.crypto.randomUUID();
        }
        return `req-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    }

    function bindProfileForm() {
        const form = document.getElementById('profile-form');
        if (!form) return;
        form.addEventListener('submit', submitProfileUpdate);
    }

    async function submitProfileUpdate(e) {
        e.preventDefault();
        if (state.savingProfile) return;

        const form = e.target;
        const saveBtn = document.getElementById('save-profile-btn');
        const fullName = form.full_name.value.trim();
        const username = form.username.value.trim();
        const email = form.email.value.trim();
        const dob = form.date_of_birth.value.trim();

        if (!fullName) {
            showToast('Full name cannot be empty.', 'error', { title: 'Profile Update Failed' });
            return;
        }
        if (!username || username.length < 3 || /\s/.test(username)) {
            showToast('Username must be at least 3 characters without spaces.', 'error', { title: 'Profile Update Failed' });
            return;
        }
        if (!email || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
            showToast('Please enter a valid email address.', 'error', { title: 'Profile Update Failed' });
            return;
        }

        state.savingProfile = true;
        if (saveBtn) {
            saveBtn.disabled = true;
            saveBtn.textContent = 'Saving...';
        }

        try {
            const resp = await fetch('/api/profile/', {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    full_name: fullName,
                    username,
                    email,
                    date_of_birth: dob || null,
                    idempotency_key: state.updateKey,
                }),
            });
            const data = await resp.json();

            if (!resp.ok) {
                showToast(data.error || 'Unable to update your profile.', 'error', { title: 'Update Error' });
                return;
            }

            // Refresh idempotency key after confirmed server update
            state.updateKey = generateKey();
            updateDisplayedProfile(data.user);
            showToast(data.message || 'Profile updated successfully!', 'success', { title: 'Profile Updated' });
        } catch (err) {
            console.error('Profile update error:', err);
            showToast('Something went wrong. Please try again.', 'error', { title: 'Update Error' });
        } finally {
            state.savingProfile = false;
            if (saveBtn) {
                saveBtn.disabled = false;
                saveBtn.textContent = 'Save Changes';
            }
        }
    }

    function updateDisplayedProfile(user) {
        if (!user) return;
        const nameEl = document.getElementById('profile-display-name');
        const cardNameEl = document.getElementById('profile-card-user-name');
        const userEl = document.getElementById('profile-display-username');
        const emailEl = document.getElementById('profile-display-email');
        const dobEl = document.getElementById('profile-display-dob');

        if (nameEl) nameEl.textContent = user.full_name || user.username;
        if (cardNameEl) cardNameEl.textContent = user.full_name || user.username;
        if (userEl) userEl.textContent = `@${user.username}`;
        if (emailEl) emailEl.textContent = user.email;
        if (dobEl) dobEl.textContent = user.date_of_birth || 'Not set';
    }

    function bindDeleteModal() {
        const openBtn = document.getElementById('delete-account-btn');
        const modal = document.getElementById('delete-account-modal');
        const closeBtn = document.getElementById('close-delete-modal-btn');
        const cancelBtn = document.getElementById('cancel-delete-modal-btn');
        const form = document.getElementById('delete-account-form');

        if (openBtn) {
            openBtn.addEventListener('click', openDeleteModal);
        }
        if (closeBtn) {
            closeBtn.addEventListener('click', closeDeleteModal);
        }
        if (cancelBtn) {
            cancelBtn.addEventListener('click', closeDeleteModal);
        }
        if (modal) {
            modal.addEventListener('click', (e) => {
                if (e.target === modal && !state.deletingAccount) {
                    closeDeleteModal();
                }
            });
        }
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && modal && modal.style.display === 'flex' && !state.deletingAccount) {
                closeDeleteModal();
            }
        });
        if (form) {
            form.addEventListener('submit', confirmDeleteAccount);
        }
    }

    function openDeleteModal() {
        const modal = document.getElementById('delete-account-modal');
        const errEl = document.getElementById('delete-modal-error');
        const pwdEl = document.getElementById('delete-confirm-password');
        if (errEl) {
            errEl.textContent = '';
            errEl.style.display = 'none';
        }
        if (pwdEl) pwdEl.value = '';
        state.deleteKey = generateKey();
        if (modal) {
            modal.style.display = 'flex';
            if (pwdEl) pwdEl.focus();
        }
    }

    function closeDeleteModal() {
        if (state.deletingAccount) return;
        const modal = document.getElementById('delete-account-modal');
        if (modal) modal.style.display = 'none';
    }

    async function confirmDeleteAccount(e) {
        e.preventDefault();
        if (state.deletingAccount) return;

        const pwdEl = document.getElementById('delete-confirm-password');
        const errEl = document.getElementById('delete-modal-error');
        const confirmBtn = document.getElementById('confirm-delete-account-btn');
        const cancelBtn = document.getElementById('cancel-delete-modal-btn');
        const closeBtn = document.getElementById('close-delete-modal-btn');

        const password = pwdEl ? pwdEl.value : '';
        if (!password) {
            if (errEl) {
                errEl.textContent = 'Please enter your password to confirm account deletion.';
                errEl.style.display = 'block';
            }
            return;
        }

        if (errEl) {
            errEl.textContent = '';
            errEl.style.display = 'none';
        }

        state.deletingAccount = true;
        if (confirmBtn) {
            confirmBtn.disabled = true;
            confirmBtn.textContent = 'Deleting...';
        }
        if (cancelBtn) cancelBtn.disabled = true;
        if (closeBtn) closeBtn.disabled = true;

        try {
            const resp = await fetch('/api/profile/', {
                method: 'DELETE',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    password,
                    idempotency_key: state.deleteKey,
                }),
            });
            const data = await resp.json();

            if (!resp.ok) {
                const failureTitle = (data.details && data.details.title) || 'Account Deletion Failed';
                const failureMsg = data.error || "We couldn't delete your account. Please try again or contact support.";
                if (errEl) {
                    errEl.textContent = failureMsg;
                    errEl.style.display = 'block';
                }
                showToast(failureMsg, 'error', { title: failureTitle });
                state.deleteKey = generateKey();
                return;
            }

            // Confirmed deleted on backend: close confirm modal & show success popup + redirect
            const confirmModal = document.getElementById('delete-account-modal');
            if (confirmModal) confirmModal.style.display = 'none';

            const successModal = document.getElementById('account-deleted-modal');
            const titleEl = document.getElementById('deleted-success-title');
            const msgEl = document.getElementById('deleted-success-message');
            if (titleEl) titleEl.textContent = data.title || 'Account Deleted';
            if (msgEl) msgEl.textContent = data.message || 'Your Planova account has been successfully deleted. Thank you for being part of Planova.';
            if (successModal) successModal.style.display = 'flex';

            showToast(
                data.message || 'Your Planova account has been successfully deleted. Thank you for being part of Planova.',
                'success',
                { title: data.title || 'Account Deleted', duration: 2500 }
            );
            setTimeout(() => {
                window.location.href = '/api/auth/login';
            }, 1800);
        } catch (err) {
            console.error('Account deletion failed:', err);
            const fallbackMsg = "We couldn't delete your account. Please try again or contact support.";
            if (errEl) {
                errEl.textContent = fallbackMsg;
                errEl.style.display = 'block';
            }
            showToast(fallbackMsg, 'error', { title: 'Account Deletion Failed' });
            state.deleteKey = generateKey();
        } finally {
            state.deletingAccount = false;
            if (confirmBtn) {
                confirmBtn.disabled = false;
                confirmBtn.textContent = 'Yes, Delete My Account';
            }
            if (cancelBtn) cancelBtn.disabled = false;
            if (closeBtn) closeBtn.disabled = false;
        }
    }

    async function bindNotificationPreferences() {
        const grid = document.getElementById('notif-prefs-grid');
        if (!grid) return;
        const inputs = Array.from(grid.querySelectorAll('input[type="checkbox"]'));
        try {
            const resp = await fetch('/api/notifications/preferences');
            if (resp.ok) {
                const prefs = await resp.json();
                inputs.forEach((chk) => {
                    if (chk.name in prefs) chk.checked = Boolean(prefs[chk.name]);
                });
            }
        } catch (err) {
            console.error('Failed to load notification preferences:', err);
        }

        inputs.forEach((chk) => {
            chk.addEventListener('change', async () => {
                const payload = { [chk.name]: chk.checked };
                try {
                    const resp = await fetch('/api/notifications/preferences', {
                        method: 'PATCH',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(payload),
                    });
                    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
                    showToast('Notification preferences updated.', 'success');
                } catch (err) {
                    console.error('Failed to save notification preference:', err);
                    chk.checked = !chk.checked;
                    showToast('Could not save notification preference.', 'error');
                }
            });
        });
    }

    async function loadProfileConnections() {
        const listEl = document.getElementById('profile-connections-list');
        const emptyEl = document.getElementById('profile-connections-empty');
        const countEl = document.getElementById('profile-connections-count');
        if (!listEl) return;

        try {
            const resp = await fetch('/api/connections/');
            if (!resp.ok) return;
            const data = await resp.json();
            const connections = Array.isArray(data.connections) ? data.connections : [];
            if (countEl) countEl.textContent = String(connections.length);
            listEl.innerHTML = '';

            if (!connections.length) {
                if (emptyEl) emptyEl.style.display = 'block';
                return;
            }
            if (emptyEl) emptyEl.style.display = 'none';

            connections.slice(0, 6).forEach((person) => {
                const card = document.createElement('article');
                card.className = 'person-card person-card-compact';
                card.innerHTML = `
                    <div class="person-card-head">
                        <img src="${escapeProfileHtml(person.avatar_url)}" alt="${escapeProfileHtml(person.display_name)}" class="person-avatar">
                        <div class="person-meta">
                            <div class="person-name-row">
                                <strong class="person-name">${escapeProfileHtml(person.display_name)}</strong>
                                <span class="badge conn-badge-connected">Connected</span>
                            </div>
                            <span class="person-username">@${escapeProfileHtml(person.username)}</span>
                        </div>
                    </div>
                `;
                listEl.appendChild(card);
            });
        } catch (err) {
            console.error('Failed to load connections on profile:', err);
        }
    }

    function escapeProfileHtml(str) {
        const div = document.createElement('div');
        div.appendChild(document.createTextNode(String(str ?? '')));
        return div.innerHTML;
    }
})();
