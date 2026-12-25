/* ==========================================================================
   QuizMaster — One UI 9.0 Interactions (Toasts, Modals, Bottom Sheets)
   ========================================================================== */

(function () {
  // Toast Notifications
  window.showToast = function (message, type = 'info') {
    const container = document.getElementById('toastContainer');
    if (!container) return;

    const card = document.createElement('div');
    card.className = `oui-toast oui-toast--${type} toast-card toast-${type}`;
    card.setAttribute('role', 'status');

    const text = document.createElement('span');
    text.textContent = message;

    const closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.className = 'oui-toast__close';
    closeBtn.setAttribute('aria-label', 'Dismiss notification');
    closeBtn.innerHTML = '✕';
    closeBtn.addEventListener('click', () => card.remove());

    card.appendChild(text);
    card.appendChild(closeBtn);
    container.appendChild(card);

    setTimeout(() => {
      if (card.parentElement) card.remove();
    }, 4500);
  };

  // Auto-dismiss initial server-flashed toasts
  document.addEventListener('DOMContentLoaded', () => {
    setTimeout(() => {
      document.querySelectorAll('#toastContainer .oui-toast, #toastContainer .toast-card')
        .forEach((t) => t.remove());
    }, 4500);
  });

  // Accessible Modal & Bottom Sheet Manager
  let lastFocusedElement = null;

  window.OneUIModal = {
    open(id) {
      const backdrop = document.getElementById(id);
      if (!backdrop) return;
      lastFocusedElement = document.activeElement;
      backdrop.classList.add('is-open');
      backdrop.setAttribute('aria-hidden', 'false');
      document.body.style.overflow = 'hidden';

      const focusTarget = backdrop.querySelector('button, [href], input, select, textarea');
      if (focusTarget) {
        setTimeout(() => focusTarget.focus(), 50);
      }
    },

    close(id) {
      const backdrop = document.getElementById(id);
      if (!backdrop) return;
      backdrop.classList.remove('is-open');
      backdrop.setAttribute('aria-hidden', 'true');
      document.body.style.overflow = '';
      if (lastFocusedElement && typeof lastFocusedElement.focus === 'function') {
        lastFocusedElement.focus();
      }
    }
  };

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      document.querySelectorAll('.oui-modal-backdrop.is-open').forEach((el) => {
        window.OneUIModal.close(el.id);
      });
    }
  });

  document.addEventListener('click', (e) => {
    if (e.target.classList && e.target.classList.contains('oui-modal-backdrop')) {
      window.OneUIModal.close(e.target.id);
    }
  });
})();
