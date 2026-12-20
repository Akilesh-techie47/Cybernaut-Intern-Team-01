/* ==========================================================================
   EventSync — Client behaviours
   Vanilla JS only (no build step, no CDN). Progressive enhancements:
   theme persistence, sidebar collapse/drawer, profile menu, password toggle,
   copy-to-clipboard, toast lifecycle, duplicate-submit lock, confirm dialog,
   and live attendance polling with explicit stale/offline states.
   ========================================================================== */
(function () {
  'use strict';

  var doc = document;
  var root = doc.documentElement;
  var THEME_KEY = 'eventsync-theme';
  var SIDEBAR_KEY = 'eventsync-sidebar-collapsed';

  function store(key, value) {
    try { window.localStorage.setItem(key, value); } catch (e) { /* storage unavailable */ }
  }

  function read(key) {
    try { return window.localStorage.getItem(key); } catch (e) { return null; }
  }

  /* ---------------- Toast notifications ---------------- */
  function dismissToast(toast) {
    if (!toast || toast.dataset.leaving === '1') return;
    toast.dataset.leaving = '1';
    toast.classList.add('is-leaving');
    window.setTimeout(function () { if (toast.parentNode) toast.parentNode.removeChild(toast); }, 200);
  }

  function bindToast(toast) {
    if (!toast || toast.dataset.bound === '1') return;
    toast.dataset.bound = '1';
    var closeBtn = toast.querySelector('[data-toast-close]');
    if (closeBtn) closeBtn.addEventListener('click', function () { dismissToast(toast); });
    if (toast.dataset.toastPersist !== 'true') {
      window.setTimeout(function () { dismissToast(toast); }, 6000);
    }
  }

  function toast(message, variant, persist) {
    var region = doc.getElementById('toast-region');
    if (!region) return;
    var tone = variant || 'info';
    var icons = { success: 'check-circle', error: 'alert-triangle', warning: 'alert-circle', info: 'info' };
    var el = doc.createElement('div');
    el.className = 'toast toast-' + tone;
    el.setAttribute('role', tone === 'error' ? 'alert' : 'status');
    el.dataset.toast = '';
    el.dataset.toastPersist = persist ? 'true' : 'false';

    var iconWrap = doc.createElement('span');
    iconWrap.className = 'toast-icon';
    iconWrap.innerHTML = '<svg class="icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="#i-' + (icons[tone] || 'info') + '"></use></svg>';
    var text = doc.createElement('p');
    text.className = 'toast-msg';
    text.textContent = message;
    var btn = doc.createElement('button');
    btn.type = 'button';
    btn.className = 'toast-close';
    btn.setAttribute('aria-label', 'Dismiss notification');
    btn.dataset.toastClose = '';
    btn.innerHTML = '<svg class="icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><use href="#i-x"></use></svg>';

    el.appendChild(iconWrap);
    el.appendChild(text);
    el.appendChild(btn);
    region.appendChild(el);
    bindToast(el);
  }

  function initToasts() {
    Array.prototype.forEach.call(doc.querySelectorAll('[data-toast]'), bindToast);
  }

  /* ---------------- Theme ---------------- */
  function applyThemeLabel(theme) {
    Array.prototype.forEach.call(doc.querySelectorAll('[data-theme-label]'), function (el) {
      el.textContent = theme === 'dark' ? 'Dark mode' : 'Light mode';
    });
    Array.prototype.forEach.call(doc.querySelectorAll('[data-theme-toggle]'), function (btn) {
      btn.setAttribute('aria-pressed', theme === 'light' ? 'true' : 'false');
      btn.setAttribute('aria-label', theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
    });
  }

  function initTheme() {
    var current = root.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
    applyThemeLabel(current);
    Array.prototype.forEach.call(doc.querySelectorAll('[data-theme-toggle]'), function (btn) {
      btn.addEventListener('click', function () {
        var next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
        root.setAttribute('data-theme', next);
        store(THEME_KEY, next);
        applyThemeLabel(next);
      });
    });
  }

  /* ---------------- Sidebar ---------------- */
  function initSidebar() {
    var collapseBtns = doc.querySelectorAll('[data-sidebar-collapse]');
    Array.prototype.forEach.call(collapseBtns, function (btn) {
      btn.addEventListener('click', function () {
        var collapsed = root.classList.toggle('nav-collapsed');
        store(SIDEBAR_KEY, collapsed ? '1' : '0');
        btn.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
      });
    });

    function openDrawer() {
      root.classList.add('nav-open');
      Array.prototype.forEach.call(doc.querySelectorAll('[data-sidebar-open]'), function (b) {
        b.setAttribute('aria-expanded', 'true');
      });
    }
    function closeDrawer() {
      root.classList.remove('nav-open');
      Array.prototype.forEach.call(doc.querySelectorAll('[data-sidebar-open]'), function (b) {
        b.setAttribute('aria-expanded', 'false');
      });
    }
    Array.prototype.forEach.call(doc.querySelectorAll('[data-sidebar-open]'), function (btn) {
      btn.addEventListener('click', openDrawer);
    });
    Array.prototype.forEach.call(doc.querySelectorAll('[data-sidebar-close], [data-sidebar-overlay]'), function (btn) {
      btn.addEventListener('click', closeDrawer);
    });
    doc.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && root.classList.contains('nav-open')) closeDrawer();
    });
  }

  /* ---------------- Profile dropdown ---------------- */
  function initDropdowns() {
    var toggles = doc.querySelectorAll('[data-dropdown-toggle]');
    function closeAll(except) {
      Array.prototype.forEach.call(toggles, function (toggle) {
        if (toggle === except) return;
        var menu = doc.getElementById(toggle.getAttribute('aria-controls'));
        toggle.setAttribute('aria-expanded', 'false');
        if (menu) menu.hidden = true;
      });
    }
    Array.prototype.forEach.call(toggles, function (toggle) {
      var menu = doc.getElementById(toggle.getAttribute('aria-controls'));
      if (!menu) return;
      toggle.addEventListener('click', function (event) {
        event.stopPropagation();
        var isOpen = !menu.hidden;
        closeAll(toggle);
        menu.hidden = isOpen;
        toggle.setAttribute('aria-expanded', isOpen ? 'false' : 'true');
      });
      menu.addEventListener('click', function (event) { event.stopPropagation(); });
    });
    doc.addEventListener('click', function () { closeAll(null); });
    doc.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') closeAll(null);
    });
  }

  /* ---------------- Password visibility ---------------- */
  function initPasswordToggles() {
    Array.prototype.forEach.call(doc.querySelectorAll('[data-password-toggle]'), function (btn) {
      var targetId = btn.getAttribute('data-password-toggle');
      var input = doc.getElementById(targetId);
      if (!input) return;
      btn.addEventListener('click', function () {
        var show = input.type === 'password';
        input.type = show ? 'text' : 'password';
        btn.setAttribute('aria-pressed', show ? 'true' : 'false');
        btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      });
    });
  }

  /* ---------------- Uppercase code inputs ---------------- */
  function initUppercaseInputs() {
    Array.prototype.forEach.call(doc.querySelectorAll('[data-uppercase]'), function (input) {
      input.addEventListener('input', function () {
        var start = input.selectionStart;
        var end = input.selectionEnd;
        input.value = input.value.toUpperCase();
        try { input.setSelectionRange(start, end); } catch (e) { /* ignore */ }
      });
    });
  }

  /* ---------------- Copy to clipboard ---------------- */
  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(function () { return true; }).catch(function () { return legacyCopy(text); });
    }
    return Promise.resolve(legacyCopy(text));
  }

  function legacyCopy(text) {
    var area = doc.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.top = '-1000px';
    area.style.opacity = '0';
    doc.body.appendChild(area);
    area.select();
    var ok = false;
    try { ok = doc.execCommand('copy'); } catch (e) { ok = false; }
    doc.body.removeChild(area);
    return ok;
  }

  function initCopy() {
    Array.prototype.forEach.call(doc.querySelectorAll('[data-copy-target]'), function (btn) {
      btn.addEventListener('click', function () {
        var target = doc.querySelector(btn.getAttribute('data-copy-target'));
        if (!target) return;
        var text = (target.textContent || '').trim();
        if (!text) return;
        var labelEl = btn.querySelector('[data-copy-label]');
        var original = labelEl ? labelEl.textContent : '';
        copyText(text).then(function (ok) {
          if (ok) {
            if (labelEl) labelEl.textContent = 'Copied';
            btn.classList.add('is-copied');
            toast('Participant code copied to clipboard.', 'success');
            window.setTimeout(function () {
              if (labelEl) labelEl.textContent = original;
              btn.classList.remove('is-copied');
            }, 1800);
          } else {
            toast('Could not copy automatically. Select the code and copy it manually.', 'warning', true);
          }
        });
      });
    });
  }

  /* ---------------- Submit loading + duplicate-submit guard ---------------- */
  function initForms() {
    Array.prototype.forEach.call(doc.querySelectorAll('form'), function (form) {
      var confirmText = form.getAttribute('data-confirm');
      if (confirmText) {
        form.addEventListener('submit', function (event) {
          if (form.dataset.confirmed === '1') { delete form.dataset.confirmed; return; }
          event.preventDefault();
          openConfirm(form, confirmText);
        });
      }
    });

    Array.prototype.forEach.call(doc.querySelectorAll('form[data-loading-form]'), function (form) {
      form.addEventListener('submit', function (event) {
        if (form.dataset.submitting === '1') { event.preventDefault(); return; }
        form.dataset.submitting = '1';
        var submitBtn = form.querySelector('[type="submit"]');
        if (submitBtn) {
          submitBtn.classList.add('is-loading');
          submitBtn.setAttribute('aria-busy', 'true');
          // Re-enable quickly if the browser aborts navigation (e.g. validation/back).
          window.setTimeout(function () {
            if (form.dataset.submitting === '1') {
              form.dataset.submitting = '0';
              submitBtn.classList.remove('is-loading');
              submitBtn.removeAttribute('aria-busy');
            }
          }, 12000);
        }
      });
    });
  }

  /* ---------------- Confirm dialog ---------------- */
  function openConfirm(form, message) {
    var dialog = doc.getElementById('confirm-dialog');
    var msgEl = dialog ? dialog.querySelector('[data-confirm-message]') : null;
    var titleEl = dialog ? dialog.querySelector('[data-confirm-title]') : null;
    var detailEl = dialog ? dialog.querySelector('[data-confirm-detail]') : null;
    var submitBtn = form.querySelector('[type="submit"]');
    var title = form.getAttribute('data-confirm-title') || 'Please confirm';

    if (!dialog || typeof dialog.showModal !== 'function') {
      if (window.confirm(message)) {
        form.dataset.confirmed = '1';
        form.submit();
      }
      return;
    }
    if (titleEl) titleEl.textContent = title;
    if (msgEl) msgEl.textContent = message;
    if (detailEl) detailEl.textContent = submitBtn ? (submitBtn.textContent || '').trim() : '';
    dialog.dataset.pendingForm = form.id || '';
    dialog._eventsyncForm = form;
    dialog.showModal();
  }

  function initConfirmDialog() {
    var dialog = doc.getElementById('confirm-dialog');
    if (!dialog) return;
    var confirmBtn = dialog.querySelector('[data-confirm-accept]');
    var cancelBtn = dialog.querySelector('[data-confirm-cancel]');
    function close() {
      dialog._eventsyncForm = null;
      if (typeof dialog.close === 'function') dialog.close();
      else dialog.removeAttribute('open');
    }
    if (cancelBtn) cancelBtn.addEventListener('click', close);
    if (confirmBtn) {
      confirmBtn.addEventListener('click', function () {
        var form = dialog._eventsyncForm;
        close();
        if (form) {
          form.dataset.confirmed = '1';
          if (typeof form.requestSubmit === 'function') form.requestSubmit();
          else form.submit();
        }
      });
    }
    dialog.addEventListener('click', function (event) {
      if (event.target === dialog) close();
    });
  }

  /* ---------------- Live attendance polling ---------------- */
  var DEFAULT_POLL_MS = 4000;

  function parseUtc(value) {
    if (!value) return null;
    var text = String(value);
    if (!/[zZ]$/.test(text) && !/[+-]\d{2}:?\d{2}$/.test(text)) text += 'Z';
    var date = new Date(text);
    return isNaN(date.getTime()) ? null : date;
  }

  function formatTime(value) {
    var date = parseUtc(value);
    if (!date) return '—';
    try {
      return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    } catch (e) {
      return date.toISOString().slice(11, 19);
    }
  }

  function setText(scope, selector, value) {
    Array.prototype.forEach.call(scope.querySelectorAll(selector), function (el) {
      el.textContent = value;
    });
  }

  function renderLatest(container, items) {
    if (!container) return;
    while (container.firstChild) container.removeChild(container.firstChild);
    if (!items || !items.length) {
      var empty = doc.createElement('div');
      empty.className = 'recent-empty';
      empty.textContent = 'No check-ins yet. Accepted check-ins will appear here automatically.';
      container.appendChild(empty);
      return;
    }
    items.forEach(function (item, idx) {
      var row = doc.createElement('div');
      row.className = 'recent-item recent-new';

      var index = doc.createElement('span');
      index.className = 'recent-index';
      index.textContent = String(idx + 1).padStart(2, '0');

      var name = doc.createElement('span');
      name.className = 'recent-name';
      name.textContent = item.display_name || 'Unknown participant';

      var meta = doc.createElement('span');
      meta.className = 'recent-meta';
      meta.textContent = formatTime(item.checked_in_at);

      row.appendChild(index);
      row.appendChild(name);
      row.appendChild(meta);
      container.appendChild(row);
    });
  }

  function initLiveSummary(rootEl) {
    var sessionId = rootEl.getAttribute('data-session-id');
    if (!sessionId) return;
    var endpoint = rootEl.getAttribute('data-endpoint') || '/api/sessions/' + encodeURIComponent(sessionId) + '/summary';
    var interval = parseInt(rootEl.getAttribute('data-interval'), 10);
    if (!interval || interval < 2000) interval = DEFAULT_POLL_MS;

    var pill = rootEl.querySelector('[data-live-status]');
    var statusText = rootEl.querySelector('[data-live-status-text]');
    var updatedEl = rootEl.querySelector('[data-live-updated]');
    var banner = rootEl.querySelector('[data-live-banner]');
    var latestEl = rootEl.querySelector('[data-live-latest]');
    var fullEl = rootEl.querySelector('[data-live-full]');
    var progressEl = rootEl.querySelector('[data-live-progress]');
    var ringValue = rootEl.querySelector('[data-live-ring-value]');
    var ringPct = rootEl.querySelector('[data-live-pct]');

    var timer = null;
    var inFlight = false;
    var failures = 0;
    var stopped = false;
    var lastSuccess = null;

    function setPill(state, label) {
      if (!pill) return;
      pill.classList.remove('is-live', 'is-stale', 'is-offline');
      pill.classList.add(state);
      if (statusText) statusText.textContent = label;
    }

    function schedule() {
      if (stopped || doc.hidden) return;
      window.clearTimeout(timer);
      timer = window.setTimeout(poll, interval);
    }

    function applySummary(data) {
      var checkedIn = Number(data.checked_in) || 0;
      var capacity = Number(data.capacity) || 0;
      var remaining = data.remaining !== undefined ? Number(data.remaining) : Math.max(0, capacity - checkedIn);
      var pct = capacity > 0 ? Math.min(100, Math.round((checkedIn / capacity) * 100)) : 0;

      setText(rootEl, '[data-live-count]', String(checkedIn));
      setText(rootEl, '[data-live-remaining]', String(remaining));
      setText(rootEl, '[data-live-capacity]', String(capacity));
      setText(rootEl, '[data-live-pct]', pct + '%');
      if (progressEl) progressEl.style.width = pct + '%';
      if (ringValue) {
        var circ = parseFloat(ringValue.getAttribute('data-circ') || '0');
        if (circ > 0) ringValue.setAttribute('stroke-dashoffset', String(circ * (1 - pct / 100)));
      }
      if (fullEl) fullEl.hidden = checkedIn < capacity;
      renderLatest(latestEl, data.latest_checkins || []);
      lastSuccess = new Date();
      if (updatedEl) {
        updatedEl.textContent = formatTime(data.last_updated || new Date().toISOString()) + ' (local)';
      }
    }

    function handleFailure(status) {
      failures += 1;
      rootEl.classList.add('is-stale-data');
      if (banner) {
        banner.hidden = false;
        var textEl = banner.querySelector('[data-live-banner-text]');
        if (textEl) {
          if (status === 403 || status === 401) {
            textEl.textContent = 'Live updates unavailable — your session is not authorised for this summary. Showing the last known counts.';
          } else if (status === 404) {
            textEl.textContent = 'Live updates unavailable — this session could not be found. Showing the last known counts.';
          } else {
            textEl.textContent = 'Connection interrupted — retrying. Counts shown may be stale until the next successful refresh.';
          }
        }
      }
      if (status === 403 || status === 401 || status === 404) {
        setPill('is-offline', 'Unavailable');
        stopped = true; // permission/resource errors will not fix themselves; do not hammer the server.
        return;
      }
      if (failures >= 2) setPill('is-offline', 'Offline — retrying');
      else setPill('is-stale', 'Stale — retrying');
    }

    function poll() {
      if (stopped || inFlight) return;
      inFlight = true;
      fetch(endpoint, {
        method: 'GET',
        credentials: 'same-origin',
        headers: { 'Accept': 'application/json', 'X-Requested-With': 'fetch' },
        cache: 'no-store'
      }).then(function (response) {
        if (!response.ok) {
          handleFailure(response.status);
          return null;
        }
        return response.json().then(function (data) {
          failures = 0;
          stopped = false;
          rootEl.classList.remove('is-stale-data');
          if (banner) banner.hidden = true;
          applySummary(data);
          setPill('is-live', 'Live');
        });
      }).catch(function () {
        handleFailure(0);
      }).then(function () {
        inFlight = false;
        schedule();
      });
    }

    // Pause polling while the tab is hidden; resume immediately when visible.
    doc.addEventListener('visibilitychange', function () {
      if (doc.hidden) {
        window.clearTimeout(timer);
      } else if (!stopped) {
        poll();
      }
    });

    poll();
  }

  function initLiveSummaries() {
    Array.prototype.forEach.call(doc.querySelectorAll('[data-live-summary]'), initLiveSummary);
  }

  /* ---------------- Boot ---------------- */
  function boot() {
    initTheme();
    initSidebar();
    initDropdowns();
    initPasswordToggles();
    initUppercaseInputs();
    initCopy();
    initForms();
    initConfirmDialog();
    initToasts();
    initLiveSummaries();
  }

  window.EventSync = { toast: toast, dismissToast: dismissToast };

  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
