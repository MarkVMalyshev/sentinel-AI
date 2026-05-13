def classify_state(inputs: dict) -> dict:
    novelty = inputs.get("novelty_score", 0.0)
    rapid = 1.0 if inputs.get("rapid_switching", False) else 0.0
    trigger_similarity = inputs.get("historical_trigger_similarity", 0.0)
    recommendation_depth = inputs.get("recommendation_depth", 0)
    session_minutes = inputs.get("session_minutes", 0)
    hour = inputs.get("hour", 12)

    fatigue_score = 0.4 if hour >= 23 or hour <= 5 else 0.1
    session_load = min(1.0, session_minutes / 180.0)
    risk = min(
        1.0,
        novelty * 0.25
        + rapid * 0.25
        + trigger_similarity * 0.3
        + min(1.0, recommendation_depth / 25) * 0.1
        + fatigue_score * 0.1,
    )
    momentum = min(1.0, risk * 0.7 + session_load * 0.3)

    if risk >= 0.82:
        state = "compulsive"
        action = "interrupt_now"
    elif risk >= 0.68:
        state = "dopamine_seeking"
        action = "soft_interrupt"
    elif risk >= 0.52:
        state = "novelty_seeking"
        action = "reflective_nudge"
    elif risk >= 0.35:
        state = "drifting"
        action = "awareness_ping"
    else:
        state = "focused"
        action = "none"

    return {
        "state": state,
        "confidence": round(0.55 + (risk * 0.4), 3),
        "trajectory_risk": round(risk, 3),
        "momentum_score": round(momentum, 3),
        "recommended_action": action,
        "evidence": {
            "novelty_score": novelty,
            "rapid_switching": bool(rapid),
            "trigger_similarity": trigger_similarity,
            "recommendation_depth": recommendation_depth,
            "fatigue_score": fatigue_score,
            "session_minutes": session_minutes,
        },
    }
