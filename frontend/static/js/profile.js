// static/js/profile.js
/**
 * Planova Profile & Account Settings client:
 * - Updates profile fields via PATCH /api/profile/ without page reload
 * - Displays consistent success/error popups backed by server confirmation
 * - Manages Delete Account confirmation modal, password re-auth, loading locks, and session exit
 */
(function () {
    const MAX_IMAGE_BYTES = 2 * 1024 * 1024;
    const ALLOWED_EXT_RE = /\.(jpe?g|png|webp)$/i;

    const state = {
        savingProfile: false,
        savingAvatar: false,
        deletingAccount: false,
        hasCustomAvatar: false,
        currentAvatarUrl: '',
        pendingFile: null,
        pendingObjectUrl: null,
        updateKey: generateKey(),
        avatarKey: generateKey(),
        deleteKey: generateKey(),
    };

    document.addEventListener('DOMContentLoaded', () => {
        const card = document.getElementById('profile-avatar-card');
        const previewImg = document.getElementById('profile-avatar-preview');
        state.hasCustomAvatar = card?.dataset.hasCustom === 'true';
        state.currentAvatarUrl = previewImg?.getAttribute('src') || '';
        bindAvatarPicker();
        bindCustomAvatarUpload();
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

                clearPendingFilePreview(false);
                await saveAvatarSelection(avatarId, grid);
            });
        });
    }

    function bindCustomAvatarUpload() {
        const input = document.getElementById('custom-avatar-input');
        const changeBtn = document.getElementById('change-picture-btn');
        const saveBtn = document.getElementById('save-custom-avatar-btn');
        const cancelBtn = document.getElementById('cancel-custom-avatar-btn');
        const removeBtn = document.getElementById('remove-custom-avatar-btn');

        if (changeBtn && input) {
            changeBtn.addEventListener('click', () => {
                if (!state.savingAvatar) input.click();
            });
        }
        if (input) {
            input.addEventListener('change', () => handleFileSelection(input));
        }
        if (saveBtn) {
            saveBtn.addEventListener('click', uploadPendingCustomPicture);
        }
        if (cancelBtn) {
            cancelBtn.addEventListener('click', () => clearPendingFilePreview(true));
        }
        if (removeBtn) {
            removeBtn.addEventListener('click', removeCustomPicture);
        }
    }

    function handleFileSelection(input) {
        const file = input.files && input.files[0];
        if (!file) return;

        if (!ALLOWED_EXT_RE.test(file.name)) {
            input.value = '';
            showToast('Please choose a valid JPG, JPEG, PNG, or WEBP image.', 'error', { title: 'Invalid File' });
            return;
        }
        if (file.size <= 0 || file.size > MAX_IMAGE_BYTES) {
            input.value = '';
            showToast('Profile picture must be 2 MB or smaller.', 'error', { title: 'File Too Large' });
            return;
        }

        if (state.pendingObjectUrl) {
            URL.revokeObjectURL(state.pendingObjectUrl);
        }
        state.pendingFile = file;
        state.pendingObjectUrl = URL.createObjectURL(file);

        const previewImg = document.getElementById('profile-avatar-preview');
        const confirmRow = document.getElementById('custom-avatar-preview-actions');
        const infoEl = document.getElementById('custom-avatar-selected-info');
        if (previewImg) previewImg.src = state.pendingObjectUrl;
        if (infoEl) {
            const kb = Math.max(1, Math.round(file.size / 1024));
            infoEl.textContent = `Preview ready: ${file.name} (${kb} KB)`;
        }
        if (confirmRow) confirmRow.style.display = 'flex';
    }

    function clearPendingFilePreview(restoreImage) {
        if (state.pendingObjectUrl) {
            URL.revokeObjectURL(state.pendingObjectUrl);
            state.pendingObjectUrl = null;
        }
        state.pendingFile = null;
        const input = document.getElementById('custom-avatar-input');
        const confirmRow = document.getElementById('custom-avatar-preview-actions');
        const previewImg = document.getElementById('profile-avatar-preview');
        if (input) input.value = '';
        if (confirmRow) confirmRow.style.display = 'none';
        if (restoreImage && previewImg && state.currentAvatarUrl) {
            previewImg.src = state.currentAvatarUrl;
        }
    }

    async function uploadPendingCustomPicture() {
        if (!state.pendingFile || state.savingAvatar) return;

        const saveBtn = document.getElementById('save-custom-avatar-btn');
        const cancelBtn = document.getElementById('cancel-custom-avatar-btn');
        const changeBtn = document.getElementById('change-picture-btn');
        state.savingAvatar = true;
        if (saveBtn) { saveBtn.disabled = true; saveBtn.textContent = 'Saving...'; }
        if (cancelBtn) cancelBtn.disabled = true;
        if (changeBtn) changeBtn.disabled = true;

        try {
            const formData = new FormData();
            formData.append('avatar_file', state.pendingFile);
            const resp = await fetch('/api/profile/avatar', {
                method: 'POST',
                body: formData,
            });
            const data = await resp.json();
            if (!resp.ok) {
                showToast(data.error || 'Unable to upload profile picture.', 'error', { title: 'Upload Failed' });
                return;
            }
            applyAvatarState(data.user);
            clearPendingFilePreview(false);
            showToast(data.message || 'Custom profile picture uploaded successfully!', 'success', { title: 'Profile Updated' });
        } catch (err) {
            console.error('Custom avatar upload error:', err);
            showToast('Unable to upload profile picture. Please try again.', 'error', { title: 'Upload Failed' });
        } finally {
            state.savingAvatar = false;
            if (saveBtn) { saveBtn.disabled = false; saveBtn.textContent = 'Save Picture'; }
            if (cancelBtn) cancelBtn.disabled = false;
            if (changeBtn) changeBtn.disabled = false;
        }
    }

    async function removeCustomPicture() {
        if (state.savingAvatar || !state.hasCustomAvatar) return;
        const removeBtn = document.getElementById('remove-custom-avatar-btn');
        state.savingAvatar = true;
        if (removeBtn) { removeBtn.disabled = true; removeBtn.textContent = 'Removing...'; }

        try {
            const resp = await fetch('/api/profile/avatar', { method: 'DELETE' });
            const data = await resp.json();
            if (!resp.ok) {
                showToast(data.error || 'Unable to remove custom picture.', 'error', { title: 'Error' });
                return;
            }
            clearPendingFilePreview(false);
            applyAvatarState(data.user);
            showToast(data.message || 'Reverted to your assigned avatar.', 'success', { title: 'Profile Updated' });
        } catch (err) {
            console.error('Remove custom avatar error:', err);
            showToast('Unable to remove custom picture. Please try again.', 'error', { title: 'Error' });
        } finally {
            state.savingAvatar = false;
            if (removeBtn) { removeBtn.disabled = false; removeBtn.textContent = 'Remove Custom Picture'; }
        }
    }

    function applyAvatarState(user) {
        if (!user) return;
        const hasCustom = Boolean(user.has_custom_avatar);
        const newUrl = user.avatar_url || `/static/img/avatars/${user.avatar || 'avatar-01'}.svg`;
        state.hasCustomAvatar = hasCustom;
        state.currentAvatarUrl = newUrl;

        const previewImg = document.getElementById('profile-avatar-preview');
        const summaryImg = document.getElementById('profile-summary-avatar');
        const statusEl = document.getElementById('profile-avatar-status');
        const removeBtn = document.getElementById('remove-custom-avatar-btn');
        const card = document.getElementById('profile-avatar-card');
        if (previewImg) previewImg.src = newUrl;
        if (summaryImg) summaryImg.src = newUrl;
        if (card) card.dataset.hasCustom = hasCustom ? 'true' : 'false';
        if (statusEl) {
            statusEl.textContent = hasCustom
                ? 'Custom profile picture active'
                : 'Using assigned Planova avatar · Upload your own JPG, PNG, or WEBP (max 2 MB)';
        }
        if (removeBtn) removeBtn.style.display = hasCustom ? 'inline-flex' : 'none';

        const grid = document.getElementById('avatar-picker-grid');
        if (grid) {
            grid.querySelectorAll('.avatar-tile').forEach((btn) => {
                const selected = !hasCustom && btn.dataset.avatar === user.avatar;
                btn.classList.toggle('is-selected', selected);
                btn.setAttribute('aria-pressed', selected ? 'true' : 'false');
            });
        }
    }

    async function saveAvatarSelection(avatarId, grid) {
        state.savingAvatar = true;
        const tiles = Array.from(grid.querySelectorAll('.avatar-tile'));
        tiles.forEach((btn) => { btn.disabled = true; });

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
            applyAvatarState(data.user || {
                avatar: avatarId,
                avatar_url: `/static/img/avatars/${avatarId}.svg`,
                has_custom_avatar: false,
            });

            showToast(data.message || 'Profile picture updated successfully!', 'success', { title: 'Profile Updated' });
        } catch (err) {
            console.error('Avatar update error:', err);
            showToast('Something went wrong. Please try again.', 'error', { title: 'Update Error' });
        } finally {
            state.savingAvatar = false;
            tiles.forEach((btn) => { btn.disabled = false; });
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
