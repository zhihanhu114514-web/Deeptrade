from __future__ import annotations

from app.models.schemas import AgentRun, OrderStatus


class TradeReviewer:
    def review(self, run: AgentRun) -> str:
        if run.validation and not run.validation.valid:
            return f"计划校验失败：{'; '.join(run.validation.errors)}。系统未进入交易执行阶段。"
        if run.risk_result and not run.risk_result.passed:
            return f"交易被风控拒绝：{'; '.join(run.risk_result.reasons)}。订单未提交，资金与持仓未发生变化。"
        if run.order and run.order.status == OrderStatus.FILLED and run.trade:
            adjusted = f" Planner 已将数量调整为 {run.plan.adjusted_quantity} 股。" if run.plan and run.plan.adjusted_quantity else ""
            return (
                f"{run.signal.symbol} {run.signal.side} 交易完成，成交数量 {run.trade.filled_quantity}，"
                f"成交价 {run.trade.filled_price:.2f}，手续费 {run.trade.commission:.2f}。"
                f"{adjusted}订单、成交、持仓和审计事件已持久化。"
            )
        if run.validation and run.validation.requires_approval:
            return "计划被标记为需要人工确认：系统已停止自动执行并等待审批。"
        return "Agent run 已结束，未产生可执行订单。"
