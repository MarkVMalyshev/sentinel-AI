"""Deterministic behavioral state classifier.

Risk is an additive model over named contributions — each component is kept
in the evidence dict so any state can be explained ("why did you say
drifting?" has a concrete answer). States come from ordered rules over the
signals, not from the risk number alone, so two sessions with equal risk can
land in different states for different *reasons*.

No LLM. No black box. Recomputable from raw events at any time.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .signals import Signals

# Ordered most-specific-first. Each entry: (state, predicate, description)
STATES = (
    "focused",
    "tired",
    "drifting",
    "novelty_seeking",
    "dopamine_seeking",
    "compulsive",
    "recovering",
    "stabilized",
)


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


@dataclass
class Assessment:
    state: str
    confidence: float
    risk: float
    contributions: dict = field(default_factory=dict)
    rule: str = ""

    def evidence(self, signals: Signals) -> dict:
        return {
            "rule": self.rule,
            "risk_contributions": self.contributions,
            "signals": signals.as_dict(),
        }


def risk_contributions(s: Signals) -> dict[str, float]:
    """Named additive risk components. Weights sum to ~1.0; each component
    is individually bounded so no single noisy signal can dominate."""
    return {
        "trigger_pressure": round(0.30 * s.trigger_pressure_30m, 3),
        "switching": round(0.12 * _clamp(s.switch_rate_5m / 6.0), 3),
        "scroll_churn": round(0.08 * _clamp(s.scroll_bursts_15m / 4.0), 3),
        "short_dwells": round(0.10 * s.short_dwell_ratio_15m, 3),
        "novelty": round(0.08 * s.novelty_ratio_30m, 3),
        "watch_chain": round(0.10 * _clamp(s.watch_chain_depth / 8.0), 3),
        "late_night": round(0.08 * s.late_night_factor, 3),
        "fatigue": round(0.04 * _clamp(s.minutes_since_break / 150.0), 3),
        "negative_affect": round(0.10 * s.negative_affect, 3),
    }


def classify(
    s: Signals,
    minutes_since_lapse: float | None = None,
    prev_state: str = "focused",
    prev_risk: float = 0.0,
) -> Assessment:
    contributions = risk_contributions(s)
    risk = round(_clamp(sum(contributions.values())), 3)

    # Data sufficiency: with a near-empty window, stay humble.
    sufficiency = _clamp(s.event_count_2h / 20.0)

    state, rule = _state_rule(s, risk, minutes_since_lapse, prev_state)

    # Confidence = data sufficiency + agreement between consecutive passes.
    stability = 1.0 - _clamp(abs(risk - prev_risk) * 2.0)
    confidence = round(_clamp(0.30 + 0.45 * sufficiency + 0.25 * stability), 3)

    return Assessment(
        state=state, confidence=confidence, risk=risk,
        contributions=contributions, rule=rule,
    )


def _state_rule(
    s: Signals, risk: float, minutes_since_lapse: float | None, prev_state: str
) -> tuple[str, str]:
    # Post-lapse window: the goal is re-grounding, not re-alarming.
    if minutes_since_lapse is not None and minutes_since_lapse < 240:
        if risk < 0.40:
            return "recovering", "post_lapse_low_risk"
        # fall through: an active spiral right after a lapse should be named

    if risk >= 0.65 and s.trigger_pressure_30m >= 0.45:
        return "compulsive", "high_risk_with_trigger_pressure"

    restless = (
        s.short_dwell_ratio_15m >= 0.5
        or s.switch_rate_5m >= 3.0
        or s.scroll_bursts_15m >= 3
    )
    if risk >= 0.55 and restless:
        return "dopamine_seeking", "elevated_risk_restless_consumption"

    if s.watch_chain_depth >= 6:
        return "dopamine_seeking", "deep_recommendation_chain"

    # Novelty scanning is an early-stage state; it should be visible while
    # composite risk is still low.
    if s.novelty_ratio_30m >= 0.5 and s.switch_rate_5m >= 1.5 and risk >= 0.25:
        return "novelty_seeking", "high_novelty_scanning"

    if s.late_night_factor >= 0.7 and s.session_minutes >= 90:
        return "tired", "late_night_long_session"

    if risk >= 0.38:
        return "drifting", "moderate_composite_risk"

    if prev_state in ("recovering", "stabilized") and risk < 0.30:
        return "stabilized", "sustained_low_risk_after_recovery"

    return "focused", "low_composite_risk"
