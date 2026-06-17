from __future__ import annotations

from app.core.config import settings
from app.models.schemas import MarketSnapshot
from app.services.redis_governance import redis_governance


class MarketDataService:
    """Deterministic market snapshots with Redis cache support."""

    _snapshots = {
        "AAPL": MarketSnapshot(symbol="AAPL", last_price=192.40, daily_change=0.012, volatility_20d=0.23, ma20=188.20, ma60=181.70),
        "MSFT": MarketSnapshot(symbol="MSFT", last_price=427.10, daily_change=0.008, volatility_20d=0.21, ma20=419.30, ma60=405.50),
        "NVDA": MarketSnapshot(symbol="NVDA", last_price=126.70, daily_change=0.028, volatility_20d=0.49, ma20=119.80, ma60=105.10),
        "SPY": MarketSnapshot(symbol="SPY", last_price=548.60, daily_change=0.004, volatility_20d=0.14, ma20=543.40, ma60=531.90),
        "QQQ": MarketSnapshot(symbol="QQQ", last_price=476.80, daily_change=0.006, volatility_20d=0.18, ma20=469.90, ma60=456.20),
    }

    def get_snapshot(self, symbol: str) -> MarketSnapshot:
        normalized = symbol.upper()
        cache_key = f"market:snapshot:{normalized}"
        cached = redis_governance.get_json(cache_key)
        if cached:
            return MarketSnapshot.model_validate(cached)

        snapshot = self._snapshots.get(
            normalized,
            MarketSnapshot(symbol=normalized, last_price=100.0, daily_change=0.0, volatility_20d=0.35, ma20=98.0, ma60=96.0),
        )
        redis_governance.cache_json(cache_key, snapshot.model_dump(mode="json"), settings.market_cache_ttl_seconds)
        return snapshot
