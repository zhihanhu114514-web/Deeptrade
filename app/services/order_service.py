from __future__ import annotations

from app.models.schemas import Order, OrderStatus, RiskResult, Side
from app.services.repository import TradingRepository


class OrderService:
    def __init__(self, repository: TradingRepository) -> None:
        self.repository = repository

    def create_order(self, symbol: str, side: Side, quantity: int, risk_result: RiskResult) -> Order:
        status = OrderStatus.RISK_CHECKED if risk_result.passed else OrderStatus.REJECTED
        return self.repository.save_order(Order(symbol=symbol, side=side, quantity=quantity, risk_result=risk_result, status=status))

    def mark_submitted(self, order: Order) -> Order:
        order.status = OrderStatus.SUBMITTED
        return self.repository.save_order(order)

    def mark_filled(self, order: Order) -> Order:
        order.status = OrderStatus.FILLED
        return self.repository.save_order(order)
