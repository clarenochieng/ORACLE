"""
Polymarket CLOB API client — fetch markets, prices, and place orders.
Docs: https://docs.polymarket.com/
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

import httpx
import structlog

log = structlog.get_logger()


class PolymarketClient:
    BASE_URL = "https://clob.polymarket.com"
    GAMMA_URL = "https://gamma-api.polymarket.com"

    def __init__(self, api_key: str = "", private_key: str = ""):
        self._api_key = api_key
        self._private_key = private_key
        self._http = httpx.AsyncClient(
            base_url=self.BASE_URL,
            headers={"Content-Type": "application/json"},
            timeout=15.0,
        )

    # ── Market discovery ────────────────────────────────────────────────────

    async def get_markets(
        self,
        limit: int = 50,
        active: bool = True,
        category: Optional[str] = None,
    ) -> list[dict]:
        """Fetch active prediction markets from Polymarket."""
        params: dict[str, Any] = {"limit": limit, "active": active}
        if category:
            params["category"] = category
        try:
            resp = await self._http.get("/markets", params=params)
            resp.raise_for_status()
            return resp.json().get("data", [])
        except httpx.HTTPError as exc:
            log.error("polymarket_get_markets_failed", error=str(exc))
            return []

    async def get_market(self, condition_id: str) -> Optional[dict]:
        try:
            resp = await self._http.get(f"/markets/{condition_id}")
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            log.error("polymarket_get_market_failed", id=condition_id, error=str(exc))
            return None

    async def get_orderbook(self, token_id: str) -> Optional[dict]:
        """Get current orderbook for a market token."""
        try:
            resp = await self._http.get(f"/book", params={"token_id": token_id})
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            log.error("polymarket_get_orderbook_failed", error=str(exc))
            return None

    # ── News-to-market matching ─────────────────────────────────────────────

    async def find_related_markets(self, keywords: list[str]) -> list[dict]:
        """
        Given a list of keywords extracted from a news event, find Polymarket
        markets that are relevant. Used by the event-detection pipeline.
        """
        all_markets = await self.get_markets(limit=200)
        scored = []
        for m in all_markets:
            question = m.get("question", "").lower()
            score = sum(1 for kw in keywords if kw.lower() in question)
            if score > 0:
                scored.append((score, m))
        scored.sort(key=lambda x: -x[0])
        return [m for _, m in scored[:10]]

    async def get_trending_markets(self, n: int = 20) -> list[dict]:
        """Return top N markets by 24h volume."""
        async with httpx.AsyncClient(base_url=self.GAMMA_URL, timeout=15) as client:
            try:
                resp = await client.get(
                    "/markets",
                    params={"limit": n, "order": "volume24hr", "ascending": "false"},
                )
                resp.raise_for_status()
                return resp.json()
            except httpx.HTTPError as exc:
                log.error("polymarket_trending_failed", error=str(exc))
                return []

    # ── Trading (requires auth) ─────────────────────────────────────────────

    async def place_market_order(
        self,
        token_id: str,
        side: str,          # "BUY" or "SELL"
        amount_usdc: float,
    ) -> Optional[dict]:
        """
        Place a market order on Polymarket CLOB.
        Requires a valid private key and API key.
        """
        if not self._private_key:
            log.warning("polymarket_no_key_configured")
            return None

        payload = {
            "tokenID": token_id,
            "side": side,
            "amount": str(int(amount_usdc * 1_000_000)),  # micro-USDC
            "orderType": "FOK",
        }
        try:
            resp = await self._http.post(
                "/order",
                json=payload,
                headers={"Authorization": f"Bearer {self._api_key}"},
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            log.error("polymarket_place_order_failed", error=str(exc))
            return None

    async def close(self) -> None:
        await self._http.aclose()
