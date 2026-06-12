from types import SimpleNamespace

from app.engine.classifier import Assessment
from app.engine.interventions import RecentInterventionContext, decide
from app.engine.signals import Signals
from app.engine.trajectory import Trajectory

NOW = 1_750_000_000


def assessment(state="dopamine_seeking", risk=0.6):
    return Assessment(
        state=state, confidence=0.8, risk=risk,
        contributions={"switching": 0.2, "trigger_pressure": 0.3}, rule="test",
    )


def traj(label="rising"):
    return Trajectory(momentum=0.5, acceleration=0.06, label=label)


def sigs():
    return Signals(switch_rate_5m=4.0, hour=23, session_minutes=80, event_count_2h=60)


def ctx(**kw):
    return RecentInterventionContext(**kw)


def rule(id=1, times_used=0, enabled=True, then="Stand up, water, phone to kitchen."):
    return SimpleNamespace(
        id=id, name="r", when_text="late night drift", then_text=then,
        enabled=enabled, times_used=times_used,
    )


def test_focused_state_never_fires():
    assert decide(assessment("focused", 0.1), traj(), sigs(), ctx(), [], NOW) is None


def test_fires_with_persistence():
    plan = decide(assessment(), traj(), sigs(), ctx(), [], NOW, prev_risk=0.6)
    assert plan is not None
    assert plan.kind == "urge_surf"
    assert plan.tier == 3
    assert "evidence" not in plan.message  # message is human, evidence is data
    assert plan.evidence["state"] == "dopamine_seeking"


def test_spike_without_persistence_does_not_fire():
    assert decide(assessment(), traj(), sigs(), ctx(), [], NOW, prev_risk=0.1) is None


def test_snooze_is_honored():
    assert (
        decide(assessment(), traj(), sigs(), ctx(), [], NOW, snooze_until=NOW + 600, prev_risk=0.6)
        is None
    )


def test_daily_budget():
    c = ctx(delivered_today=6)
    assert decide(assessment(), traj(), sigs(), c, [], NOW, prev_risk=0.6) is None


def test_tier4_can_exceed_budget_until_hard_cap():
    c = ctx(delivered_today=6)
    plan = decide(assessment("compulsive", 0.8), traj(), sigs(), c, [], NOW, prev_risk=0.7)
    assert plan is not None
    c2 = ctx(delivered_today=8)
    assert decide(assessment("compulsive", 0.8), traj(), sigs(), c2, [], NOW, prev_risk=0.7) is None


def test_dismissal_backoff_doubles_gap():
    base = 1200
    c = ctx(last_created_at=NOW - 3000, consecutive_dismissals=2)  # gap = 4800
    assert decide(assessment(), traj(), sigs(), c, [], NOW, prev_risk=0.6, base_gap_s=base) is None
    c2 = ctx(last_created_at=NOW - 5000, consecutive_dismissals=2)
    assert decide(assessment(), traj(), sigs(), c2, [], NOW, prev_risk=0.6, base_gap_s=base) is not None


def test_pending_intervention_blocks_new_ones():
    c = ctx(has_pending=True)
    assert decide(assessment(), traj(), sigs(), c, [], NOW, prev_risk=0.6) is None


def test_playbook_rule_preferred_and_quoted():
    r = rule()
    plan = decide(assessment(), traj(), sigs(), ctx(), [r], NOW, prev_risk=0.6)
    assert plan.playbook_rule_id == 1
    assert "Stand up, water" in plan.message
    assert plan.kind == "urge_surf"  # tier name; content came from playbook


def test_playbook_rotates_least_used():
    r1, r2 = rule(id=1, times_used=5), rule(id=2, times_used=1, then="Walk around the block.")
    plan = decide(assessment(), traj(), sigs(), ctx(), [r1, r2], NOW, prev_risk=0.6)
    assert plan.playbook_rule_id == 2


def test_cooling_deescalates():
    plan = decide(assessment(), traj("cooling"), sigs(), ctx(), [], NOW, prev_risk=0.6)
    assert plan is not None and plan.tier == 2


def test_drifting_gets_gentle_ping():
    plan = decide(assessment("drifting", 0.4), traj("steady"), sigs(), ctx(), [], NOW, prev_risk=0.4)
    assert plan is not None
    assert plan.tier == 1
    assert plan.kind == "awareness_ping"
