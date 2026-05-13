const BACKEND = "http://127.0.0.1:8765/events/ingest";
const BACKEND_PENDING = "http://127.0.0.1:8765/interventions/pending";
const DEVICE_ID = "desktop_01";
const SCHEMA_VERSION = "0.1.0";

let lastActiveTabId = null;
let lastFocusTs = Date.now();
let switchWindow = [];
let lastShownInterventionId = null;

function eventId(prefix = "evt") {
  return `${prefix}_${Date.now()}_${Math.floor(Math.random() * 100000)}`;
}

async function postEvent(event) {
  try {
    await fetch(BACKEND, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(event),
    });
  } catch (_e) {
    // Keep silent in MVP. Extension should remain resilient offline.
  }
}

function buildEvent(eventType, partial = {}) {
  return {
    event_id: eventId(),
    schema_version: SCHEMA_VERSION,
    timestamp: Math.floor(Date.now() / 1000),
    device_id: DEVICE_ID,
    event_type: eventType,
    app: "chrome",
    url: partial.url || "",
    tab_title: partial.tab_title || "",
    duration_ms: partial.duration_ms || 0,
    payload: partial.payload || {},
  };
}

chrome.tabs.onActivated.addListener(async ({ tabId }) => {
  const now = Date.now();
  if (lastActiveTabId !== null) {
    const prev = await chrome.tabs.get(lastActiveTabId).catch(() => null);
    if (prev) {
      await postEvent(
        buildEvent("tab_blur", {
          url: prev.url || "",
          tab_title: prev.title || "",
          duration_ms: now - lastFocusTs,
        })
      );
    }
  }

  const current = await chrome.tabs.get(tabId).catch(() => null);
  if (current) {
    await postEvent(
      buildEvent("tab_focus", {
        url: current.url || "",
        tab_title: current.title || "",
      })
    );
  }

  lastActiveTabId = tabId;
  lastFocusTs = now;

  switchWindow.push(now);
  switchWindow = switchWindow.filter((ts) => now - ts < 120000);
  if (switchWindow.length >= 7 && current) {
    await postEvent(
      buildEvent("rapid_switching", {
        url: current.url || "",
        tab_title: current.title || "",
        payload: { switches_last_2m: switchWindow.length },
      })
    );
  }
});

chrome.webNavigation.onCommitted.addListener(async (details) => {
  if (details.frameId !== 0) return;
  const tab = await chrome.tabs.get(details.tabId).catch(() => null);
  if (!tab) return;

  const payload = {};
  if ((tab.url || "").includes("youtube.com/watch")) {
    payload.is_youtube_watch = true;
  }
  await postEvent(
    buildEvent("navigation", {
      url: tab.url || "",
      tab_title: tab.title || "",
      payload,
    })
  );
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === "SENTINEL_SCROLLING_BURST") {
    postEvent(
      buildEvent("scrolling_burst", {
        url: message.url || "",
        tab_title: message.title || "",
        payload: { burst_count: message.burstCount || 0 },
      })
    );
  }
  if (message?.type === "SENTINEL_YOUTUBE_CONTEXT") {
    postEvent(
      buildEvent("youtube_watch", {
        url: message.url || "",
        tab_title: message.title || "",
        payload: {
          video_id: message.videoId || "",
          recommendation_depth: message.recommendationDepth || 0,
        },
      })
    );
  }
  sendResponse({ ok: true });
  return true;
});

async function pollInterventions() {
  try {
    const resp = await fetch(BACKEND_PENDING);
    const pending = await resp.json();
    const count = Array.isArray(pending) ? pending.length : 0;
    chrome.action.setBadgeBackgroundColor({ color: "#2f6f7e" });
    chrome.action.setBadgeText({ text: count > 0 ? String(count) : "" });

    if (!count) return;
    const latest = pending[0];
    if (!latest || latest.id === lastShownInterventionId) return;
    lastShownInterventionId = latest.id;

    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab?.id) return;
    chrome.tabs.sendMessage(tab.id, {
      type: "SENTINEL_INTERVENTION_TOAST",
      intervention: latest,
    });
  } catch (_e) {
    chrome.action.setBadgeText({ text: "" });
  }
}

setInterval(pollInterventions, 15000);
pollInterventions();
