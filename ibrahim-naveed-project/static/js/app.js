document.addEventListener('DOMContentLoaded', () => {
    // Disable submit buttons during POST submission to avoid duplicate submits.
    document.querySelectorAll('form[data-disable-on-submit]').forEach((form) => {
        form.addEventListener('submit', () => {
            const btn = form.querySelector('button[type="submit"]');
            if (btn) {
                btn.disabled = true;
                if (btn.dataset.loadingText) {
                    btn.textContent = btn.dataset.loadingText;
                }
            }
        });
    });

    // Wire shared Bootstrap confirmation modal for destructive POST actions.
    const modalEl = document.getElementById('htConfirmModal');
    if (modalEl) {
        const titleEl = document.getElementById('htConfirmTitle');
        const messageEl = document.getElementById('htConfirmMessage');
        const formEl = document.getElementById('htConfirmForm');
        const submitBtn = document.getElementById('htConfirmSubmit');

        modalEl.addEventListener('show.bs.modal', (event) => {
            const trigger = event.relatedTarget;
            if (!trigger) {
                return;
            }
            formEl.setAttribute('action', trigger.getAttribute('data-confirm-action') || '');
            titleEl.textContent = trigger.getAttribute('data-confirm-title') || 'Confirm action';
            messageEl.textContent =
                trigger.getAttribute('data-confirm-message') || 'Are you sure you want to continue?';
            submitBtn.textContent = trigger.getAttribute('data-confirm-btn') || 'Confirm';
        });
    }
});
