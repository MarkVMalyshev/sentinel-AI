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
