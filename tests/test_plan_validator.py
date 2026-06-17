from app.agents.validator import PlanValidator
from app.models.schemas import PlanAction, PlanDecision, TradingPlan


def test_validator_rejects_plan_that_skips_risk_engine() -> None:
    plan = TradingPlan(
        objective="unsafe direct execution",
        decision=PlanDecision.PROCEED,
        actions=[
            PlanAction(step=1, name="validate_signal", tool="signal_validator"),
            PlanAction(step=2, name="create_order", tool="order_service"),
            PlanAction(step=3, name="execute", tool="paper_broker"),
        ],
    )

    result = PlanValidator().validate(plan)

    assert not result.valid
    assert any("risk_engine" in error for error in result.errors)


def test_validator_accepts_guarded_execution_plan() -> None:
    plan = TradingPlan(
        objective="guarded execution",
        decision=PlanDecision.PROCEED,
        actions=[
            PlanAction(step=1, name="validate_signal", tool="signal_validator"),
            PlanAction(step=2, name="check_pre_trade_risk", tool="risk_engine"),
            PlanAction(step=3, name="create_order", tool="order_service"),
            PlanAction(step=4, name="execute", tool="paper_broker"),
            PlanAction(step=5, name="update_portfolio", tool="portfolio_service"),
        ],
    )

    assert PlanValidator().validate(plan).valid
