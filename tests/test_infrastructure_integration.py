from app.agents.graph import TradingExecutionGraph
from app.models.schemas import Side, TradeSignal
from app.services.redis_governance import redis_governance
from app.services.repository import repository


def test_postgres_and_redis_are_available_in_compose() -> None:
    assert repository.sql_enabled
    assert repository.postgres_ok()
    assert redis_governance.enabled()
    assert redis_governance.ping()


def test_execution_persists_orders_trades_and_audit_events() -> None:
    graph = TradingExecutionGraph()
    signal = TradeSignal(symbol="AAPL", side=Side.BUY, signal_type="MA_CROSSOVER", confidence=0.82, suggested_quantity=2, reason="integration test")

    state = graph.invoke({"signal": signal})

    assert state["run"].final_status == "FILLED"
    assert len(repository.list_orders()) >= 1
    assert len(repository.list_trades()) >= 1
    assert any(event.event_type == "ORDER_FILLED" for event in repository.list_events())


def test_redis_idempotency_and_rate_limit_helpers() -> None:
    key = "test:idempotency"
    redis_governance.cache_json(key, {"ok": True}, ttl=60)

    assert redis_governance.get_json(key) == {"ok": True}
    assert redis_governance.allow_request("test:rate", limit=2, window_seconds=60)
    assert redis_governance.allow_request("test:rate", limit=2, window_seconds=60)
    assert not redis_governance.allow_request("test:rate", limit=2, window_seconds=60)
