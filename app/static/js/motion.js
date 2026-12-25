/* ==========================================================================
   QuizMaster — One UI 9.0 Motion Utilities
   ========================================================================== */

(function () {
  const prefersReduced = () =>
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  function animateCounters() {
    const counters = document.querySelectorAll('[data-countup]');
    if (!counters.length) return;

    counters.forEach((el) => {
      const raw = el.getAttribute('data-countup');
      const target = parseFloat(raw);
      if (Number.isNaN(target)) return;

      const suffix = el.getAttribute('data-suffix') || '';
      const decimals = (raw.split('.')[1] || '').length;

      if (prefersReduced()) {
        el.textContent = target.toFixed(decimals) + suffix;
        return;
      }

      const duration = 680;
      const start = performance.now();

      function tick(now) {
        const elapsed = Math.min((now - start) / duration, 1);
        // Smooth easeOutCubic
        const eased = 1 - Math.pow(1 - elapsed, 3);
        const current = target * eased;
        el.textContent = current.toFixed(decimals) + suffix;
        if (elapsed < 1) {
          requestAnimationFrame(tick);
        } else {
          el.textContent = target.toFixed(decimals) + suffix;
        }
      }

      requestAnimationFrame(tick);
    });
  }

  function animateProgressBars() {
    const bars = document.querySelectorAll('[data-progress-width]');
    if (!bars.length) return;
    requestAnimationFrame(() => {
      bars.forEach((bar) => {
        bar.style.width = bar.getAttribute('data-progress-width');
      });
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    animateCounters();
    animateProgressBars();
  });
})();
