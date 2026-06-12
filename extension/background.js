/* Sentinel Observer — MV3 service worker.
 *
 * MV3 workers are EPHEMERAL: Chrome kills them after ~30s of idle and all
 * in-memory state dies with them. So:
 *   - every piece of state lives in chrome.storage.session
 *   - all periodic work runs off chrome.alarms (survives suspension)
 *   - state mutations go through a promise queue to avoid read-modify-write races
 */

const API = "http://127.0.0.1:8765/api";
const SCHEMA = "2.0";
const DEVICE = "desktop_01";

const FLUSH_LIMIT = 30;          // flush early if the buffer grows past this
const BUFFER_CAP = 600;          // drop oldest beyond this (backend offline)
const DWELL_TICK_MS = 5 * 60_000; // presence heartbeat for long single-tab dwells
const RAPID_SWITCHES = 6;         // switches within RAPID_WINDOW_MS → rapid_switching
const RAPID_WINDOW_MS = 90_000;
const RAPID_COOLDOWN_MS = 120_000;

const DEFAULT_STATE = {
  buffer: [],
  focus: null, // { tabId, url, title, since, lastDwellTick }
  switchTimes: [],
  lastRapidAt: 0,
  shownInterventionIds: [],
};

/* ---------- state plumbing ---------- */

let stateChain = Promise.resolve();

function withState(fn) {
  stateChain = stateChain
    .then(async () => {
      const got = await chrome.storage.session.get("st");
      const st = Object.assign({}, DEFAULT_STATE, got.st || {});
      await fn(st);
      await chrome.storage.session.set({ st });
    })
    .catch((e) => console.warn("Sentinel state error", e));
  return stateChain;
}

function makeEvent(eventType, { url = "", title = "", durationMs = 0, payload = {} } = {}) {
  return {
    event_id: `evt_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
    schema_version: SCHEMA,
    ts: Math.floor(Date.now() / 1000),
    device_id: DEVICE,
    event_type: eventType,
    url,
    title,
    duration_ms: Math.max(0, Math.round(durationMs)),
    payload,
  };
}

function pushEvent(st, event) {
  st.buffer.push(event);
  if (st.buffer.length > BUFFER_CAP) st.buffer = st.buffer.slice(-BUFFER_CAP);
}

/* ---------- focus bookkeeping ---------- */

function closeFocus(st, now) {
  if (!st.focus) return;
  const dwell = now - st.focus.since;
  if (dwell > 400) {
    pushEvent(
      st,
      makeEvent("tab_blur", { url: st.focus.url, title: st.focus.title, durationMs: dwell })
    );
  }
  st.focus = null;
}

function openFocus(st, tab, now) {
  st.focus = {
    tabId: tab.id,
    url: tab.url || "",
    title: tab.title || "",
    since: now,
    lastDwellTick: now,
  };
  pushEvent(st, makeEvent("tab_focus", { url: tab.url || "", title: tab.title || "" }));
}

/* ---------- listeners ---------- */

chrome.tabs.onActivated.addListener(({ tabId }) => {
  withState(async (st) => {
    const now = Date.now();
    closeFocus(st, now);
    const tab = await chrome.tabs.get(tabId).catch(() => null);
    if (tab) openFocus(st, tab, now);

    st.switchTimes = st.switchTimes.filter((t) => now - t < RAPID_WINDOW_MS);
    st.switchTimes.push(now);
    if (
      st.switchTimes.length >= RAPID_SWITCHES &&
      now - st.lastRapidAt > RAPID_COOLDOWN_MS
    ) {
      st.lastRapidAt = now;
      pushEvent(
        st,
        makeEvent("rapid_switching", {
          url: tab?.url || "",
          title: tab?.title || "",
          payload: { switches_in_window: st.switchTimes.length },
        })
      );
    }
  });
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (!tab.active) return;
  if (!changeInfo.url && !changeInfo.title) return;
  withState(async (st) => {
    if (st.focus && st.focus.tabId === tabId) {
      if (changeInfo.url) st.focus.url = changeInfo.url;
      if (changeInfo.title) st.focus.title = changeInfo.title;
    }
  });
});

function onNavigation(details) {
  if (details.frameId !== 0) return;
  withState(async (st) => {
    const tab = await chrome.tabs.get(details.tabId).catch(() => null);
    if (!tab || !tab.active) return;
    pushEvent(
      st,
      makeEvent("navigation", {
        url: details.url || tab.url || "",
        title: tab.title || "",
        payload: { transition: details.transitionType || "history" },
      })
    );
  });
}
chrome.webNavigation.onCommitted.addListener(onNavigation);
chrome.webNavigation.onHistoryStateUpdated.addListener(onNavigation);

chrome.windows.onFocusChanged.addListener((windowId) => {
  withState(async (st) => {
    const now = Date.now();
    if (windowId === chrome.windows.WINDOW_ID_NONE) {
      closeFocus(st, now);
      pushEvent(st, makeEvent("app_switch", { payload: { direction: "away_from_chrome" } }));
      return;
    }
    const [tab] = await chrome.tabs.query({ active: true, windowId }).catch(() => []);
    if (tab && (!st.focus || st.focus.tabId !== tab.id)) {
      closeFocus(st, now);
      openFocus(st, tab, now);
    }
  });
});

chrome.idle.setDetectionInterval(300);
chrome.idle.onStateChanged.addListener((idleState) => {
  withState(async (st) => {
    const now = Date.now();
    if (idleState === "idle" || idleState === "locked") {
      closeFocus(st, now);
      pushEvent(st, makeEvent("idle_break", { payload: { idle_state: idleState } }));
    } else if (idleState === "active") {
      pushEvent(st, makeEvent("focus_recovery"));
      const [tab] = await chrome.tabs
        .query({ active: true, lastFocusedWindow: true })
        .catch(() => []);
      if (tab) openFocus(st, tab, now);
    }
  });
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.type === "SENTINEL_SCROLL_BURST") {
    withState(async (st) => {
      pushEvent(
        st,
        makeEvent("scrolling_burst", {
          url: msg.url || "",
          title: msg.title || "",
          payload: { burst_count: msg.burstCount || 0 },
        })
      );
    });
  } else if (msg?.type === "SENTINEL_YT_WATCH") {
    withState(async (st) => {
      pushEvent(
        st,
        makeEvent("youtube_watch", {
          url: msg.url || "",
          title: msg.title || "",
          payload: { video_id: msg.videoId || "", is_shorts: !!msg.isShorts },
        })
      );
    });
  } else if (msg?.type === "SENTINEL_IV_RESPONSE") {
    fetch(`${API}/interventions/${msg.id}/respond`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: msg.action }),
    }).catch(() => {});
  }
  sendResponse({ ok: true });
  return false;
});

/* ---------- periodic work (alarms survive worker suspension) ---------- */

chrome.runtime.onInstalled.addListener(setupAlarm);
chrome.runtime.onStartup.addListener(setupAlarm);

function setupAlarm() {
  chrome.alarms.create("sentinel-tick", { periodInMinutes: 0.5 });
}

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name !== "sentinel-tick") return;
  withState(async (st) => {
    await dwellTick(st);
    await flush(st);
    await pollInterventions(st);
  });
});

async function dwellTick(st) {
  // Long single-tab dwells (a 40-minute video) emit no tab events at all;
  // without a heartbeat the backend would think the session ended.
  const now = Date.now();
  if (!st.focus) return;
  if (now - st.focus.lastDwellTick < DWELL_TICK_MS) return;
  const chunk = now - st.focus.lastDwellTick;
  st.focus.lastDwellTick = now;
  pushEvent(
    st,
    makeEvent("dwell_tick", { url: st.focus.url, title: st.focus.title, durationMs: chunk })
  );
}

async function flush(st) {
  if (!st.buffer.length) return;
  const batch = st.buffer.slice(0, 100);
  try {
    const resp = await fetch(`${API}/events/batch`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ events: batch }),
    });
    if (resp.ok) st.buffer = st.buffer.slice(batch.length);
  } catch (_e) {
    /* backend offline — keep buffering, BUFFER_CAP bounds memory */
  }
}

async function pollInterventions(st) {
  let pending = [];
  try {
    pending = await (await fetch(`${API}/interventions/pending`)).json();
  } catch (_e) {
    chrome.action.setBadgeText({ text: "" });
    return;
  }
  chrome.action.setBadgeBackgroundColor({ color: "#3e7c8a" });
  chrome.action.setBadgeText({ text: pending.length ? String(pending.length) : "" });
  if (!pending.length) return;

  const next = pending.find((p) => !st.shownInterventionIds.includes(p.id));
  if (!next) return;

  const [tab] = await chrome.tabs
    .query({ active: true, lastFocusedWindow: true })
    .catch(() => []);
  if (!tab?.id || !/^https?:/.test(tab.url || "")) return;

  try {
    await chrome.tabs.sendMessage(tab.id, { type: "SENTINEL_SHOW_INTERVENTION", intervention: next });
  } catch (_e) {
    return; // content script not present on this page; retry next tick
  }

  st.shownInterventionIds = [...st.shownInterventionIds, next.id].slice(-50);
  fetch(`${API}/interventions/${next.id}/respond`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "delivered" }),
  }).catch(() => {});
}

/* Flush early when the buffer is hot, without waiting for the alarm. */
setInterval(() => {
  withState(async (st) => {
    if (st.buffer.length >= FLUSH_LIMIT) await flush(st);
  });
}, 10_000);
/* NOTE: this setInterval is a best-effort optimization while the worker
 * happens to be alive; the alarm above is the guaranteed path. */
