/* Sentinel dashboard. Plain JS, no build step — inspectability is a feature. */

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

async function api(path, opts = {}) {
  const resp = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!resp.ok) {
    let detail = resp.statusText;
    try { detail = (await resp.json()).detail || detail; } catch (_) {}
    throw new Error(detail);
  }
  return resp.json();
}

function flash(text) {
  const el = document.createElement("div");
  el.className = "status-flash";
  el.textContent = text;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 2600);
}

function fmtTime(ts) {
  return new Date(ts * 1000).toLocaleString([], {
    month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

/* ---------- navigation ---------- */

const loaders = {
  now: loadNow,
  timeline: loadTimeline,
  triggers: loadTriggers,
  playbook: loadPlaybook,
  reflect: loadReflections,
  setbacks: loadLapses,
  companion: () => {},
};

$$("#nav button").forEach((btn) => {
  btn.addEventListener("click", () => {
    $$("#nav button").forEach((b) => b.classList.toggle("active", b === btn));
    $$(".view").forEach((v) => v.classList.add("hidden"));
    $(`#view-${btn.dataset.view}`).classList.remove("hidden");
    loaders[btn.dataset.view]();
  });
});

/* ---------- NOW ---------- */

const STATE_TONE = {
  focused: "calm", stabilized: "calm", recovering: "calm", no_data: "calm",
  tired: "mid", drifting: "mid", novelty_seeking: "mid",
  dopamine_seeking: "hot", compulsive: "hot",
};

async function loadNow() {
  try {
    const [state, series, stats, recent] = await Promise.all([
      api("/api/state/current"),
      api("/api/state/series?hours=12"),
      api("/api/stats/today"),
      api("/api/interventions/recent?hours=48"),
    ]);
    renderState(state);
    renderSparkline(series);
    renderStats(stats);
    renderRecentInterventions(recent);
  } catch (e) {
    $("#state-pill").textContent = "backend unreachable";
  }
}

function renderState(s) {
  const pill = $("#state-pill");
  pill.textContent = s.state.replaceAll("_", " ");
  pill.className = `state-pill ${STATE_TONE[s.state] || "mid"}`;
  $("#state-rule").textContent = s.evidence?.rule ? `rule: ${s.evidence.rule}` : "";
  $("#risk-num").textContent = (s.risk ?? 0).toFixed(2);
  $("#momentum-num").textContent = (s.momentum ?? 0).toFixed(2);
  $("#trajectory-word").textContent = s.trajectory || "–";
  $("#confidence-note").textContent =
    s.confidence ? `confidence ${(s.confidence * 100).toFixed(0)}%` : "no analysis yet";

  const contrib = s.evidence?.risk_contributions || {};
  const top = Object.entries(contrib).sort((a, b) => b[1] - a[1]).slice(0, 5);
  $("#evidence-list").innerHTML = top
    .map(
      ([name, v]) => `
      <div class="factor">
        <span class="name">${name.replaceAll("_", " ")}</span>
        <div class="bar" style="width:${Math.max(2, v * 320)}px"></div>
        <span class="muted small">${v.toFixed(2)}</span>
      </div>`
    )
    .join("") || `<div class="muted small">No signals yet — browse with the extension installed.</div>`;
}

function renderSparkline(series) {
  const svg = $("#sparkline");
  if (!series.length) { svg.innerHTML = ""; return; }
  const w = 600, h = 90, pad = 4;
  const t0 = series[0].ts, t1 = series[series.length - 1].ts || t0 + 1;
  const x = (ts) => pad + ((ts - t0) / Math.max(1, t1 - t0)) * (w - 2 * pad);
  const y = (r) => h - pad - r * (h - 2 * pad);
  const line = series.map((p, i) => `${i ? "L" : "M"}${x(p.ts).toFixed(1)},${y(p.risk).toFixed(1)}`).join(" ");
  const area = `${line} L${x(t1).toFixed(1)},${h - pad} L${x(t0).toFixed(1)},${h - pad} Z`;
  svg.innerHTML = `
    <path d="${area}" fill="#3e7c8a" opacity="0.12"></path>
    <path d="${line}" fill="none" stroke="#3e7c8a" stroke-width="2"></path>
    <line x1="0" y1="${y(0.6)}" x2="${w}" y2="${y(0.6)}" stroke="#a85d4b" stroke-dasharray="4 5" opacity="0.5"></line>`;
}

function renderStats(s) {
  const rows = [
    ["Active browsing", `${s.active_minutes} min`],
    ...s.top_hosts.slice(0, 5).map((h) => [`· ${h.host}`, `${h.minutes} min`]),
    ["Check-ins from Sentinel", `${s.interventions.shown} (${s.interventions.accepted} taken in)`],
    ["Your check-ins", `${s.checkins_today}`],
  ];
  if (s.days_steady !== null) rows.push(["Days steady", `${s.days_steady}`]);
  $("#today-stats").innerHTML = rows
    .map(([k, v]) => `<div class="stat"><span>${k}</span><strong>${v}</strong></div>`)
    .join("");
}

function renderRecentInterventions(list) {
  $("#recent-interventions").innerHTML =
    list.slice(0, 8).map((iv) => `
      <div class="item">
        <span class="muted small">${fmtTime(iv.created_at)} · ${iv.kind.replaceAll("_", " ")} · ${iv.status}</span><br/>
        ${iv.message}
      </div>`).join("") ||
    `<div class="muted small">None yet. Sentinel only speaks when the pattern asks for it.</div>`;
}

$("#snooze-btn").addEventListener("click", async () => {
  await api("/api/interventions/snooze", { method: "POST", body: JSON.stringify({ minutes: 60 }) });
  flash("Sentinel will stay quiet for an hour.");
});

/* ---------- TIMELINE ---------- */

let timelineFilter = "all";
let timelineCache = [];

$$("#timeline-filters .chip").forEach((chip) =>
  chip.addEventListener("click", () => {
    timelineFilter = chip.dataset.filter;
    $$("#timeline-filters .chip").forEach((c) => c.classList.toggle("active", c === chip));
    renderTimeline();
  })
);

async function loadTimeline() {
  timelineCache = await api("/api/timeline?hours=24&limit=300");
  renderTimeline();
}

const ANNOTATION_LABELS = ["trigger", "escalation", "turning_point", "accidental", "safe"];

function renderTimeline() {
  const items = timelineCache.filter((i) => {
    if (timelineFilter === "all") return true;
    if (timelineFilter === "event") return i.kind === "event";
    return i.kind !== "event"; // "moments"
  });
  $("#timeline-list").innerHTML = items.map(timelineRow).join("") ||
    `<div class="muted">Nothing in the last 24 hours.</div>`;

  $$(".annotate-toggle").forEach((btn) =>
    btn.addEventListener("click", () => btn.nextElementSibling.classList.toggle("hidden"))
  );
  $$(".annotate button.save").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const wrap = btn.closest(".annotate");
      try {
        await api("/api/annotations", {
          method: "POST",
          body: JSON.stringify({
            event_id: wrap.dataset.eventId,
            label: wrap.querySelector("select").value,
            note: wrap.querySelector("input").value,
          }),
        });
        flash("Noted. Trigger map updated.");
        wrap.classList.add("hidden");
      } catch (e) { flash(`Could not save: ${e.message}`); }
    })
  );
}

function timelineRow(i) {
  const time = `<span class="t-time">${fmtTime(i.ts)}</span>`;
  if (i.kind === "event") {
    const what = i.title || i.host || i.url || "";
    return `<div class="t-item k-event">${time}<span class="t-kind">${i.event_type}</span>
      <div class="t-body">${escapeHtml(what.slice(0, 110))}
        <div><button class="annotate-toggle">annotate</button>
        <div class="annotate hidden" data-event-id="${i.event_id}">
          <select>${ANNOTATION_LABELS.map((l) => `<option>${l}</option>`).join("")}</select>
          <input placeholder="what was happening?"/>
          <button class="save">save</button>
        </div></div>
      </div></div>`;
  }
  if (i.kind === "state_change")
    return `<div class="t-item k-state_change">${time}<span class="t-kind">state</span>
      <div class="t-body">→ <strong>${i.state.replaceAll("_", " ")}</strong>
      <span class="muted small">risk ${i.risk.toFixed(2)} · ${i.trajectory} · ${i.rule}</span></div></div>`;
  if (i.kind === "intervention")
    return `<div class="t-item k-intervention">${time}<span class="t-kind">sentinel</span>
      <div class="t-body">${escapeHtml(i.message)} <span class="muted small">(${i.status})</span></div></div>`;
  if (i.kind === "lapse")
    return `<div class="t-item k-lapse">${time}<span class="t-kind">setback</span>
      <div class="t-body">${escapeHtml(i.note || "Setback logged.")}</div></div>`;
  if (i.kind === "reflection")
    return `<div class="t-item k-reflection">${time}<span class="t-kind">${i.reflection_kind}</span>
      <div class="t-body">${i.mood !== null && i.mood !== undefined ? `mood ${i.mood > 0 ? "+" : ""}${i.mood} · ` : ""}${escapeHtml((i.body || "").slice(0, 160))} ${(i.tags || []).join(", ")}</div></div>`;
  return "";
}

/* ---------- TRIGGERS ---------- */

async function loadTriggers() {
  const rows = await api("/api/triggers");
  $("#trigger-list").innerHTML = rows.map((t) => `
    <div class="trig">
      <span class="key">${escapeHtml(t.key)}</span>
      <div class="bar" style="width:${Math.max(3, t.score * 300)}px"></div>
      <span>${t.score.toFixed(2)}</span>
      <span class="n">n=${t.sample_size}</span>
    </div>`).join("") ||
    `<div class="muted">Nothing learned yet. Annotate timeline events or log honest setbacks and this map builds itself.</div>`;
}

/* ---------- PLAYBOOK ---------- */

async function loadPlaybook() {
  const rules = await api("/api/playbook");
  $("#playbook-list").innerHTML = rules.map((r) => `
    <div class="item">
      <strong>${escapeHtml(r.name)}</strong>
      <span class="muted small">· used ${r.times_used}x</span><br/>
      <span class="muted">If</span> ${escapeHtml(r.when_text)} <span class="muted">then</span> ${escapeHtml(r.then_text)}<br/>
      <button class="ghost pb-toggle" data-id="${r.id}" data-enabled="${r.enabled}">${r.enabled ? "disable" : "enable"}</button>
      <button class="ghost pb-del" data-id="${r.id}">delete</button>
    </div>`).join("") ||
    `<div class="muted">No plans yet. The best time to write one is now, while nothing is pulling at you.</div>`;

  $$(".pb-toggle").forEach((b) => b.addEventListener("click", async () => {
    await api(`/api/playbook/${b.dataset.id}`, {
      method: "PATCH", body: JSON.stringify({ enabled: b.dataset.enabled !== "true" }),
    });
    loadPlaybook();
  }));
  $$(".pb-del").forEach((b) => b.addEventListener("click", async () => {
    await api(`/api/playbook/${b.dataset.id}`, { method: "DELETE" });
    loadPlaybook();
  }));
}

$("#pb-add").addEventListener("click", async () => {
  const name = $("#pb-name").value.trim();
  if (!name) return flash("Give the plan a name.");
  await api("/api/playbook", {
    method: "POST",
    body: JSON.stringify({
      name, when_text: $("#pb-when").value.trim(), then_text: $("#pb-then").value.trim(),
    }),
  });
  $("#pb-name").value = $("#pb-when").value = $("#pb-then").value = "";
  flash("Plan saved.");
  loadPlaybook();
});

/* ---------- REFLECT ---------- */

let selectedMood = null;

$$("#mood-row button").forEach((b) =>
  b.addEventListener("click", () => {
    selectedMood = parseInt(b.dataset.mood, 10);
    $$("#mood-row button").forEach((x) => x.classList.toggle("active", x === b));
  })
);
$$("#halt-row .chip").forEach((c) =>
  c.addEventListener("click", () => c.classList.toggle("active"))
);

$("#checkin-send").addEventListener("click", async () => {
  if (selectedMood === null) return flash("Pick a mood first.");
  const tags = $$("#halt-row .chip.active").map((c) => c.dataset.tag);
  await api("/api/reflections", {
    method: "POST",
    body: JSON.stringify({ kind: "checkin", mood: selectedMood, tags }),
  });
  $("#checkin-done").textContent = "Thanks — the engine reads mood as a first-class signal.";
  selectedMood = null;
  $$("#mood-row button, #halt-row .chip").forEach((x) => x.classList.remove("active"));
  loadReflections();
});

$("#journal-send").addEventListener("click", async () => {
  const body = $("#journal-body").value.trim();
  if (!body) return;
  await api("/api/reflections", { method: "POST", body: JSON.stringify({ kind: "journal", body }) });
  $("#journal-body").value = "";
  flash("Saved.");
  loadReflections();
});

async function loadReflections() {
  const rows = await api("/api/reflections?limit=20");
  $("#reflection-list").innerHTML = rows.map((r) => `
    <div class="item">
      <span class="muted small">${fmtTime(r.ts)} · ${r.kind}${r.mood !== null ? ` · mood ${r.mood > 0 ? "+" : ""}${r.mood}` : ""}</span><br/>
      ${escapeHtml(r.body || (r.tags || []).join(", "))}
    </div>`).join("") || `<div class="muted">Nothing yet.</div>`;
}

/* ---------- SETBACKS ---------- */

let currentLapseId = null;

$("#lapse-declare").addEventListener("click", async () => {
  if (!confirm("Log a setback? Sentinel will rebuild the chain that led here — for understanding, not judgment.")) return;
  const res = await api("/api/lapses", {
    method: "POST", body: JSON.stringify({ note: $("#lapse-note").value.trim() }),
  });
  $("#lapse-note").value = "";
  flash("Logged. The next stretch starts clean.");
  await loadLapses();
  openChain(res.id);
});

async function loadLapses() {
  const rows = await api("/api/lapses");
  $("#lapse-list").innerHTML = rows.map((l) => `
    <div class="item">
      <span class="muted small">${fmtTime(l.ts)}</span>
      ${escapeHtml(l.note || "")}
      <button class="ghost open-chain" data-id="${l.id}">replay chain${l.has_debrief ? " · debrief saved" : ""}</button>
    </div>`).join("") || `<div class="muted">No setbacks logged.</div>`;
  $$(".open-chain").forEach((b) => b.addEventListener("click", () => openChain(b.dataset.id)));
}

async function openChain(lapseId) {
  currentLapseId = lapseId;
  const data = await api(`/api/lapses/${lapseId}/chain`);
  $("#chain-card").classList.remove("hidden");
  const debriefEl = $("#chain-debrief-text");
  if (data.lapse.debrief) {
    debriefEl.textContent = data.lapse.debrief;
    debriefEl.classList.remove("hidden");
  } else {
    debriefEl.classList.add("hidden");
  }
  $("#chain-list").innerHTML = data.chain.map((e) => `
    <div class="t-item k-event">
      <span class="t-time">${fmtTime(e.ts)}</span>
      <span class="t-kind">${e.event_type}</span>
      <div class="t-body">${escapeHtml((e.title || e.host || "").slice(0, 110))}
        ${e.annotation ? `<span class="muted small">· marked: ${e.annotation.label}</span>` : `
        <div><button class="annotate-toggle">mark this moment</button>
        <div class="annotate hidden" data-event-id="${e.event_id}">
          <select>${ANNOTATION_LABELS.map((l) => `<option>${l}</option>`).join("")}</select>
          <input placeholder="what turned here?"/>
          <button class="save">save</button>
        </div></div>`}
      </div>
    </div>`).join("") || `<div class="muted">No events recorded in the chain window.</div>`;

  $$("#chain-list .annotate-toggle").forEach((btn) =>
    btn.addEventListener("click", () => btn.nextElementSibling.classList.toggle("hidden"))
  );
  $$("#chain-list .annotate button.save").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const wrap = btn.closest(".annotate");
      await api("/api/annotations", {
        method: "POST",
        body: JSON.stringify({
          event_id: wrap.dataset.eventId,
          label: wrap.querySelector("select").value,
          note: wrap.querySelector("input").value,
        }),
      });
      flash("Marked. This is exactly how Sentinel learns your map.");
      openChain(currentLapseId);
    })
  );
}

$("#chain-debrief").addEventListener("click", async () => {
  if (!currentLapseId) return;
  $("#chain-debrief").disabled = true;
  try {
    const res = await api(`/api/companion/debrief/${currentLapseId}`, { method: "POST" });
    const el = $("#chain-debrief-text");
    el.textContent = res.debrief;
    el.classList.remove("hidden");
  } catch (e) {
    flash(e.message);
  } finally {
    $("#chain-debrief").disabled = false;
  }
});

/* ---------- COMPANION ---------- */

const chatHistory = [];

async function sendChat() {
  const text = $("#chat-text").value.trim();
  if (!text) return;
  $("#chat-text").value = "";
  chatHistory.push({ role: "user", content: text });
  appendChat("user", text);
  const pending = appendChat("assistant pending", "…");
  try {
    const res = await api("/api/companion/chat", {
      method: "POST",
      body: JSON.stringify({ messages: chatHistory, include_context: true }),
    });
    chatHistory.push({ role: "assistant", content: res.reply });
    pending.classList.remove("pending");
    pending.textContent = res.reply;
  } catch (e) {
    pending.textContent = e.message;
  }
  $("#chat-log").scrollTop = $("#chat-log").scrollHeight;
}

function appendChat(cls, text) {
  const el = document.createElement("div");
  el.className = `chat-msg ${cls}`;
  el.textContent = text;
  $("#chat-log").appendChild(el);
  $("#chat-log").scrollTop = $("#chat-log").scrollHeight;
  return el;
}

$("#chat-send").addEventListener("click", sendChat);
$("#chat-text").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); }
});

/* ---------- misc ---------- */

function escapeHtml(s) {
  return (s || "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

loadNow();
setInterval(() => {
  if (!$("#view-now").classList.contains("hidden")) loadNow();
}, 20000);
