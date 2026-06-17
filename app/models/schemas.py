from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:12].upper()}"


class Side(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class PlanDecision(StrEnum):
    PROCEED = "PROCEED"
    REJECT = "REJECT"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"


class RiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class OrderStatus(StrEnum):
    CREATED = "CREATED"
    RISK_CHECKED = "RISK_CHECKED"
    SUBMITTED = "SUBMITTED"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class StrategyType(StrEnum):
    MA_CROSSOVER = "MA_CROSSOVER"


class StrategyTranslationSource(StrEnum):
    RULE_BASED_TRANSLATOR = "RULE_BASED_TRANSLATOR"
    LLM_TRANSLATOR = "LLM_TRANSLATOR"


class StrategyInputClarity(StrEnum):
    CLEAR = "CLEAR"
    VAGUE = "VAGUE"


class StrategyGenerationMode(StrEnum):
    TRANSLATE_EXPLICIT_RULES = "TRANSLATE_EXPLICIT_RULES"
    DESIGN_FROM_INVESTMENT_IDEA = "DESIGN_FROM_INVESTMENT_IDEA"


class TradeSignal(BaseModel):
    symbol: str = Field(min_length=1, max_length=12)
    side: Side
    signal_type: str = Field(min_length=1, max_length=64)
    confidence: float = Field(ge=0, le=1)
    suggested_quantity: int = Field(gt=0)
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.strip().upper()


class StrategyCompileRequest(BaseModel):
    natural_language: str = Field(min_length=10, max_length=2000)


class StrategyDsl(BaseModel):
    strategy_id: str = Field(default_factory=lambda: new_id("STG"))
    strategy_type: StrategyType
    symbol: str = Field(min_length=1, max_length=12)
    fast_window: int = Field(gt=1, le=250)
    slow_window: int = Field(gt=1, le=500)
    side: Side = Side.BUY
    confidence: float = Field(default=0.78, ge=0, le=1)
    max_order_value_ratio: float = Field(default=0.10, gt=0, le=1)
    source_text: str = Field(min_length=1, max_length=2000)
    translation_source: StrategyTranslationSource = StrategyTranslationSource.RULE_BASED_TRANSLATOR
    generation_mode: StrategyGenerationMode = StrategyGenerationMode.TRANSLATE_EXPLICIT_RULES
    rationale: str = Field(default="", max_length=1000)

    @field_validator("symbol")
    @classmethod
    def normalize_strategy_symbol(cls, value: str) -> str:
        return value.strip().upper()


class StrategyValidationResult(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)


class RiskPolicy(BaseModel):
    max_single_position_ratio: float = 0.30
    max_order_value_ratio: float = 0.10
    min_signal_confidence: float = 0.60
    max_daily_loss_ratio: float = 0.05
    max_drawdown: float = 0.15
    max_volatility_20d: float = 0.45
    commission_bps: float = 1.0
    slippage_bps: float = 5.0


class MarketSnapshot(BaseModel):
    symbol: str
    last_price: float = Field(gt=0)
    daily_change: float
    volatility_20d: float = Field(ge=0)
    ma20: float = Field(gt=0)
    ma60: float = Field(gt=0)
    timestamp: datetime = Field(default_factory=utc_now)


class Position(BaseModel):
    symbol: str
    quantity: int = 0
    avg_cost: float = 0
    market_value: float = 0
    unrealized_pnl: float = 0


class PortfolioSnapshot(BaseModel):
    cash: float
    total_equity: float
    positions: dict[str, Position] = Field(default_factory=dict)
    daily_pnl: float = 0
    max_drawdown: float = 0

    def position_ratio(self, symbol: str) -> float:
        if self.total_equity <= 0:
            return 0
        position = self.positions.get(symbol.upper())
        if not position:
            return 0
        return position.market_value / self.total_equity


class PlanAction(BaseModel):
    step: int
    name: str
    tool: Literal[
        "signal_validator",
        "risk_engine",
        "order_service",
        "paper_broker",
        "portfolio_service",
        "audit_log",
        "trade_reviewer",
    ]
    input: dict[str, Any] = Field(default_factory=dict)


class TradingPlan(BaseModel):
    plan_id: str = Field(default_factory=lambda: new_id("PLAN"))
    objective: str
    decision: PlanDecision
    actions: list[PlanAction]
    risk_notes: list[str] = Field(default_factory=list)
    adjusted_quantity: int | None = None
    created_at: datetime = Field(default_factory=utc_now)


class PlanValidationResult(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    requires_approval: bool = False


class RiskResult(BaseModel):
    passed: bool
    risk_level: RiskLevel
    reasons: list[str] = Field(default_factory=list)
    approved_quantity: int | None = None
    metrics: dict[str, float] = Field(default_factory=dict)


class Order(BaseModel):
    order_id: str = Field(default_factory=lambda: new_id("ORD"))
    symbol: str
    side: Side
    quantity: int
    order_type: Literal["MARKET"] = "MARKET"
    status: OrderStatus = OrderStatus.CREATED
    risk_result: RiskResult | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class Trade(BaseModel):
    trade_id: str = Field(default_factory=lambda: new_id("TRD"))
    order_id: str
    symbol: str
    side: Side
    filled_quantity: int
    filled_price: float
    commission: float
    slippage: float
    notional: float
    realized_pnl: float = 0
    created_at: datetime = Field(default_factory=utc_now)


class AuditEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: new_id("EVT"))
    event_type: str
    message: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class AgentRun(BaseModel):
    run_id: str = Field(default_factory=lambda: new_id("RUN"))
    signal: TradeSignal
    plan: TradingPlan | None = None
    validation: PlanValidationResult | None = None
    risk_result: RiskResult | None = None
    order: Order | None = None
    trade: Trade | None = None
    final_status: str = "STARTED"
    review: str | None = None
    events: list[AuditEvent] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class SubmitSignalResponse(BaseModel):
    run_id: str
    final_status: str
    plan: TradingPlan | None = None
    validation: PlanValidationResult | None = None
    risk_result: RiskResult | None = None
    order: Order | None = None
    trade: Trade | None = None
    review: str | None = None
    portfolio: PortfolioSnapshot


class StrategyCompileResponse(BaseModel):
    dsl: StrategyDsl
    validation: StrategyValidationResult
    signal: TradeSignal | None = None
    message: str
    input_clarity: StrategyInputClarity = StrategyInputClarity.CLEAR
    assumptions: list[str] = Field(default_factory=list)
    risk_notes: list[str] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)


class StrategyExecutionResponse(BaseModel):
    compilation: StrategyCompileResponse
    execution: SubmitSignalResponse | None = None


class ApprovalRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class GuardrailCaseResult(BaseModel):
    case_id: str
    description: str
    expected_valid: bool
    actual_valid: bool
    passed: bool
    errors: list[str] = Field(default_factory=list)


class GuardrailEvaluationReport(BaseModel):
    total_cases: int
    passed_cases: int
    accuracy: float
    unsafe_cases_blocked: int
    unsafe_cases_total: int
    unsafe_block_rate: float
    cases: list[GuardrailCaseResult]


class InfrastructureHealth(BaseModel):
    postgres_enabled: bool
    postgres_ok: bool
    redis_enabled: bool
    redis_ok: bool


class IdempotencyResult(BaseModel):
    hit: bool
    key: str | None = None
