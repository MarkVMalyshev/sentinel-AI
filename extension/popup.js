const stateEl = document.getElementById("state");
const interventionEl = document.getElementById("intervention");
const acceptBtn = document.getElementById("accept");
let currentInterventionId = null;

async function load() {
  try {
    const [stateRes, interventionRes] = await Promise.all([
      fetch("http://127.0.0.1:8765/states/latest").then((r) => r.json()),
      fetch("http://127.0.0.1:8765/interventions/latest").then((r) => r.json()),
    ]);
    stateEl.textContent = `State: ${stateRes.state} | Risk: ${stateRes.trajectory_risk ?? 0}`;
    if (interventionRes.available) {
      interventionEl.textContent = interventionRes.message;
      currentInterventionId = interventionRes.id;
    }
  } catch (_e) {
    stateEl.textContent = "Backend not running.";
  }
}

acceptBtn.addEventListener("click", async () => {
  if (!currentInterventionId) return;
  await fetch(`http://127.0.0.1:8765/interventions/${currentInterventionId}/accept`, {
    method: "POST",
  });
  interventionEl.textContent = "Intervention accepted. Nice reset.";
});

load();
