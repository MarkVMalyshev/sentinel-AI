async function load() {
  const [state, intervention, timeline, triggers] = await Promise.all([
    fetch("/states/latest").then((r) => r.json()),
    fetch("/interventions/latest").then((r) => r.json()),
    fetch("/timeline?limit=60").then((r) => r.json()),
    fetch("/trigger-profiles?limit=20").then((r) => r.json()),
  ]);

  document.getElementById("state").textContent = JSON.stringify(state, null, 2);
  document.getElementById("intervention").textContent = JSON.stringify(intervention, null, 2);

  const timelineEl = document.getElementById("timeline");
  timelineEl.innerHTML = "";
  timeline.reverse().forEach((evt) => {
    const row = document.createElement("div");
    row.className = "event";
    const dt = new Date(evt.timestamp * 1000).toLocaleString();
    const text = document.createElement("div");
    text.textContent = `${dt} | ${evt.event_type} | ${evt.tab_title || evt.url}`;
    row.appendChild(text);

    const form = document.createElement("div");
    form.className = "row";
    form.innerHTML = `
      <select>
        <option value="turning_point">Turning point</option>
        <option value="self_identified_trigger">Self identified trigger</option>
        <option value="intentional_escalation">Intentional escalation</option>
        <option value="accidental">Accidental</option>
      </select>
      <input type="text" placeholder="annotation..." />
      <button type="button">Save</button>
    `;
    const btn = form.querySelector("button");
    const input = form.querySelector("input");
    const select = form.querySelector("select");
    btn.addEventListener("click", async () => {
      const annotation = input.value.trim();
      if (!annotation) return;
      await fetch("/replay/annotate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          event_id: evt.event_id,
          annotation,
          category: select.value,
        }),
      });
      input.value = "";
      load();
    });
    row.appendChild(form);
    timelineEl.appendChild(row);
  });

  const triggerEl = document.getElementById("triggers");
  triggerEl.innerHTML = "";
  triggers.forEach((t) => {
    const row = document.createElement("div");
    row.className = "event";
    row.textContent = `${t.key} | score=${Number(t.score).toFixed(3)} | n=${t.sample_size}`;
    triggerEl.appendChild(row);
  });
}

load();
setInterval(load, 7000);
