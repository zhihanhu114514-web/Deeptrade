from app.agents.graph import TradingExecutionGraph
from app.models.schemas import Side, TradeSignal


def test_medium_risk_plan_can_be_approved_and_resumed() -> None:
    graph = TradingExecutionGraph()
    signal = TradeSignal(symbol="ABC", side=Side.BUY, signal_type="VOLATILITY_TEST", confidence=0.80, suggested_quantity=5, reason="unknown symbol uses moderate synthetic volatility")

    suspended = graph.invoke({"signal": signal})

    assert suspended["run"].final_status == "HELD_FOR_APPROVAL"
    assert suspended["validation"].requires_approval

    resumed = graph.approve(suspended["run"].run_id, "approved for demo")

    assert resumed is not None
    assert resumed["run"].final_status == "FILLED"
    assert any(event.event_type == "HUMAN_APPROVED" for event in resumed["run"].events)
