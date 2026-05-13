import httpx

from ..config import settings


async def reflective_chat(prompt: str, context: dict) -> str:
    if not settings.openrouter_api_key:
        return "OpenRouter key not configured. Add OPENROUTER_API_KEY in backend/.env."

    payload = {
        "model": settings.openrouter_model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are Sentinel's reflective companion. Be calm, non-judgmental, "
                    "agency-preserving, and specific. Do not moralize. Help the user regain awareness."
                ),
            },
            {
                "role": "user",
                "content": f"Context: {context}\n\nPrompt: {prompt}",
            },
        ],
    }
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{settings.openrouter_base_url}/chat/completions", json=payload, headers=headers
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]
