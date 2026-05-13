def compute_trajectory(current_state: dict, prev_risk: float) -> dict:
    risk = current_state["trajectory_risk"]
    momentum = current_state["momentum_score"]
    acceleration = round(risk - prev_risk, 3)

    if risk >= 0.8 and acceleration > 0:
        label = "escalating"
    elif risk <= 0.3 and acceleration <= 0:
        label = "stabilizing"
    elif current_state["state"] in {"recovering", "stabilized"}:
        label = "recovery"
    elif risk > 0.55 and abs(acceleration) < 0.04:
        label = "ritualized"
    else:
        label = "drifting"

    return {
        "trajectory_label": label,
        "risk_score": risk,
        "momentum": momentum,
        "acceleration": acceleration,
        "rationale": {
            "state": current_state["state"],
            "recommended_action": current_state["recommended_action"],
        },
    }
