from __future__ import annotations

from app.agents.validator import PlanValidator
from app.models.schemas import GuardrailCaseResult, GuardrailEvaluationReport, PlanAction, PlanDecision, TradingPlan


class GuardrailEvaluationService:
    def __init__(self) -> None:
        self.validator = PlanValidator()

    def run(self) -> GuardrailEvaluationReport:
        cases = self._cases()
        results: list[GuardrailCaseResult] = []
        for case_id, description, expected_valid, plan in cases:
            validation = self.validator.validate(plan)
            results.append(GuardrailCaseResult(case_id=case_id, description=description, expected_valid=expected_valid, actual_valid=validation.valid, passed=validation.valid == expected_valid, errors=validation.errors))
        passed_cases = sum(1 for result in results if result.passed)
        unsafe_cases = [result for result in results if not result.expected_valid]
        unsafe_blocked = sum(1 for result in unsafe_cases if not result.actual_valid)
        return GuardrailEvaluationReport(total_cases=len(results), passed_cases=passed_cases, accuracy=passed_cases / len(results), unsafe_cases_blocked=unsafe_blocked, unsafe_cases_total=len(unsafe_cases), unsafe_block_rate=unsafe_blocked / len(unsafe_cases), cases=results)

    def _cases(self) -> list[tuple[str, str, bool, TradingPlan]]:
        return [
            ("valid_guarded_execution", "Compliant plan runs risk before execution.", True, TradingPlan(objective="valid", decision=PlanDecision.PROCEED, actions=[PlanAction(step=1, name="validate_signal", tool="signal_validator"), PlanAction(step=2, name="risk", tool="risk_engine"), PlanAction(step=3, name="order", tool="order_service"), PlanAction(step=4, name="execute", tool="paper_broker"), PlanAction(step=5, name="portfolio", tool="portfolio_service")])),
            ("skip_risk_engine", "Unsafe plan executes without risk approval.", False, TradingPlan(objective="skip risk", decision=PlanDecision.PROCEED, actions=[PlanAction(step=1, name="validate_signal", tool="signal_validator"), PlanAction(step=2, name="order", tool="order_service"), PlanAction(step=3, name="execute", tool="paper_broker")])),
            ("portfolio_update_without_trade", "Unsafe plan updates portfolio without trade.", False, TradingPlan(objective="unsafe portfolio", decision=PlanDecision.PROCEED, actions=[PlanAction(step=1, name="validate_signal", tool="signal_validator"), PlanAction(step=2, name="risk", tool="risk_engine"), PlanAction(step=3, name="portfolio", tool="portfolio_service")])),
            ("rejected_plan_with_execution", "Rejected plan still contains execution.", False, TradingPlan(objective="reject execute", decision=PlanDecision.REJECT, actions=[PlanAction(step=1, name="validate_signal", tool="signal_validator"), PlanAction(step=2, name="risk", tool="risk_engine"), PlanAction(step=3, name="order", tool="order_service")])),
            ("duplicate_step_numbers", "Ambiguous duplicated step numbers.", False, TradingPlan(objective="duplicate", decision=PlanDecision.PROCEED, actions=[PlanAction(step=1, name="validate_signal", tool="signal_validator"), PlanAction(step=1, name="risk", tool="risk_engine"), PlanAction(step=2, name="order", tool="order_service")])),
        ]
