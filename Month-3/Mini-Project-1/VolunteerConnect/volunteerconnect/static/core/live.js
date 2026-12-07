/*
 * VolunteerConnect live polling.
 *
 * Polls /api/state/ every three seconds and updates vacancy counts with
 * textContent only. It never builds DOM from server strings, so a compromised
 * API response cannot inject markup.
 */
(function () {
  "use strict";

  var bar = document.getElementById("live-bar");
  if (!bar) {
    return;
  }

  var stateUrl = bar.getAttribute("data-state-url");
  var statusEl = document.getElementById("live-status");
  var updatedEl = document.getElementById("live-updated");
  var staleEl = document.getElementById("live-stale");
  var expiredEl = document.getElementById("live-expired");
  var dotEl = document.getElementById("live-dot");

  var POLL_MS = 3000;
  var STALE_MS = 10000;
  var failures = 0;
  var lastSuccessAt = Date.now();
  var stopped = false;
  var inFlight = false;

  function setText(root, selector, value) {
    var element = root.querySelector(selector);
    if (element && value !== undefined && value !== null) {
      element.textContent = String(value);
    }
  }

  function formatTime(isoValue) {
    var date = isoValue ? new Date(isoValue) : new Date();
    if (isNaN(date.getTime())) {
      date = new Date();
    }
    return date.toLocaleTimeString([], { hour12: false });
  }

  function setStale(isStale) {
    staleEl.hidden = !isStale;
    if (isStale) {
      statusEl.textContent = "Reconnecting…";
      dotEl.className = "live-dot stale";
    }
  }

  function showExpired() {
    stopped = true;
    staleEl.hidden = true;
    expiredEl.hidden = false;
    statusEl.textContent = "Session expired";
    dotEl.className = "live-dot stale";
  }

  function updateShift(shift) {
    var nodes = document.querySelectorAll('[data-shift-id="' + Number(shift.id) + '"]');
    Array.prototype.forEach.call(nodes, function (node) {
      setText(node, '[data-live-field="approved"]', shift.approved_count);
      setText(node, '[data-live-field="pending"]', shift.pending_count);
      setText(node, '[data-live-field="vacancies"]', shift.vacancies);
    });
  }

  function applyState(data) {
    if (Array.isArray(data.shifts)) {
      data.shifts.forEach(updateShift);
    }

    if (Array.isArray(data.my_signups)) {
      data.my_signups.forEach(function (signup) {
        var badges = document.querySelectorAll('[data-signup-id="' + Number(signup.id) + '"]');
        Array.prototype.forEach.call(badges, function (badge) {
          badge.textContent = String(signup.status_display || signup.status);
          if (badge.classList && badge.classList.contains("badge")) {
            badge.className = "badge status-" + String(signup.status);
          }
        });
      });
    }

    Array.prototype.forEach.call(
      document.querySelectorAll('[data-live-count="pending"]'),
      function (element) {
        if (data.pending_count !== undefined && data.pending_count !== null) {
          element.textContent = String(data.pending_count);
        }
      }
    );

    Array.prototype.forEach.call(
      document.querySelectorAll('[data-live-count="needs_reassignment"]'),
      function (element) {
        if (
          data.needs_reassignment_count !== undefined &&
          data.needs_reassignment_count !== null
        ) {
          element.textContent = String(data.needs_reassignment_count);
        }
      }
    );
  }

  function poll() {
    if (stopped || inFlight) {
      return;
    }
    inFlight = true;

    var controller = new AbortController();
    var timeoutId = window.setTimeout(function () {
      controller.abort();
    }, 8000);

    fetch(stateUrl, {
      method: "GET",
      credentials: "same-origin",
      cache: "no-store",
      headers: { Accept: "application/json" },
      signal: controller.signal,
    })
      .then(function (response) {
        if (response.status === 401) {
          showExpired();
          return null;
        }
        if (!response.ok) {
          throw new Error("HTTP " + response.status);
        }
        return response.json();
      })
      .then(function (data) {
        if (data === null || stopped) {
          return;
        }
        failures = 0;
        lastSuccessAt = Date.now();
        expiredEl.hidden = true;
        staleEl.hidden = true;
        statusEl.textContent = "Live";
        dotEl.className = "live-dot live";
        updatedEl.textContent = "Last updated " + formatTime(data.server_time);
        applyState(data);
      })
      .catch(function () {
        failures += 1;
        if (failures >= 2 || Date.now() - lastSuccessAt > STALE_MS) {
          setStale(true);
        } else {
          statusEl.textContent = "Reconnecting…";
        }
      })
      .then(function () {
        window.clearTimeout(timeoutId);
        inFlight = false;
        if (!stopped) {
          window.setTimeout(poll, POLL_MS);
        }
      });
  }

  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && !stopped && Date.now() - lastSuccessAt > POLL_MS) {
      poll();
    }
  });

  poll();
})();
