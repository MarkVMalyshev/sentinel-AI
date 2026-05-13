from app.services.features import featureize, infer_content_type


def test_infer_content_type_youtube():
    assert infer_content_type("https://www.youtube.com/watch?v=x", "x") == "video"


def test_featureize_rapid_switching():
    out = featureize(
        {
            "url": "https://www.youtube.com/watch?v=abc",
            "tab_title": "Some title",
            "payload": {"recommendation_depth": 25, "trigger_similarity": 0.6},
        },
        recent_host_switches=6,
    )
    assert out["rapid_switching"] is True
    assert out["novelty_score"] > 0.5
