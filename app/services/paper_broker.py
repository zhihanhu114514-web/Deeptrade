from __future__ import annotations

from app.models.schemas import MarketSnapshot, Order, RiskPolicy, Side, Trade
from app.services.repository import TradingRepository


class PaperBroker:
    def __init__(self, repository: TradingRepository) -> None:
        self.repository = repository

    def execute_market_order(self, order: Order, market: MarketSnapshot, policy: RiskPolicy) -> Trade:
        slippage_rate = policy.slippage_bps / 10_000
        commission_rate = policy.commission_bps / 10_000
        filled_price = market.last_price * (1 + slippage_rate) if order.side == Side.BUY else market.last_price * (1 - slippage_rate)
        slippage = abs(filled_price - market.last_price)
        notional = filled_price * order.quantity
        commission = notional * commission_rate
        trade = Trade(
            order_id=order.order_id,
            symbol=order.symbol,
            side=order.side,
            filled_quantity=order.quantity,
            filled_price=round(filled_price, 4),
            commission=round(commission, 4),
            slippage=round(slippage, 4),
            notional=round(notional, 4),
        )
        return self.repository.save_trade(trade)
