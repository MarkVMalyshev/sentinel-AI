from time import time


def maybe_create_intervention(state: dict, last_intervention_ts: int) -> dict | None:
    now = int(time())
    cooldown = 180
    if now - last_intervention_ts < cooldown:
        return None

    action = state.get("recommended_action", "none")
    if action == "none":
        return None

    if action == "awareness_ping":
        message = "Quick check-in: your activity looks a little scattered. Want a 30-second reset?"
    elif action == "reflective_nudge":
        message = "Pattern shift noticed. This kind of drift has often led to regret. Pause and choose your next step?"
    elif action == "soft_interrupt":
        message = "You seem to be entering a dopamine-seeking loop. Want to switch to a grounding action for 2 minutes?"
    else:
        message = "Momentum is escalating. Would you like to interrupt this pattern now and reset intentionally?"

    return {
        "timestamp": now,
        "intervention_type": action,
        "message": message,
        "state_context": state,
    }
