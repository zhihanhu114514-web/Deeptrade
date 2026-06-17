from __future__ import annotations

from typing import TypedDict

from app.models.schemas import AgentRun, MarketSnapshot, Order, PlanValidationResult, PortfolioSnapshot, RiskPolicy, RiskResult, Trade, TradeSignal, TradingPlan


class TradingAgentState(TypedDict, total=False):
    signal: TradeSignal
    policy: RiskPolicy
    market: MarketSnapshot
    portfolio: PortfolioSnapshot
    plan: TradingPlan
    validation: PlanValidationResult
    risk_result: RiskResult
    order: Order
    trade: Trade
    run: AgentRun
    final_status: str
    review: str
    approved_by_human: bool
    approval_note: str
