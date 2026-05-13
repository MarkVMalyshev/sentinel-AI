from app.services.classifier import classify_state


def test_classifier_low_risk_focused():
    out = classify_state(
        {
            "novelty_score": 0.1,
            "rapid_switching": False,
            "historical_trigger_similarity": 0.05,
            "recommendation_depth": 1,
            "session_minutes": 10,
            "hour": 14,
        }
    )
    assert out["state"] == "focused"
    assert out["recommended_action"] == "none"


def test_classifier_high_risk_compulsive():
    out = classify_state(
        {
            "novelty_score": 0.95,
            "rapid_switching": True,
            "historical_trigger_similarity": 0.95,
            "recommendation_depth": 30,
            "session_minutes": 210,
            "hour": 1,
        }
    )
    assert out["state"] in {"compulsive", "dopamine_seeking"}
    assert out["trajectory_risk"] >= 0.68
