from __future__ import annotations

from copy import deepcopy
from threading import RLock

from app.db.models import AgentRunRecord, AuditEventRecord, OrderRecord, PositionRecord, TradeRecord
from app.db.session import database_enabled, init_db, ping_db, session_scope
from app.models.schemas import AgentRun, AuditEvent, Order, Position, PortfolioSnapshot, Trade, utc_now


class TradingRepository:
    """Repository with in-memory working state and optional PostgreSQL persistence."""

    def __init__(self) -> None:
        self._lock = RLock()
        self.sql_enabled = database_enabled()
        if self.sql_enabled:
            init_db()
        self.cash = 100_000.0
        self.daily_pnl = 0.0
        self.max_drawdown = 0.0
        self.positions: dict[str, Position] = {
            "AAPL": Position(symbol="AAPL", quantity=20, avg_cost=180.0, market_value=3_848.0, unrealized_pnl=248.0),
            "SPY": Position(symbol="SPY", quantity=15, avg_cost=530.0, market_value=8_229.0, unrealized_pnl=279.0),
        }
        self.orders: dict[str, Order] = {}
        self.trades: dict[str, Trade] = {}
        self.events: list[AuditEvent] = []
        self.runs: dict[str, AgentRun] = {}
        self.pending_states: dict[str, dict] = {}
        self.persist_positions()

    def postgres_ok(self) -> bool:
        return ping_db() if self.sql_enabled else False

    def portfolio(self) -> PortfolioSnapshot:
        with self._lock:
            positions = deepcopy(self.positions)
            total_equity = self.cash + sum(position.market_value for position in positions.values())
            return PortfolioSnapshot(
                cash=self.cash,
                total_equity=total_equity,
                positions=positions,
                daily_pnl=self.daily_pnl,
                max_drawdown=self.max_drawdown,
            )

    def save_order(self, order: Order) -> Order:
        with self._lock:
            self.orders[order.order_id] = order
            if self.sql_enabled:
                with session_scope() as session:
                    session.merge(
                        OrderRecord(
                            order_id=order.order_id,
                            symbol=order.symbol,
                            side=order.side,
                            quantity=order.quantity,
                            order_type=order.order_type,
                            status=order.status,
                            risk_result=order.risk_result.model_dump(mode="json") if order.risk_result else None,
                            created_at=order.created_at,
                            updated_at=utc_now(),
                        )
                    )
            return order

    def save_trade(self, trade: Trade) -> Trade:
        with self._lock:
            self.trades[trade.trade_id] = trade
            if self.sql_enabled:
                with session_scope() as session:
                    session.merge(
                        TradeRecord(
                            trade_id=trade.trade_id,
                            order_id=trade.order_id,
                            symbol=trade.symbol,
                            side=trade.side,
                            filled_quantity=trade.filled_quantity,
                            filled_price=trade.filled_price,
                            commission=trade.commission,
                            slippage=trade.slippage,
                            notional=trade.notional,
                            realized_pnl=trade.realized_pnl,
                            created_at=trade.created_at,
                        )
                    )
            return trade

    def save_event(self, event: AuditEvent) -> AuditEvent:
        with self._lock:
            self.events.append(event)
            if self.sql_enabled:
                with session_scope() as session:
                    session.merge(
                        AuditEventRecord(
                            event_id=event.event_id,
                            event_type=event.event_type,
                            message=event.message,
                            payload=event.payload,
                            created_at=event.created_at,
                        )
                    )
            return event

    def save_run(self, run: AgentRun) -> AgentRun:
        with self._lock:
            self.runs[run.run_id] = run
            if self.sql_enabled:
                with session_scope() as session:
                    session.merge(
                        AgentRunRecord(
                            run_id=run.run_id,
                            signal=run.signal.model_dump(mode="json"),
                            plan=run.plan.model_dump(mode="json") if run.plan else None,
                            validation=run.validation.model_dump(mode="json") if run.validation else None,
                            risk_result=run.risk_result.model_dump(mode="json") if run.risk_result else None,
                            order_payload=run.order.model_dump(mode="json") if run.order else None,
                            trade_payload=run.trade.model_dump(mode="json") if run.trade else None,
                            final_status=run.final_status,
                            review=run.review,
                            events=[event.model_dump(mode="json") for event in run.events],
                            created_at=run.created_at,
                        )
                    )
            return run

    def persist_positions(self) -> None:
        if not self.sql_enabled:
            return
        with session_scope() as session:
            for position in self.positions.values():
                session.merge(
                    PositionRecord(
                        symbol=position.symbol,
                        quantity=position.quantity,
                        avg_cost=position.avg_cost,
                        market_value=position.market_value,
                        unrealized_pnl=position.unrealized_pnl,
                        updated_at=utc_now(),
                    )
                )

    def save_pending_state(self, run_id: str, state: dict) -> None:
        with self._lock:
            self.pending_states[run_id] = state

    def pop_pending_state(self, run_id: str) -> dict | None:
        with self._lock:
            return self.pending_states.pop(run_id, None)

    def list_pending_approvals(self) -> list[AgentRun]:
        with self._lock:
            return [self.runs[run_id] for run_id in self.pending_states if run_id in self.runs]

    def list_orders(self) -> list[Order]:
        with self._lock:
            return list(self.orders.values())

    def list_trades(self) -> list[Trade]:
        with self._lock:
            return list(self.trades.values())

    def list_events(self) -> list[AuditEvent]:
        with self._lock:
            return list(self.events)

    def list_runs(self) -> list[AgentRun]:
        with self._lock:
            return list(self.runs.values())


repository = TradingRepository()
