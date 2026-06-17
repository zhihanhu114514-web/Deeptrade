from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Request

from app.agents.graph import trading_graph
from app.core.config import settings
from app.models.schemas import (
    AgentRun,
    ApprovalRequest,
    AuditEvent,
    GuardrailEvaluationReport,
    InfrastructureHealth,
    Order,
    PortfolioSnapshot,
    StrategyCompileRequest,
    StrategyCompileResponse,
    StrategyExecutionResponse,
    SubmitSignalResponse,
    Trade,
    TradeSignal,
    StrategyInputClarity,
)
from app.services.evaluation import GuardrailEvaluationService
from app.services.market_data import MarketDataService
from app.services.redis_governance import redis_governance
from app.services.repository import repository
from app.services.strategy_compiler import NaturalLanguageStrategyCompiler

router = APIRouter(prefix="/api/v1", tags=["trading-agent"])


@router.post("/signals", response_model=SubmitSignalResponse)
def submit_signal(request: Request, signal: TradeSignal, x_idempotency_key: str | None = Header(default=None)) -> SubmitSignalResponse:
    _enforce_rate_limit(request, f"signal:{signal.symbol}")
    if x_idempotency_key:
        cached = redis_governance.get_json(f"idempotency:{x_idempotency_key}")
        if cached:
            return SubmitSignalResponse.model_validate(cached)

    state = trading_graph.invoke({"signal": signal})
    response = _response_from_state(state)
    if x_idempotency_key:
        redis_governance.cache_json(f"idempotency:{x_idempotency_key}", response.model_dump(mode="json"), settings.idempotency_ttl_seconds)
    return response


@router.post("/strategies/compile", response_model=StrategyCompileResponse)
def compile_strategy(request: StrategyCompileRequest) -> StrategyCompileResponse:
    compiler = NaturalLanguageStrategyCompiler()
    clarity = compiler.intent_analyzer.classify(request.natural_language)
    if clarity == StrategyInputClarity.CLEAR:
        provisional_dsl = compiler.translator.translate_clear(request.natural_language)
    else:
        provisional_dsl, _, _, _ = compiler.translator.design_from_vague_idea(request.natural_language)
    market = MarketDataService().get_snapshot(provisional_dsl.symbol)
    return compiler.compile(request.natural_language, market, repository.portfolio())


@router.post("/strategies/compile-and-run", response_model=StrategyExecutionResponse)
def compile_and_run_strategy(request: Request, payload: StrategyCompileRequest, x_idempotency_key: str | None = Header(default=None)) -> StrategyExecutionResponse:
    _enforce_rate_limit(request, "strategy:compile-and-run")
    if x_idempotency_key:
        cached = redis_governance.get_json(f"idempotency:{x_idempotency_key}")
        if cached:
            return StrategyExecutionResponse.model_validate(cached)

    compilation = compile_strategy(payload)
    if not compilation.signal:
        response = StrategyExecutionResponse(compilation=compilation, execution=None)
    else:
        state = trading_graph.invoke({"signal": compilation.signal})
        response = StrategyExecutionResponse(compilation=compilation, execution=_response_from_state(state))

    if x_idempotency_key:
        redis_governance.cache_json(f"idempotency:{x_idempotency_key}", response.model_dump(mode="json"), settings.idempotency_ttl_seconds)
    return response


@router.post("/agent-runs/{run_id}/approve", response_model=SubmitSignalResponse)
def approve_agent_run(run_id: str, request: ApprovalRequest) -> SubmitSignalResponse:
    state = trading_graph.approve(run_id, request.note)
    if not state:
        raise HTTPException(status_code=404, detail="pending approval run not found")
    return _response_from_state(state)


@router.get("/approvals/pending", response_model=list[AgentRun])
def list_pending_approvals() -> list[AgentRun]:
    return repository.list_pending_approvals()


@router.post("/evaluations/guardrail", response_model=GuardrailEvaluationReport)
def run_guardrail_evaluation() -> GuardrailEvaluationReport:
    return GuardrailEvaluationService().run()


@router.get("/portfolio", response_model=PortfolioSnapshot)
def get_portfolio() -> PortfolioSnapshot:
    return repository.portfolio()


@router.get("/orders", response_model=list[Order])
def list_orders() -> list[Order]:
    return repository.list_orders()


@router.get("/trades", response_model=list[Trade])
def list_trades() -> list[Trade]:
    return repository.list_trades()


@router.get("/audit/events", response_model=list[AuditEvent])
def list_audit_events() -> list[AuditEvent]:
    return repository.list_events()


@router.get("/agent-runs", response_model=list[AgentRun])
def list_agent_runs() -> list[AgentRun]:
    return repository.list_runs()


@router.get("/infra/health", response_model=InfrastructureHealth)
def infrastructure_health() -> InfrastructureHealth:
    return InfrastructureHealth(
        postgres_enabled=repository.sql_enabled,
        postgres_ok=repository.postgres_ok(),
        redis_enabled=redis_governance.enabled(),
        redis_ok=redis_governance.ping(),
    )


def _response_from_state(state: dict) -> SubmitSignalResponse:
    return SubmitSignalResponse(
        run_id=state["run"].run_id,
        final_status=state["run"].final_status,
        plan=state.get("plan"),
        validation=state.get("validation"),
        risk_result=state.get("risk_result"),
        order=state.get("order"),
        trade=state.get("trade"),
        review=state.get("review"),
        portfolio=repository.portfolio(),
    )


def _enforce_rate_limit(request: Request, bucket: str) -> None:
    client_host = request.client.host if request.client else "unknown"
    key = f"rate:{client_host}:{bucket}"
    if not redis_governance.allow_request(key, settings.rate_limit_per_minute, 60):
        raise HTTPException(status_code=429, detail="rate limit exceeded")
