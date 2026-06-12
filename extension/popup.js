const API = "http://127.0.0.1:8765/api";

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));

let mood = null;

async function load() {
  try {
    const [state, stats] = await Promise.all([
      fetch(`${API}/state/current`).then((r) => r.json()),
      fetch(`${API}/stats/today`).then((r) => r.json()),
    ]);
    $("#state-pill").textContent = `${state.state.replaceAll("_", " ")} · risk ${(state.risk ?? 0).toFixed(2)}`;
    $("#stats").innerHTML =
      `<span>${stats.active_minutes} min active today</span>` +
      (stats.days_steady !== null ? `<span>· ${stats.days_steady} days steady</span>` : "");
  } catch (_e) {
    $("#offline").classList.remove("hidden");
    $("#state-pill").textContent = "offline";
  }
}

$$("#mood-row button").forEach((b) =>
  b.addEventListener("click", () => {
    mood = parseInt(b.dataset.mood, 10);
    $$("#mood-row button").forEach((x) => x.classList.toggle("active", x === b));
  })
);
$$("#halt-row button").forEach((b) =>
  b.addEventListener("click", () => b.classList.toggle("active"))
);

$("#checkin").addEventListener("click", async () => {
  if (mood === null) return;
  const tags = $$("#halt-row button.active").map((b) => b.dataset.tag);
  await fetch(`${API}/reflections`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind: "checkin", mood, tags }),
  }).catch(() => {});
  $("#checkin").textContent = "Thanks — noted.";
  setTimeout(() => window.close(), 700);
});

$("#open-dashboard").addEventListener("click", () => {
  chrome.tabs.create({ url: "http://127.0.0.1:8765/" });
});

$("#snooze").addEventListener("click", async () => {
  await fetch(`${API}/interventions/snooze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ minutes: 60 }),
  }).catch(() => {});
  $("#snooze").textContent = "Quiet ✓";
});

$("#lapse").addEventListener("click", async () => {
  if (!confirm("Log a setback? This rebuilds the chain for understanding — no judgment.")) return;
  await fetch(`${API}/lapses`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ note: "" }),
  }).catch(() => {});
  chrome.tabs.create({ url: "http://127.0.0.1:8765/" });
});

load();
