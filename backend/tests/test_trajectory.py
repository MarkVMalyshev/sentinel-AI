from app.services.trajectory import compute_trajectory


def test_trajectory_escalating():
    state = {
        "state": "dopamine_seeking",
        "trajectory_risk": 0.9,
        "momentum_score": 0.8,
        "recommended_action": "interrupt_now",
    }
    out = compute_trajectory(state, prev_risk=0.6)
    assert out["trajectory_label"] == "escalating"
    assert out["acceleration"] > 0
