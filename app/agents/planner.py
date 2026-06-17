from __future__ import annotations

from app.models.schemas import MarketSnapshot, PlanAction, PlanDecision, PortfolioSnapshot, RiskPolicy, Side, TradeSignal, TradingPlan


class TradingPlanner:
    def create_plan(self, signal: TradeSignal, market: MarketSnapshot, portfolio: PortfolioSnapshot, policy: RiskPolicy) -> TradingPlan:
        quantity = self._adjust_quantity(signal, market, portfolio, policy)
        decision = PlanDecision.PROCEED
        notes = [f"signal confidence={signal.confidence:.2f}", f"20d volatility={market.volatility_20d:.2f}"]
        if quantity <= 0:
            decision = PlanDecision.REJECT
            notes.append("planner cannot find a risk-compliant quantity")
        elif market.volatility_20d > 0.30:
            decision = PlanDecision.REQUIRE_APPROVAL
            notes.append("market volatility is elevated; manual approval is recommended")

        actions = [
            PlanAction(step=1, name="validate_signal", tool="signal_validator", input=signal.model_dump(mode="json")),
            PlanAction(step=2, name="check_pre_trade_risk", tool="risk_engine", input={"symbol": signal.symbol, "side": signal.side, "quantity": quantity}),
        ]
        if decision != PlanDecision.REJECT:
            actions.extend(
                [
                    PlanAction(step=3, name="create_order", tool="order_service", input={"symbol": signal.symbol, "side": signal.side, "quantity": quantity}),
                    PlanAction(step=4, name="execute_paper_trade", tool="paper_broker", input={"slippage_model": "fixed_bps"}),
                    PlanAction(step=5, name="update_portfolio", tool="portfolio_service"),
                    PlanAction(step=6, name="write_audit_log", tool="audit_log"),
                    PlanAction(step=7, name="review_trade", tool="trade_reviewer"),
                ]
            )
        return TradingPlan(objective=f"{signal.side} {quantity} {signal.symbol} under policy constraints", decision=decision, actions=actions, risk_notes=notes, adjusted_quantity=quantity if quantity != signal.suggested_quantity else None)

    def _adjust_quantity(self, signal: TradeSignal, market: MarketSnapshot, portfolio: PortfolioSnapshot, policy: RiskPolicy) -> int:
        if signal.side == Side.SELL:
            current = portfolio.positions.get(signal.symbol)
            return min(signal.suggested_quantity, current.quantity if current else 0)
        max_by_order_value = int((portfolio.total_equity * policy.max_order_value_ratio) // market.last_price)
        existing_value = portfolio.positions.get(signal.symbol).market_value if portfolio.positions.get(signal.symbol) else 0
        max_by_position = int(max((portfolio.total_equity * policy.max_single_position_ratio) - existing_value, 0) // market.last_price)
        max_by_cash = int(portfolio.cash // market.last_price)
        return max(0, min(signal.suggested_quantity, max_by_order_value, max_by_position, max_by_cash))
