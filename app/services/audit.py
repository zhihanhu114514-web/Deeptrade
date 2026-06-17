from __future__ import annotations

from typing import Any

from app.models.schemas import AuditEvent
from app.services.repository import TradingRepository


class AuditLogService:
    def __init__(self, repository: TradingRepository) -> None:
        self.repository = repository

    def record(self, event_type: str, message: str, payload: dict[str, Any] | None = None) -> AuditEvent:
        return self.repository.save_event(AuditEvent(event_type=event_type, message=message, payload=payload or {}))
