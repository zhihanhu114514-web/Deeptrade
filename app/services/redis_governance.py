from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

import redis
from redis import Redis

from app.core.config import settings


@dataclass
class MemoryRedisFallback:
    values: dict[str, tuple[str, float | None]] = field(default_factory=dict)
    counters: dict[str, tuple[int, float]] = field(default_factory=dict)

    def get(self, key: str) -> str | None:
        record = self.values.get(key)
        if not record:
            return None
        value, expires_at = record
        if expires_at and expires_at < time.time():
            self.values.pop(key, None)
            return None
        return value

    def setex(self, key: str, ttl: int, value: str) -> None:
        self.values[key] = (value, time.time() + ttl)

    def incr_with_window(self, key: str, window_seconds: int) -> int:
        now = time.time()
        count, expires_at = self.counters.get(key, (0, now + window_seconds))
        if expires_at < now:
            count, expires_at = 0, now + window_seconds
        count += 1
        self.counters[key] = (count, expires_at)
        return count


class RedisGovernanceService:
    """Redis-backed cache, idempotency and rate-limit service."""

    def __init__(self) -> None:
        self.client: Redis | None = None
        self.fallback = MemoryRedisFallback()
        if settings.redis_url:
            try:
                self.client = redis.from_url(settings.redis_url, decode_responses=True)
            except Exception:
                self.client = None

    def enabled(self) -> bool:
        return bool(settings.redis_url)

    def ping(self) -> bool:
        if not self.client:
            return False
        try:
            return bool(self.client.ping())
        except Exception:
            return False

    def cache_json(self, key: str, payload: dict[str, Any], ttl: int) -> None:
        value = json.dumps(payload, ensure_ascii=False)
        if self.client:
            try:
                self.client.set(key, value, ex=ttl)
                return
            except Exception:
                pass
        self.fallback.setex(key, ttl, value)

    def get_json(self, key: str) -> dict[str, Any] | None:
        value: str | None = None
        if self.client:
            try:
                value = self.client.get(key)
            except Exception:
                value = None
        if value is None:
            value = self.fallback.get(key)
        return json.loads(value) if value else None

    def allow_request(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        if self.client:
            try:
                count = self.client.incr(key)
                if count == 1:
                    self.client.expire(key, window_seconds)
                return int(count) <= limit
            except Exception:
                pass
        return self.fallback.incr_with_window(key, window_seconds) <= limit


redis_governance = RedisGovernanceService()
