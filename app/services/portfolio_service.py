from __future__ import annotations

from app.models.schemas import Position, Side, Trade
from app.services.repository import TradingRepository


class PortfolioService:
    def __init__(self, repository: TradingRepository) -> None:
        self.repository = repository

    def apply_trade(self, trade: Trade) -> None:
        position = self.repository.positions.get(trade.symbol, Position(symbol=trade.symbol))

        if trade.side == Side.BUY:
            total_cost_before = position.avg_cost * position.quantity
            total_cost_after = total_cost_before + trade.notional + trade.commission
            new_quantity = position.quantity + trade.filled_quantity
            position.quantity = new_quantity
            position.avg_cost = total_cost_after / new_quantity if new_quantity else 0
            self.repository.cash -= trade.notional + trade.commission
        else:
            closed_quantity = min(trade.filled_quantity, position.quantity)
            proceeds = trade.notional - trade.commission
            trade.realized_pnl = round((trade.filled_price - position.avg_cost) * closed_quantity - trade.commission, 4)
            position.quantity -= closed_quantity
            self.repository.cash += proceeds
            self.repository.daily_pnl += trade.realized_pnl

        position.market_value = round(position.quantity * trade.filled_price, 4)
        position.unrealized_pnl = round((trade.filled_price - position.avg_cost) * position.quantity, 4)

        if position.quantity <= 0:
            self.repository.positions.pop(trade.symbol, None)
        else:
            self.repository.positions[trade.symbol] = position
        self.repository.persist_positions()
