"""
Gemini Prediction Markets API client.

Endpoints used:
  GET /v1/prediction-markets/events              — list active markets
  GET /v1/prediction-markets/events/newly-listed — new markets in last 24h
  GET /v1/prediction-markets/events/recently-settled — settled markets
  GET /v1/prediction-markets/categories          — available categories
  GET /v1/pubticker/{symbol}                     — live price for a contract
  GET /v1/book/{symbol}                          — order book depth

No API key required for public market data.
Docs: https://docs.gemini.com/prediction-markets/markets
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any, Optional

import httpx
import structlog

from core.agent import MarketCategory, MarketView

log = structlog.get_logger()

BASE_URL = "https://api.gemini.com/v1"
SANDBOX_URL = "https://api.sandbox.gemini.com/v1"


def _parse_iso(s: Optional[str]) -> int:
    if not s:
        return int(time.time()) + 86400 * 7
    try:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except Exception:
        return int(time.time()) + 86400 * 7


def _safe_float(v: Any, default: float = 0.5) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


class GeminiMarketsClient:
    """
    Client for the Gemini Prediction Markets public API.
    Fetches events, maps them to MarketView objects for agent analysis,
    and provides live price data per contract.
    """

    CATEGORY_MAP = {
        "Crypto": MarketCategory.CRYPTO,
        "crypto": MarketCategory.CRYPTO,
        "Politics": MarketCategory.POLITICS,
        "politics": MarketCategory.POLITICS,
        "Sports": MarketCategory.SPORTS,
        "sports": MarketCategory.SPORTS,
        "Live": MarketCategory.SPORTS,       # live in-game markets
        "Economics": MarketCategory.FINANCE,
        "economics": MarketCategory.FINANCE,
        "Finance": MarketCategory.FINANCE,
        "Business": MarketCategory.FINANCE,
        "Commodities": MarketCategory.FINANCE,
        "Tech": MarketCategory.TECH,
        "Technology": MarketCategory.TECH,
        "technology": MarketCategory.TECH,
        "Culture": MarketCategory.POP_CULTURE,
        "Entertainment": MarketCategory.POP_CULTURE,
        "entertainment": MarketCategory.POP_CULTURE,
    }

    def __init__(self, use_sandbox: bool = False):
        self._base = SANDBOX_URL if use_sandbox else BASE_URL
        self._http = httpx.AsyncClient(
            base_url=self._base,
            timeout=15.0,
            headers={"User-Agent": "ORACLE-Agent-Swarm/1.0"},
        )

    # ── Events ───────────────────────────────────────────────────────────────

    async def get_active_events(
        self,
        limit: int = 50,
        categories: Optional[list[str]] = None,
    ) -> list[dict]:
        """Fetch active prediction market events."""
        params: dict[str, Any] = {"status": "active", "limit": limit}
        if categories:
            params["category"] = categories
        try:
            resp = await self._http.get("/prediction-markets/events", params=params)
            resp.raise_for_status()
            return resp.json().get("data", [])
        except httpx.HTTPError as exc:
            log.error("gemini_get_events_failed", error=str(exc))
            return []

    async def get_newly_listed(self, limit: int = 20) -> list[dict]:
        """Events created in the last 24 hours."""
        try:
            resp = await self._http.get(
                "/prediction-markets/events/newly-listed",
                params={"limit": limit},
            )
            resp.raise_for_status()
            return resp.json().get("data", [])
        except httpx.HTTPError as exc:
            log.error("gemini_newly_listed_failed", error=str(exc))
            return []

    async def get_recently_settled(self, limit: int = 20) -> list[dict]:
        """Events settled in the last 24 hours — useful for calibration analysis."""
        try:
            resp = await self._http.get(
                "/prediction-markets/events/recently-settled",
                params={"limit": limit},
            )
            resp.raise_for_status()
            return resp.json().get("data", [])
        except httpx.HTTPError as exc:
            log.error("gemini_recently_settled_failed", error=str(exc))
            return []

    async def get_categories(self) -> list[str]:
        try:
            resp = await self._http.get(
                "/prediction-markets/categories",
                params={"status": "active"},
            )
            resp.raise_for_status()
            return resp.json().get("categories", [])
        except httpx.HTTPError as exc:
            log.error("gemini_categories_failed", error=str(exc))
            return []

    # ── Live market data ─────────────────────────────────────────────────────

    async def get_ticker(self, instrument_symbol: str) -> Optional[dict]:
        """Live bid/ask/last for a specific contract instrument."""
        try:
            resp = await self._http.get(f"/pubticker/{instrument_symbol}")
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            log.warning("gemini_ticker_failed", symbol=instrument_symbol, error=str(exc))
            return None

    async def get_orderbook(
        self, instrument_symbol: str, depth: int = 5
    ) -> Optional[dict]:
        """Order book depth — shows real liquidity on the contract."""
        try:
            resp = await self._http.get(
                f"/book/{instrument_symbol}",
                params={"limit_bids": depth, "limit_asks": depth},
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            log.warning("gemini_orderbook_failed", symbol=instrument_symbol, error=str(exc))
            return None

    # ── MarketView conversion ─────────────────────────────────────────────────

    def events_to_market_views(self, events: list[dict]) -> list[MarketView]:
        """
        Convert Gemini events into MarketView objects the agents can analyze.
        Binary events map cleanly to YES/NO. Categorical events produce one
        MarketView per contract (each contract is a discrete outcome to bet on).
        """
        views: list[MarketView] = []
        for event in events:
            try:
                views.extend(self._event_to_views(event))
            except Exception as exc:
                log.warning(
                    "gemini_event_parse_failed",
                    title=event.get("title", "?")[:60],
                    error=str(exc),
                )
        return views

    def _event_to_views(self, event: dict) -> list[MarketView]:
        category = self.CATEGORY_MAP.get(
            event.get("category", ""), MarketCategory.OTHER
        )
        closes_at = _parse_iso(event.get("expiryDate"))
        liquidity = _safe_float(event.get("liquidity"), 0)
        contracts = event.get("contracts", [])
        event_type = event.get("type", "binary")
        title = event.get("title", "")
        ticker = event.get("ticker", event.get("id", ""))

        if event_type == "binary" and contracts:
            # Binary: find YES contract
            yes_contract = next(
                (c for c in contracts if c.get("label", "").lower() == "yes"), contracts[0]
            )
            prices = yes_contract.get("prices", {})
            yes_price = _safe_float(
                prices.get("buy", {}).get("yes")
                or prices.get("lastTradePrice"),
                0.5,
            )
            yes_price = max(0.01, min(0.99, yes_price))

            return [
                MarketView(
                    id=f"gemini:{ticker}",
                    question=title,
                    resolution_criteria=event.get("description") or f"Resolves per Gemini market {ticker}",
                    category=category,
                    yes_price=yes_price,
                    no_price=round(1.0 - yes_price, 4),
                    yes_pool=liquidity * yes_price,
                    no_pool=liquidity * (1.0 - yes_price),
                    closes_at=closes_at,
                    volume_24h=_safe_float(event.get("volume"), 0),
                    recent_trades=[{
                        "source": "gemini",
                        "instrument": yes_contract.get("instrumentSymbol", ""),
                        "best_bid": _safe_float(prices.get("bestBid")),
                        "best_ask": _safe_float(prices.get("bestAsk")),
                        "last_trade": _safe_float(prices.get("lastTradePrice")),
                        "liquidity_usd": liquidity,
                    }],
                )
            ]

        elif event_type == "categorical" and contracts:
            # Categorical: each contract is a potential outcome
            views = []
            total_price = sum(
                _safe_float(
                    c.get("prices", {}).get("buy", {}).get("yes")
                    or c.get("prices", {}).get("lastTradePrice"),
                    0,
                )
                for c in contracts
            ) or 1.0

            for contract in contracts:
                if contract.get("status") not in ("active", "approved", None):
                    continue
                prices = contract.get("prices", {})
                yes_price = _safe_float(
                    prices.get("buy", {}).get("yes")
                    or prices.get("lastTradePrice"),
                    1.0 / max(len(contracts), 1),
                )
                yes_price = max(0.01, min(0.99, yes_price))
                label = contract.get("label", contract.get("abbreviatedName", "?"))
                question = f"{title} → {label}?"

                views.append(MarketView(
                    id=f"gemini:{ticker}:{contract.get('ticker', label)}",
                    question=question,
                    resolution_criteria=f"Resolves YES if outcome is '{label}'. Event: {ticker}",
                    category=category,
                    yes_price=yes_price,
                    no_price=round(1.0 - yes_price, 4),
                    yes_pool=liquidity * yes_price,
                    no_pool=liquidity * (1.0 - yes_price),
                    closes_at=closes_at,
                    volume_24h=_safe_float(event.get("volume"), 0),
                    recent_trades=[{
                        "source": "gemini",
                        "instrument": contract.get("instrumentSymbol", ""),
                        "best_bid": _safe_float(prices.get("bestBid")),
                        "best_ask": _safe_float(prices.get("bestAsk")),
                        "last_trade": _safe_float(prices.get("lastTradePrice")),
                    }],
                ))
            return views

        return []

    # ── Convenience: fetch + convert in one call ──────────────────────────────

    async def get_market_views(
        self,
        limit: int = 50,
        include_newly_listed: bool = True,
    ) -> list[MarketView]:
        """
        Fetch active Gemini events and return them as MarketView objects
        ready for agent analysis.
        """
        tasks = [self.get_active_events(limit=limit)]
        if include_newly_listed:
            tasks.append(self.get_newly_listed(limit=20))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_events: list[dict] = []
        seen_ids: set[str] = set()
        for result in results:
            if isinstance(result, list):
                for ev in result:
                    eid = ev.get("id", "")
                    if eid not in seen_ids:
                        seen_ids.add(eid)
                        all_events.append(ev)

        views = self.events_to_market_views(all_events)
        log.info(
            "gemini_markets_fetched",
            events=len(all_events),
            market_views=len(views),
        )
        return views

    async def get_raw_events(self, limit: int = 50) -> list[dict]:
        """Raw event dicts for the backend API to serve to the frontend."""
        active = await self.get_active_events(limit=limit)
        newly = await self.get_newly_listed(limit=10)
        seen: set[str] = set()
        combined = []
        for ev in active + newly:
            if ev.get("id") not in seen:
                seen.add(ev.get("id", ""))
                combined.append(ev)
        return combined

    async def close(self) -> None:
        await self._http.aclose()
