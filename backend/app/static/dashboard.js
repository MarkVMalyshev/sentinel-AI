async function load() {
  const [state, intervention, timeline] = await Promise.all([
    fetch("/states/latest").then((r) => r.json()),
    fetch("/interventions/latest").then((r) => r.json()),
    fetch("/timeline?limit=60").then((r) => r.json()),
  ]);

  document.getElementById("state").textContent = JSON.stringify(state, null, 2);
  document.getElementById("intervention").textContent = JSON.stringify(intervention, null, 2);

  const timelineEl = document.getElementById("timeline");
  timelineEl.innerHTML = "";
  timeline.reverse().forEach((evt) => {
    const row = document.createElement("div");
    row.className = "event";
    const dt = new Date(evt.timestamp * 1000).toLocaleString();
    row.textContent = `${dt} | ${evt.event_type} | ${evt.tab_title || evt.url}`;
    timelineEl.appendChild(row);
  });
}

load();
setInterval(load, 7000);
