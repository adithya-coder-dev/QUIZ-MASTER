/* ==========================================================================
   QuizMaster — One UI 9.0 Theme Controller
   ========================================================================== */

(function () {
  const STORAGE_KEY = 'qm_theme';

  function resolvePreferredTheme() {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === 'light' || saved === 'dark') {
      return saved;
    }
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) {
      return 'light';
    }
    return 'dark';
  }

  function applyTheme(theme) {
    const root = document.documentElement;
    const sun = document.getElementById('themeSun');
    const moon = document.getElementById('themeMoon');

    if (theme === 'light') {
      root.classList.remove('dark');
      root.classList.add('light');
      if (sun) sun.style.display = 'block';
      if (moon) moon.style.display = 'none';
    } else {
      root.classList.remove('light');
      root.classList.add('dark');
      if (sun) sun.style.display = 'none';
      if (moon) moon.style.display = 'block';
    }

    window.dispatchEvent(new CustomEvent('qm:themechange', { detail: { theme } }));
  }

  window.toggleDarkMode = function () {
    const isLight = document.documentElement.classList.contains('light');
    const next = isLight ? 'dark' : 'light';
    localStorage.setItem(STORAGE_KEY, next);
    applyTheme(next);
  };

  window.getOneUIChartTokens = function () {
    const styles = getComputedStyle(document.documentElement);
    const get = (name) => styles.getPropertyValue(name).trim();
    return {
      textPrimary: get('--text-primary'),
      textSecondary: get('--text-secondary'),
      divider: get('--divider'),
      accent: get('--accent-primary'),
      success: get('--success'),
      warning: get('--warning'),
      error: get('--error'),
      surface: get('--surface-primary')
    };
  };

  // Apply immediately
  applyTheme(resolvePreferredTheme());

  // Sync if system preference changes and user hasn't manually overridden
  if (window.matchMedia) {
    window.matchMedia('(prefers-color-scheme: light)').addEventListener('change', (e) => {
      if (!localStorage.getItem(STORAGE_KEY)) {
        applyTheme(e.matches ? 'light' : 'dark');
      }
    });
  }
})();
