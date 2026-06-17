from app.models.schemas import MarketSnapshot, PortfolioSnapshot, RiskPolicy, Side, TradeSignal
from app.services.risk_engine import RiskEngine


def test_risk_engine_rejects_low_confidence_signal() -> None:
    signal = TradeSignal(symbol="AAPL", side=Side.BUY, signal_type="MA_CROSSOVER", confidence=0.4, suggested_quantity=10, reason="weak signal")
    market = MarketSnapshot(symbol="AAPL", last_price=100, daily_change=0, volatility_20d=0.2, ma20=100, ma60=95)
    portfolio = PortfolioSnapshot(cash=100_000, total_equity=100_000)

    result = RiskEngine().evaluate(signal, market, portfolio, RiskPolicy())

    assert not result.passed
    assert any("confidence" in reason for reason in result.reasons)


def test_risk_engine_accepts_compliant_buy_order() -> None:
    signal = TradeSignal(symbol="SPY", side=Side.BUY, signal_type="MOMENTUM", confidence=0.82, suggested_quantity=5, reason="trend continuation")
    market = MarketSnapshot(symbol="SPY", last_price=500, daily_change=0.01, volatility_20d=0.16, ma20=495, ma60=480)
    portfolio = PortfolioSnapshot(cash=100_000, total_equity=100_000)

    result = RiskEngine().evaluate(signal, market, portfolio, RiskPolicy())

    assert result.passed
    assert result.approved_quantity == 5
