from __future__ import annotations

from langgraph.graph import END, StateGraph

from app.agents.planner import TradingPlanner
from app.agents.state import TradingAgentState
from app.agents.validator import PlanValidator
from app.models.schemas import AgentRun, PlanDecision, RiskPolicy
from app.services.audit import AuditLogService
from app.services.market_data import MarketDataService
from app.services.order_service import OrderService
from app.services.paper_broker import PaperBroker
from app.services.portfolio_service import PortfolioService
from app.services.repository import repository
from app.services.reviewer import TradeReviewer
from app.services.risk_engine import RiskEngine


class TradingExecutionGraph:
    def __init__(self) -> None:
        self.market_data = MarketDataService()
        self.planner = TradingPlanner()
        self.validator = PlanValidator()
        self.risk_engine = RiskEngine()
        self.audit = AuditLogService(repository)
        self.order_service = OrderService(repository)
        self.paper_broker = PaperBroker(repository)
        self.portfolio_service = PortfolioService(repository)
        self.reviewer = TradeReviewer()
        self.graph = self._build_graph()

    def invoke(self, state: TradingAgentState) -> TradingAgentState:
        return self.graph.invoke(state)

    def approve(self, run_id: str, note: str | None = None) -> TradingAgentState | None:
        state = repository.pop_pending_state(run_id)
        if not state:
            return None
        state["approved_by_human"] = True
        state["approval_note"] = note or "approved"
        self._record(state, "HUMAN_APPROVED", "human approval received for suspended trading plan", {"note": state["approval_note"]})
        state = self._execute(state)
        state = self._review(state)
        state = self._persist(state)
        return state

    def _build_graph(self):
        builder = StateGraph(TradingAgentState)
        builder.add_node("load_context", self._load_context)
        builder.add_node("plan", self._plan)
        builder.add_node("validate_plan", self._validate_plan)
        builder.add_node("execute", self._execute)
        builder.add_node("review", self._review)
        builder.add_node("persist", self._persist)
        builder.set_entry_point("load_context")
        builder.add_edge("load_context", "plan")
        builder.add_edge("plan", "validate_plan")
        builder.add_conditional_edges("validate_plan", self._route_after_validation, {"execute": "execute", "review": "review"})
        builder.add_edge("execute", "review")
        builder.add_edge("review", "persist")
        builder.add_edge("persist", END)
        return builder.compile()

    def _record(self, state: TradingAgentState, event_type: str, message: str, payload: dict | None = None) -> None:
        event = self.audit.record(event_type, message, payload)
        state["run"].events.append(event)

    def _load_context(self, state: TradingAgentState) -> TradingAgentState:
        signal = state["signal"]
        state["policy"] = state.get("policy") or RiskPolicy()
        state["market"] = self.market_data.get_snapshot(signal.symbol)
        state["portfolio"] = repository.portfolio()
        state["run"] = AgentRun(signal=signal)
        state["final_status"] = "CONTEXT_LOADED"
        self._record(state, "SIGNAL_RECEIVED", f"received {signal.side} signal for {signal.symbol}", signal.model_dump(mode="json"))
        return state

    def _plan(self, state: TradingAgentState) -> TradingAgentState:
        plan = self.planner.create_plan(state["signal"], state["market"], state["portfolio"], state["policy"])
        state["plan"] = plan
        state["run"].plan = plan
        state["final_status"] = "PLAN_GENERATED"
        self._record(state, "PLAN_GENERATED", f"planner generated {plan.decision} plan", plan.model_dump(mode="json"))
        return state

    def _validate_plan(self, state: TradingAgentState) -> TradingAgentState:
        validation = self.validator.validate(state["plan"])
        state["validation"] = validation
        state["run"].validation = validation
        state["final_status"] = "PLAN_VALIDATED" if validation.valid else "PLAN_INVALID"
        self._record(state, "PLAN_VALIDATED", "plan guardrail validation completed", validation.model_dump(mode="json"))
        return state

    def _route_after_validation(self, state: TradingAgentState) -> str:
        validation = state["validation"]
        plan = state["plan"]
        if not validation.valid or plan.decision == PlanDecision.REJECT:
            return "review"
        if validation.requires_approval and not state.get("approved_by_human", False):
            return "review"
        return "execute"

    def _execute(self, state: TradingAgentState) -> TradingAgentState:
        signal = state["signal"]
        quantity = state["plan"].adjusted_quantity or signal.suggested_quantity
        risk = self.risk_engine.evaluate(signal, state["market"], repository.portfolio(), state["policy"], quantity)
        state["risk_result"] = risk
        state["run"].risk_result = risk
        self._record(state, "RISK_CHECKED", "pre-trade risk engine completed", risk.model_dump(mode="json"))
        if not risk.passed or not risk.approved_quantity:
            state["final_status"] = "REJECTED_BY_RISK"
            return state

        order = self.order_service.create_order(signal.symbol, signal.side, risk.approved_quantity, risk)
        state["order"] = order
        state["run"].order = order
        self._record(state, "ORDER_CREATED", f"created order {order.order_id}", order.model_dump(mode="json"))
        order = self.order_service.mark_submitted(order)
        self._record(state, "ORDER_SUBMITTED", f"submitted order {order.order_id}", order.model_dump(mode="json"))
        trade = self.paper_broker.execute_market_order(order, state["market"], state["policy"])
        self.portfolio_service.apply_trade(trade)
        order = self.order_service.mark_filled(order)
        state["order"] = order
        state["trade"] = trade
        state["portfolio"] = repository.portfolio()
        state["run"].order = order
        state["run"].trade = trade
        state["final_status"] = "FILLED"
        self._record(state, "ORDER_FILLED", f"filled order {order.order_id}", trade.model_dump(mode="json"))
        self._record(state, "PORTFOLIO_UPDATED", "portfolio updated from trade result", state["portfolio"].model_dump(mode="json"))
        return state

    def _review(self, state: TradingAgentState) -> TradingAgentState:
        if state.get("final_status") == "PLAN_VALIDATED" and state["validation"].requires_approval and not state.get("approved_by_human", False):
            state["final_status"] = "HELD_FOR_APPROVAL"
        elif state.get("plan") and state["plan"].decision == PlanDecision.REJECT:
            state["final_status"] = "REJECTED_BY_PLANNER"
        state["run"].final_status = state.get("final_status", "ENDED")
        review = self.reviewer.review(state["run"])
        state["review"] = review
        state["run"].review = review
        self._record(state, "REVIEW_GENERATED", "trade reviewer generated final explanation", {"review": review})
        return state

    def _persist(self, state: TradingAgentState) -> TradingAgentState:
        state["run"].final_status = state.get("final_status", "ENDED")
        repository.save_run(state["run"])
        if state["run"].final_status == "HELD_FOR_APPROVAL":
            repository.save_pending_state(state["run"].run_id, state)
        return state


trading_graph = TradingExecutionGraph()
