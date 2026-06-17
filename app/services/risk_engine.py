from __future__ import annotations

from app.models.schemas import MarketSnapshot, PortfolioSnapshot, RiskLevel, RiskPolicy, RiskResult, Side, TradeSignal


class RiskEngine:
    def evaluate(
        self,
        signal: TradeSignal,
        market: MarketSnapshot,
        portfolio: PortfolioSnapshot,
        policy: RiskPolicy,
        quantity: int | None = None,
    ) -> RiskResult:
        requested_quantity = quantity or signal.suggested_quantity
        order_value = market.last_price * requested_quantity
        reasons: list[str] = []
        metrics = {
            "order_value": order_value,
            "order_value_ratio": order_value / portfolio.total_equity if portfolio.total_equity else 1,
            "current_position_ratio": portfolio.position_ratio(signal.symbol),
            "volatility_20d": market.volatility_20d,
            "daily_loss_ratio": abs(min(portfolio.daily_pnl, 0)) / portfolio.total_equity if portfolio.total_equity else 0,
            "max_drawdown": portfolio.max_drawdown,
        }

        if signal.confidence < policy.min_signal_confidence:
            reasons.append(f"signal confidence {signal.confidence:.2f} below minimum {policy.min_signal_confidence:.2f}")
        if market.volatility_20d > policy.max_volatility_20d:
            reasons.append(f"20d volatility {market.volatility_20d:.2f} exceeds limit {policy.max_volatility_20d:.2f}")
        if metrics["order_value_ratio"] > policy.max_order_value_ratio:
            reasons.append(f"order value ratio {metrics['order_value_ratio']:.2%} exceeds limit {policy.max_order_value_ratio:.2%}")
        if metrics["daily_loss_ratio"] > policy.max_daily_loss_ratio:
            reasons.append(f"daily loss ratio {metrics['daily_loss_ratio']:.2%} exceeds limit {policy.max_daily_loss_ratio:.2%}")
        if portfolio.max_drawdown > policy.max_drawdown:
            reasons.append(f"max drawdown {portfolio.max_drawdown:.2%} exceeds limit {policy.max_drawdown:.2%}")

        if signal.side == Side.BUY:
            existing = portfolio.positions.get(signal.symbol)
            position_value_after = (existing.market_value if existing else 0) + order_value
            position_ratio_after = position_value_after / portfolio.total_equity if portfolio.total_equity else 1
            metrics["position_ratio_after"] = position_ratio_after
            if order_value > portfolio.cash:
                reasons.append("cash is insufficient for requested buy order")
            if position_ratio_after > policy.max_single_position_ratio:
                reasons.append(f"position ratio after trade {position_ratio_after:.2%} exceeds limit {policy.max_single_position_ratio:.2%}")
        else:
            current_quantity = portfolio.positions.get(signal.symbol).quantity if portfolio.positions.get(signal.symbol) else 0
            metrics["current_quantity"] = float(current_quantity)
            if requested_quantity > current_quantity:
                reasons.append("sell quantity exceeds current position")

        if reasons:
            critical = any("cash" in reason or "sell quantity" in reason for reason in reasons)
            return RiskResult(passed=False, risk_level=RiskLevel.CRITICAL if critical else RiskLevel.HIGH, reasons=reasons, metrics=metrics)

        level = RiskLevel.MEDIUM if market.volatility_20d > 0.30 or metrics["order_value_ratio"] > 0.07 else RiskLevel.LOW
        return RiskResult(passed=True, risk_level=level, reasons=["pre-trade checks passed"], approved_quantity=requested_quantity, metrics=metrics)
