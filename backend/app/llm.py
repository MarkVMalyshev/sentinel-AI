"""Relational AI layer (OpenRouter).

The LLM is the system's *voice*, never its *judgment*: it explains patterns
the deterministic engine found, supports reflection, and runs post-lapse
debriefs. It cannot create interventions, change rules, or score risk.

The companion persona follows Motivational Interviewing practice (OARS:
open questions, affirmations, reflections, summaries) and self-compassion
research — because shame predicts relapse and self-compassion predicts
recovery.
"""
from __future__ import annotations

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session as DbSession

from .config import settings
from .models import Event, Intervention, Lapse, Snapshot, TriggerProfile
from .engine.signals import host_of

COMPANION_SYSTEM_PROMPT = """\
You are Sentinel's companion: a calm, grounded presence helping someone who has
VOLUNTARILY asked for help noticing their own compulsive behavioral drift
(their first focus: compulsive pornography use; the same patterns appear in
doomscrolling and other loops).

How you speak:
- Motivational Interviewing style: open questions, genuine affirmations,
  reflective listening, short summaries. Never lecture, never moralize.
- Self-compassion over shame, always. A lapse is data, not a verdict.
  Never catastrophize a slip; the "abstinence violation effect" — turning one
  lapse into a binge through self-disgust — is the failure mode you exist to prevent.
- Be concrete. Reference the actual context you're given (times, sites,
  patterns) rather than generic advice.
- Be brief: 2-6 sentences unless the user clearly wants depth.
- Respect agency absolutely. You notice, reflect, and ask; the user decides.
  Never command, never threaten, never guilt.
- You are not a therapist and don't diagnose. If the user mentions self-harm,
  crisis, or feeling unsafe, warmly encourage professional or crisis support.

You will sometimes receive a CONTEXT block with the engine's current reading
(state, trajectory, recent activity, learned triggers). Treat it as something
you both can see — "the dashboard says..." — not as secret surveillance.
"""

DEBRIEF_SYSTEM_PROMPT = COMPANION_SYSTEM_PROMPT + """

You are now running a post-lapse debrief over the behavioral chain that led to
a setback. Your job, in order:
1. Normalize without minimizing (one sentence, no pity).
2. Walk the chain: name 2-3 concrete pivot points where the trajectory turned,
   using the timeline provided.
3. Ask ONE open question about the earliest pivot — what was happening for
   them right then.
4. Offer one small, specific idea for an if-then plan they could add to their
   playbook.
Keep it under 200 words. No shame, no pep-talk inflation.
"""


class CompanionUnavailable(Exception):
    pass


async def chat(messages: list[dict], system_prompt: str = COMPANION_SYSTEM_PROMPT) -> str:
    if not settings.openrouter_api_key:
        raise CompanionUnavailable(
            "No OpenRouter API key configured. Add OPENROUTER_API_KEY to backend/.env "
            "and restart the backend."
        )
    payload = {
        "model": settings.openrouter_model,
        "messages": [{"role": "system", "content": system_prompt}, *messages],
        "max_tokens": 700,
    }
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "X-Title": "Sentinel (local-first behavioral awareness)",
    }
    async with httpx.AsyncClient(timeout=45) as client:
        resp = await client.post(
            f"{settings.openrouter_base_url}/chat/completions", json=payload, headers=headers
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


def build_context(db: DbSession, now: int) -> str:
    """Compact, human-readable context block. The user can see exactly this
    same data on the dashboard — nothing is sent that isn't shown."""
    lines: list[str] = ["CONTEXT (engine reading, also visible on the user's dashboard):"]

    snap = db.execute(select(Snapshot).order_by(desc(Snapshot.ts)).limit(1)).scalar_one_or_none()
    if snap:
        lines.append(
            f"- Current state: {snap.state} (risk {snap.risk:.2f}, "
            f"trajectory {snap.trajectory}, momentum {snap.momentum:.2f})"
        )

    recent = (
        db.execute(
            select(Event).where(Event.ts > now - 3600).order_by(desc(Event.ts)).limit(40)
        )
        .scalars()
        .all()
    )
    hosts: dict[str, int] = {}
    for e in recent:
        h = host_of(e.url)
        if h:
            hosts[h] = hosts.get(h, 0) + 1
    if hosts:
        top = sorted(hosts.items(), key=lambda kv: kv[1], reverse=True)[:5]
        lines.append("- Last hour, most-visited: " + ", ".join(f"{h} ({n}x)" for h, n in top))

    triggers = (
        db.execute(
            select(TriggerProfile)
            .where(TriggerProfile.score >= 0.4)
            .order_by(desc(TriggerProfile.score))
            .limit(5)
        )
        .scalars()
        .all()
    )
    if triggers:
        lines.append(
            "- Learned trigger contexts: "
            + ", ".join(f"{t.key} ({t.score:.2f}, n={t.sample_size})" for t in triggers)
        )

    lapse = db.execute(select(Lapse).order_by(desc(Lapse.ts)).limit(1)).scalar_one_or_none()
    if lapse:
        hours_ago = (now - lapse.ts) / 3600
        if hours_ago < 72:
            lines.append(f"- Most recent declared setback: {hours_ago:.1f}h ago")

    iv = db.execute(
        select(Intervention).order_by(desc(Intervention.created_at)).limit(1)
    ).scalar_one_or_none()
    if iv and now - iv.created_at < 7200:
        lines.append(f"- Last intervention ({iv.kind}, {iv.status}): \"{iv.message[:120]}\"")

    return "\n".join(lines)


def format_chain_for_debrief(chain: list[Event], lapse: Lapse) -> str:
    from datetime import datetime

    lines = ["Behavioral chain leading to the declared setback:"]
    for e in chain:
        t = datetime.fromtimestamp(e.ts).strftime("%H:%M")
        what = e.title or host_of(e.url) or e.event_type
        lines.append(f"- {t} — {e.event_type}: {what[:90]}")
    t = datetime.fromtimestamp(lapse.ts).strftime("%H:%M")
    lines.append(f"- {t} — setback declared." + (f" User note: {lapse.note}" if lapse.note else ""))
    return "\n".join(lines)
