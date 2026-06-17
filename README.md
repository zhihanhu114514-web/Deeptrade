本项目基于 FastAPI、LangGraph、PostgreSQL、Redis 和 Python 构建了一个面向模拟交易的 Agentic Trading Execution Governance Platform。
系统支持清晰策略翻译、模糊投资想法生成候选策略、确定性信号生成、Plan-and-Execute 交易执行、交易前风控、人工审批、订单状态机、PostgreSQL 审计持久化、Redis 幂等限频和 Guardrail 评估。

本项目非AI股票预测, 而是试图让LLM 可以参与策略理解、候选策略生成、计划生成和解释复盘，但由于LLM幻觉等众所周知的原因, 因此所有资金相关动作都必须经过 DSL 校验、交易前风控等措施进行限制--当然这本身也是Harness Engineering的初衷, 即让LLM正确而最大限度地发挥其作用

