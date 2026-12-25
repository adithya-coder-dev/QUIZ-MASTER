/* ==========================================================================
   QuizMaster — One UI 9.0 Navigation Controller
   ========================================================================== */

(function () {
  const COLLAPSE_KEY = 'qm_sidebar_collapsed';

  function initSidebar() {
    const sb = document.getElementById('mainSidebar');
    if (!sb) return;
    if (localStorage.getItem(COLLAPSE_KEY) === 'true' && window.innerWidth > 768) {
      sb.classList.add('collapsed');
    }
  }

  window.toggleSidebar = function () {
    const sb = document.getElementById('mainSidebar');
    if (!sb) return;

    if (window.innerWidth <= 768) {
      window.toggleMobileDrawer();
      return;
    }

    sb.classList.toggle('collapsed');
    localStorage.setItem(COLLAPSE_KEY, sb.classList.contains('collapsed') ? 'true' : 'false');
  };

  window.toggleMobileDrawer = function (forceState) {
    const sb = document.getElementById('mainSidebar');
    const backdrop = document.getElementById('sidebarBackdrop');
    if (!sb) return;

    const shouldOpen = typeof forceState === 'boolean'
      ? forceState
      : !sb.classList.contains('open-mobile');

    sb.classList.toggle('open-mobile', shouldOpen);
    if (backdrop) {
      backdrop.classList.toggle('is-open', shouldOpen);
    }
    document.body.style.overflow = shouldOpen ? 'hidden' : '';
  };

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      const sb = document.getElementById('mainSidebar');
      if (sb && sb.classList.contains('open-mobile')) {
        window.toggleMobileDrawer(false);
      }
    }
  });

  document.addEventListener('DOMContentLoaded', initSidebar);
})();
