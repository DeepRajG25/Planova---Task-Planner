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
        updateKey: generateKey(),
        avatarKey: generateKey(),
        deleteKey: generateKey(),
    };

    document.addEventListener('DOMContentLoaded', () => {
        bindAvatarPicker();
        bindProfileForm();
        bindDeleteModal();
    });

    function bindAvatarPicker() {
        const grid = document.getElementById('avatar-picker-grid');
        if (!grid) return;

        grid.querySelectorAll('.avatar-tile').forEach((tile) => {
            tile.addEventListener('click', async () => {
                if (state.savingAvatar) return;
                const avatarId = tile.dataset.avatar;
                if (!avatarId || tile.classList.contains('is-selected')) return;

                await saveAvatarSelection(avatarId, grid);
            });
        });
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
            const newUrl = data.user?.avatar_url || `/static/img/avatars/${avatarId}.svg`;
            const previewImg = document.getElementById('profile-avatar-preview');
            const summaryImg = document.getElementById('profile-summary-avatar');
            if (previewImg) previewImg.src = newUrl;
            if (summaryImg) summaryImg.src = newUrl;

            tiles.forEach((btn) => {
                const selected = btn.dataset.avatar === avatarId;
                btn.classList.toggle('is-selected', selected);
                btn.setAttribute('aria-pressed', selected ? 'true' : 'false');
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
        const userEl = document.getElementById('profile-display-username');
        const emailEl = document.getElementById('profile-display-email');
        const dobEl = document.getElementById('profile-display-dob');

        if (nameEl) nameEl.textContent = user.full_name || user.username;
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
})();
