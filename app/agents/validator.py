from __future__ import annotations

from app.models.schemas import PlanDecision, PlanValidationResult, TradingPlan


class PlanValidator:
    required_prefix = ["signal_validator", "risk_engine"]
    execution_tools = {"order_service", "paper_broker", "portfolio_service"}

    def validate(self, plan: TradingPlan) -> PlanValidationResult:
        errors: list[str] = []
        tools = [action.tool for action in sorted(plan.actions, key=lambda action: action.step)]
        if len(set(action.step for action in plan.actions)) != len(plan.actions):
            errors.append("plan contains duplicated step numbers")
        if tools[:2] != self.required_prefix:
            errors.append("plan must validate signal and run risk_engine before any execution tool")
        if "paper_broker" in tools and "order_service" not in tools:
            errors.append("plan cannot execute a trade without creating an order")
        if "portfolio_service" in tools and "paper_broker" not in tools:
            errors.append("portfolio update must be based on an executed trade")
        if plan.decision == PlanDecision.REJECT and any(tool in self.execution_tools for tool in tools):
            errors.append("rejected plans cannot contain execution tools")
        if any(tool in self.execution_tools for tool in tools):
            risk_step = tools.index("risk_engine") if "risk_engine" in tools else -1
            first_execution_step = min(tools.index(tool) for tool in tools if tool in self.execution_tools)
            if risk_step == -1 or first_execution_step < risk_step:
                errors.append("execution tools cannot run before risk_engine")
        return PlanValidationResult(valid=not errors, errors=errors, requires_approval=plan.decision.name == "REQUIRE_APPROVAL")
