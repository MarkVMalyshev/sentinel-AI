/* Sentinel content script: scroll-burst detection, YouTube context,
 * and the in-page intervention card. */

(() => {
  /* ---------- scroll bursts ---------- */

  let scrollSamples = [];
  let lastBurstReport = 0;

  window.addEventListener(
    "scroll",
    () => {
      const now = Date.now();
      scrollSamples.push(now);
      scrollSamples = scrollSamples.filter((t) => now - t < 15_000);
      if (scrollSamples.length >= 18 && now - lastBurstReport > 30_000) {
        lastBurstReport = now;
        safeSend({
          type: "SENTINEL_SCROLL_BURST",
          url: location.href,
          title: document.title,
          burstCount: scrollSamples.length,
        });
        scrollSamples = [];
      }
    },
    { passive: true }
  );

  /* ---------- YouTube context ---------- */

  if (location.hostname.endsWith("youtube.com")) {
    let lastReported = "";
    const report = () => {
      const watch = location.pathname === "/watch";
      const shorts = location.pathname.startsWith("/shorts/");
      if (!watch && !shorts) return;
      const videoId = watch
        ? new URLSearchParams(location.search).get("v") || ""
        : location.pathname.split("/")[2] || "";
      if (!videoId || videoId === lastReported) return;
      lastReported = videoId;
      safeSend({
        type: "SENTINEL_YT_WATCH",
        url: location.href,
        title: document.title,
        videoId,
        isShorts: shorts,
      });
    };
    // yt-navigate-finish fires on YouTube's SPA navigations.
    document.addEventListener("yt-navigate-finish", () => setTimeout(report, 800));
    setTimeout(report, 1500);
  }

  /* ---------- intervention card ---------- */

  chrome.runtime.onMessage.addListener((msg) => {
    if (msg?.type === "SENTINEL_SHOW_INTERVENTION" && msg.intervention) {
      showCard(msg.intervention);
    }
  });

  function safeSend(payload) {
    try {
      chrome.runtime.sendMessage(payload, () => void chrome.runtime.lastError);
    } catch (_e) {
      /* extension reloaded; ignore */
    }
  }

  function showCard(iv) {
    const existing = document.getElementById("sentinel-card");
    if (existing) existing.remove();

    const card = document.createElement("div");
    card.id = "sentinel-card";
    card.style.cssText = [
      "position:fixed", "right:18px", "bottom:18px", "max-width:380px",
      "background:#fffdf7", "color:#2b3137", "border:1px solid #e3dccb",
      "border-left:4px solid #3e7c8a", "border-radius:10px",
      "padding:14px 16px", "box-shadow:0 8px 28px rgba(40,35,25,0.18)",
      "z-index:2147483647", "font-family:'Segoe UI',system-ui,sans-serif",
      "font-size:14px", "line-height:1.45",
    ].join(";");

    const head = document.createElement("div");
    head.textContent = "Sentinel";
    head.style.cssText =
      "font-size:11px;letter-spacing:0.08em;text-transform:uppercase;color:#7a7468;margin-bottom:6px";

    const body = document.createElement("div");
    body.textContent = iv.message;

    const row = document.createElement("div");
    row.style.cssText = "display:flex;gap:8px;margin-top:12px";

    const mkBtn = (label, primary) => {
      const b = document.createElement("button");
      b.textContent = label;
      b.style.cssText = primary
        ? "background:#3e7c8a;color:#fff;border:none;border-radius:7px;padding:7px 14px;cursor:pointer;font-size:13px"
        : "background:none;color:#7a7468;border:1px solid #e3dccb;border-radius:7px;padding:7px 14px;cursor:pointer;font-size:13px";
      return b;
    };

    const accept = mkBtn("I'm here — good catch", true);
    const dismiss = mkBtn("Not now", false);
    accept.onclick = () => respond("accepted");
    dismiss.onclick = () => respond("dismissed");
    row.append(accept, dismiss);
    card.append(head, body, row);
    document.documentElement.appendChild(card);

    const expiry = setTimeout(() => card.remove(), 45_000);

    function respond(action) {
      clearTimeout(expiry);
      safeSend({ type: "SENTINEL_IV_RESPONSE", id: iv.id, action });
      body.textContent =
        action === "accepted"
          ? "Glad you're here. Take the moment — it's yours."
          : "Okay. I'll stay out of the way for a while.";
      row.remove();
      setTimeout(() => card.remove(), 2600);
    }
  }
})();
