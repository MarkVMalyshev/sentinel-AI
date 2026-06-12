"""Trajectory engine: where is this behavior *moving*?

Relapse is a process, not an event (Marlatt & Gordon's relapse-prevention
model) — the spiral starts long before the destructive act. So the unit of
analysis here is the risk *series*, not the current value:

* momentum      — time-decayed average of recent risk (what's been building)
* acceleration  — recent momentum vs. the period before it (is it building
                  faster, or cooling?)
* label         — a human word for the shape of the curve
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class Trajectory:
    momentum: float
    acceleration: float
    label: str  # escalating | rising | ritualized | steady | cooling | recovering


def _weighted_mean(points: list[tuple[int, float]], now: int, half_life_s: float) -> float | None:
    """Exponentially time-decayed mean of (ts, risk) points."""
    if not points:
        return None
    num = den = 0.0
    for ts, risk in points:
        w = math.exp(-math.log(2) * (now - ts) / half_life_s)
        num += w * risk
        den += w
    return num / den if den else None


def assess(
    history: list[tuple[int, float]],
    current_risk: float,
    now: int,
    minutes_since_lapse: float | None = None,
) -> Trajectory:
    """history: (ts, risk) snapshots from the last ~2 hours, any order."""
    pts = sorted([(ts, r) for ts, r in history if ts <= now], key=lambda p: p[0])
    pts.append((now, current_risk))

    recent = [(ts, r) for ts, r in pts if ts > now - 1800]
    earlier = [(ts, r) for ts, r in pts if now - 5400 < ts <= now - 1800]

    momentum = _weighted_mean(recent, now, half_life_s=900.0)
    momentum = current_risk if momentum is None else momentum

    baseline = _weighted_mean(earlier, now - 1800, half_life_s=1800.0)
    acceleration = 0.0 if baseline is None else momentum - baseline

    label = _label(momentum, acceleration, recent, minutes_since_lapse)
    return Trajectory(
        momentum=round(momentum, 3), acceleration=round(acceleration, 3), label=label
    )


def _label(
    momentum: float,
    acceleration: float,
    recent: list[tuple[int, float]],
    minutes_since_lapse: float | None,
) -> str:
    if minutes_since_lapse is not None and minutes_since_lapse < 240 and acceleration <= 0.02:
        return "recovering"
    if momentum >= 0.45 and acceleration >= 0.08:
        return "escalating"
    if acceleration >= 0.05:
        return "rising"
    if acceleration <= -0.06:
        return "cooling"
    # Ritualized: stuck at elevated risk with little variance — the
    # autopilot loop where awareness has already checked out.
    if momentum >= 0.5 and len(recent) >= 3:
        risks = [r for _, r in recent]
        spread = max(risks) - min(risks)
        if spread < 0.12:
            return "ritualized"
    return "steady"
