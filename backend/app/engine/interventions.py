"""Intervention decision engine.

Modeled on the JITAI (just-in-time adaptive intervention) framework from
mobile health research: intervene at moments of *vulnerability* (state +
trajectory) only when there is *receptivity* (budget, spacing, snooze), and
prefer the user's own pre-committed plans (implementation intentions) over
generic messages.

Hard anti-alert-fatigue rules — a prompt the user has learned to swat away
is worse than silence:

* daily budget (default 6)
* minimum gap that DOUBLES with each consecutive dismissal (reactance
  backoff) and resets on acceptance
* persistence check: one spiky snapshot never fires a high tier
* user snooze is always honored
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .classifier import Assessment
from .signals import Signals
from .trajectory import Trajectory

KIND_BY_TIER = {
    1: "awareness_ping",
    2: "reflective_question",
    3: "urge_surf",
    4: "playbook_action",
}

TIER_BY_STATE = {
    "focused": 0,
    "stabilized": 0,
    "recovering": 0,  # supportive messages are handled separately
    "tired": 1,
    "drifting": 1,
    "novelty_seeking": 2,
    "dopamine_seeking": 3,
    "compulsive": 4,
}

# Risk floor a state must ALSO have held on the previous snapshot before a
# tier may fire (persistence check).
TIER_ENTRY_RISK = {1: 0.30, 2: 0.38, 3: 0.48, 4: 0.60}


@dataclass
class RecentInterventionContext:
    delivered_today: int = 0
    last_created_at: int = 0
    consecutive_dismissals: int = 0
    last_message: str = ""
    has_pending: bool = False


@dataclass
class Plan:
    kind: str
    tier: int
    message: str
    playbook_rule_id: int | None = None
    evidence: dict = field(default_factory=dict)


def decide(
    assessment: Assessment,
    trajectory: Trajectory,
    signals: Signals,
    recent: RecentInterventionContext,
    playbook_rules: list,  # PlaybookRule-like: .id .name .when_text .then_text .times_used
    now: int,
    snooze_until: int = 0,
    prev_risk: float = 0.0,
    max_per_day: int = 6,
    base_gap_s: int = 1200,
    max_gap_s: int = 10800,
) -> Plan | None:
    tier = TIER_BY_STATE.get(assessment.state, 0)
    if tier == 0:
        return None

    # --- Receptivity gates ---
    if now < snooze_until:
        return None
    if recent.has_pending:
        return None  # never queue a second prompt behind an unanswered one
    if recent.delivered_today >= max_per_day and tier < 4:
        return None
    if recent.delivered_today >= max_per_day + 2:
        return None  # hard cap even for tier 4

    gap = min(max_gap_s, base_gap_s * (2 ** recent.consecutive_dismissals))
    if tier >= 4:
        gap = min(gap, 2 * base_gap_s)  # backoff still applies, but capped
    if now - recent.last_created_at < gap:
        return None

    # --- Persistence: the previous pass must already have been elevated.
    if prev_risk < TIER_ENTRY_RISK.get(tier, 0.3) and tier >= 2:
        return None

    # De-escalate one tier when the curve is already cooling on its own.
    if trajectory.label == "cooling" and tier >= 2:
        tier -= 1

    rule = _pick_playbook_rule(playbook_rules) if tier >= 3 else None
    message = (
        _playbook_message(rule)
        if rule is not None
        else _pick_message(tier, signals, assessment, recent.last_message)
    )

    return Plan(
        kind=KIND_BY_TIER[tier],
        tier=tier,
        message=message,
        playbook_rule_id=rule.id if rule is not None else None,
        evidence={
            "state": assessment.state,
            "rule": assessment.rule,
            "risk": assessment.risk,
            "trajectory": trajectory.label,
            "momentum": trajectory.momentum,
            "top_factors": _top_factors(assessment),
        },
    )


def recovery_support_message() -> str:
    return (
        "However the last stretch went, it doesn't decide the next one. "
        "One small grounded action — water, a window, a stretch — counts for more "
        "right now than any amount of self-criticism."
    )


# ---------------------------------------------------------------------------
# Message selection
# ---------------------------------------------------------------------------

def _top_factors(assessment: Assessment, n: int = 3) -> list[str]:
    ranked = sorted(assessment.contributions.items(), key=lambda kv: kv[1], reverse=True)
    return [k for k, v in ranked[:n] if v > 0]


def _observation(signals: Signals, assessment: Assessment) -> str:
    """A concrete, non-judgmental observation drawn from the strongest
    signal — concreteness is what makes a nudge credible instead of nagging."""
    factors = _top_factors(assessment, 1)
    top = factors[0] if factors else ""
    if top == "switching":
        return f"about {signals.switch_rate_5m:g} tab switches a minute over the last few minutes"
    if top == "watch_chain":
        return f"{signals.watch_chain_depth} videos in a row without a search or a detour"
    if top == "late_night":
        return f"it's {signals.hour}:00 and this session is {signals.session_minutes:g} minutes long"
    if top == "short_dwells":
        return "lots of tabs opened and abandoned within seconds"
    if top == "novelty":
        return "a fast sweep across places you don't usually visit"
    if top == "trigger_pressure":
        return "you're in territory that has been part of rough nights before"
    if top == "negative_affect":
        return "your last check-in sounded like a hard moment"
    return f"the last {min(30, int(signals.session_minutes)):d} minutes look more scattered than your baseline"


MESSAGES = {
    1: [
        "Quick noticing, nothing more: {obs}. Still where you want to be?",
        "Gentle flag — {obs}. No action needed; just bringing it into view.",
        "Checking in: {obs}. You get to decide what that means.",
    ],
    2: [
        "Noticing {obs}. What are you actually looking for right now?",
        "Small pause: {obs}. What were you doing half an hour ago — and how does this compare?",
        "This has the early shape of a drift ({obs}). Worth a 30-second reset before deciding what's next?",
    ],
    3: [
        "Momentum is building — {obs}. Urges crest and pass, usually inside 10–15 minutes. "
        "Want to wait one out and decide on the other side?",
        "You don't have to fight this feeling, just outlast it: {obs}. "
        "Ten minutes of something else, then choose on purpose.",
    ],
    4: [
        "This is the pattern you asked me to catch: {obs}. "
        "Before anything else — stand up, one breath, and say out loud what happens next. "
        "Whatever you choose, choose it consciously.",
        "Strong pull right now ({obs}). The next two minutes matter more than the last two hours. "
        "Step away from the screen for one of them.",
    ],
}


def _pick_message(tier: int, signals: Signals, assessment: Assessment, last_message: str) -> str:
    obs = _observation(signals, assessment)
    pool = [m.format(obs=obs) for m in MESSAGES[tier]]
    fresh = [m for m in pool if m != last_message]
    return (fresh or pool)[0]


def _pick_playbook_rule(rules: list):
    """Least-recently-used enabled rule, so plans rotate instead of wearing out."""
    enabled = [r for r in rules if getattr(r, "enabled", True) and (r.then_text or "").strip()]
    if not enabled:
        return None
    return min(enabled, key=lambda r: (r.times_used, r.id))


def _playbook_message(rule) -> str:
    when = (rule.when_text or "").strip()
    prefix = f"You planned for this moment ({when}). " if when else "You planned for moments like this. "
    return (
        prefix
        + f"Your own words: “{rule.then_text.strip()}” — "
        "you wrote that when you were clear-headed. Trust that version of you."
    )
