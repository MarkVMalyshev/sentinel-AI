import re
import xml.etree.ElementTree as ET

import httpx


def extract_video_id(url: str, payload: dict) -> str:
    if payload.get("video_id"):
        return str(payload["video_id"])
    m = re.search(r"[?&]v=([^&]+)", url or "")
    return m.group(1) if m else ""


def fetch_transcript_excerpt(video_id: str, max_chars: int = 500) -> str:
    if not video_id:
        return ""
    endpoint = "https://www.youtube.com/api/timedtext"
    params = {"v": video_id, "lang": "en"}
    try:
        resp = httpx.get(endpoint, params=params, timeout=8)
        if resp.status_code != 200 or not resp.text.strip():
            return ""
        root = ET.fromstring(resp.text)
        chunks = []
        for node in root.findall(".//text"):
            if node.text:
                chunks.append(node.text.strip())
            if sum(len(x) for x in chunks) >= max_chars:
                break
        excerpt = " ".join(chunks)
        return excerpt[:max_chars]
    except Exception:
        return ""
