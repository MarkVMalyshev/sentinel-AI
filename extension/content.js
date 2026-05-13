let scrollSamples = [];

window.addEventListener(
  "scroll",
  () => {
    const now = Date.now();
    scrollSamples.push(now);
    scrollSamples = scrollSamples.filter((t) => now - t < 15000);
    if (scrollSamples.length >= 18) {
      chrome.runtime.sendMessage({
        type: "SENTINEL_SCROLLING_BURST",
        url: window.location.href,
        title: document.title,
        burstCount: scrollSamples.length,
      });
      scrollSamples = [];
    }
  },
  { passive: true }
);

if (window.location.hostname.includes("youtube.com")) {
  const sendYTContext = () => {
    const params = new URLSearchParams(window.location.search);
    const videoId = params.get("v") || "";
    const recommendationDepth = document.querySelectorAll("ytd-compact-video-renderer").length;
    chrome.runtime.sendMessage({
      type: "SENTINEL_YOUTUBE_CONTEXT",
      url: window.location.href,
      title: document.title,
      videoId,
      recommendationDepth,
    });
  };
  setTimeout(sendYTContext, 3000);
}

function showInterventionToast(message) {
  const existing = document.getElementById("sentinel-toast");
  if (existing) existing.remove();

  const toast = document.createElement("div");
  toast.id = "sentinel-toast";
  toast.textContent = `Sentinel: ${message}`;
  Object.assign(toast.style, {
    position: "fixed",
    right: "16px",
    bottom: "16px",
    maxWidth: "360px",
    background: "#fffdf8",
    color: "#20323a",
    border: "1px solid #d4ccb8",
    borderLeft: "5px solid #2f6f7e",
    borderRadius: "8px",
    padding: "12px",
    boxShadow: "0 6px 20px rgba(0,0,0,0.15)",
    zIndex: "2147483647",
    fontFamily: "Segoe UI, sans-serif",
    fontSize: "14px",
    lineHeight: "1.35",
  });
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 9000);
}

chrome.runtime.onMessage.addListener((message) => {
  if (message?.type === "SENTINEL_INTERVENTION_TOAST") {
    const text = message?.intervention?.message || "Pause for a moment and choose your next step intentionally.";
    showInterventionToast(text);
  }
});
