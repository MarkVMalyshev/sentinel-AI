from urllib.parse import urlparse


def infer_content_type(url: str, title: str) -> str:
    host = urlparse(url).netloc.lower()
    t = (title or "").lower()
    if "youtube.com" in host:
        return "video"
    if "reddit.com" in host:
        return "forum"
    if "instagram.com" in host or "tiktok.com" in host:
        return "short_form_media"
    if any(k in t for k in ["news", "article"]):
        return "article"
    return "unknown"


def featureize(event: dict, recent_host_switches: int) -> dict:
    content_type = infer_content_type(event.get("url", ""), event.get("tab_title", ""))
    recommendation_depth = int(event.get("payload", {}).get("recommendation_depth", 0))
    novelty_score = min(1.0, 0.15 + (0.03 * recent_host_switches) + (0.02 * recommendation_depth))
    rapid_switching = recent_host_switches >= 4
    historical_trigger_similarity = min(1.0, event.get("payload", {}).get("trigger_similarity", 0.0))
    ambiguity_score = 0.35 if content_type == "unknown" else 0.1
    compulsive_similarity = min(
        1.0, (0.4 if rapid_switching else 0.0) + historical_trigger_similarity * 0.6
    )
    topic_tags = event.get("payload", {}).get("topic_tags", [])

    return {
        "content_type": content_type,
        "novelty_score": round(novelty_score, 3),
        "recommendation_depth": recommendation_depth,
        "rapid_switching": rapid_switching,
        "historical_trigger_similarity": round(historical_trigger_similarity, 3),
        "ambiguity_score": round(ambiguity_score, 3),
        "compulsive_similarity": round(compulsive_similarity, 3),
        "topic_tags": topic_tags,
    }
