"""
Manifold Markets API + WebSocket client.
Docs: https://docs.manifold.markets/api

- Reading markets/bets: fully public, no key needed
- Placing bets / creating markets: requires API key from manifold.markets/profile
- WebSocket: real-time global bet stream (no auth needed)
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Callable, Optional

import httpx
import structlog

log = structlog.get_logger()

BASE_URL  = "https://api.manifold.markets"
WS_URL    = "wss://api.manifold.markets/ws"


class ManifoldClient:
    def __init__(self, api_key: str = ""):
        # Reading is fully public. Key only needed for betting/creating markets.
        self._api_key = api_key
        self._auth_headers = {"Authorization": f"Key {api_key}"} if api_key else {}
        self._http = httpx.AsyncClient(base_url=BASE_URL, timeout=15.0)

    # ── Market discovery ────────────────────────────────────────────────────

    async def get_markets(
        self,
        limit: int = 50,
        sort: str = "24-hour-vol",   # most active markets first
        min_liquidity: int = 50,
    ) -> list[dict]:
        """Fetch open binary markets sorted by 24h volume."""
        try:
            resp = await self._http.get(
                "/v0/search-markets",
                params={
                    "limit": limit,
                    "sort": sort,
                    "contractType": "BINARY",
                    "filter": "open",
                    "liquidity": min_liquidity,
                },
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            log.error("manifold_get_markets_failed", error=str(exc))
            return []

    async def get_market(self, market_id: str) -> Optional[dict]:
        try:
            resp = await self._http.get(f"/v0/market/{market_id}")
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            log.error("manifold_get_market_failed", id=market_id, error=str(exc))
            return None

    async def search_markets(self, query: str, limit: int = 10) -> list[dict]:
        """Find markets related to a news event keyword."""
        try:
            resp = await self._http.get(
                "/v0/search-markets",
                params={
                    "term": query,
                    "limit": limit,
                    "contractType": "BINARY",
                    "filter": "open",
                },
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            log.error("manifold_search_failed", query=query, error=str(exc))
            return []

    async def get_bets(self, market_id: str, limit: int = 20) -> list[dict]:
        """Recent bets on a market — useful for momentum signals."""
        try:
            resp = await self._http.get(
                "/v0/bets",
                params={"contractId": market_id, "limit": limit},
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            log.error("manifold_get_bets_failed", error=str(exc))
            return []

    # ── Betting ─────────────────────────────────────────────────────────────

    async def place_bet(
        self,
        market_id: str,
        outcome: str,   # "YES" or "NO"
        amount: int,    # mana amount (integer)
        limit_prob: Optional[float] = None,
    ) -> Optional[dict]:
        """
        Place a real bet on Manifold. Requires MANIFOLD_API_KEY.
        amount is in mana (M$). Start small — M$10 is fine for demo.
        """
        if not self._api_key:
            log.warning("manifold_no_api_key_for_bet")
            return None

        payload: dict[str, Any] = {
            "contractId": market_id,
            "outcome": outcome,
            "amount": amount,
        }
        if limit_prob is not None:
            payload["limitProb"] = round(limit_prob, 2)

        try:
            resp = await self._http.post(
                "/v0/bet",
                json=payload,
                headers=self._auth_headers,
            )
            resp.raise_for_status()
            result = resp.json()
            log.info(
                "manifold_bet_placed",
                market=market_id,
                outcome=outcome,
                amount=amount,
                prob_after=result.get("probAfter"),
            )
            return result
        except httpx.HTTPError as exc:
            log.error("manifold_place_bet_failed", error=str(exc))
            return None

    # ── Market creation ─────────────────────────────────────────────────────

    async def create_market(
        self,
        question: str,
        description: str,
        initial_prob: int = 50,         # 1-99
        close_time_ms: Optional[int] = None,
        group_ids: Optional[list[str]] = None,
    ) -> Optional[dict]:
        """
        Create a real binary market on Manifold. Costs M$50 mana.
        Requires MANIFOLD_API_KEY.
        close_time_ms: unix timestamp in MILLISECONDS (Manifold standard).
        """
        if not self._api_key:
            log.warning("manifold_no_api_key_for_create")
            return None

        if close_time_ms is None:
            close_time_ms = int((time.time() + 86400 * 7) * 1000)  # 7 days default

        payload: dict[str, Any] = {
            "outcomeType": "BINARY",
            "question": question[:240],
            "descriptionMarkdown": description[:1000],
            "initialProb": max(1, min(99, initial_prob)),
            "closeTime": close_time_ms,
            "liquidityTier": 0,   # Manifold API v2 required field (0 = lowest tier)
        }
        if group_ids:
            payload["groupIds"] = group_ids

        try:
            resp = await self._http.post(
                "/v0/market",
                json=payload,
                headers=self._auth_headers,
            )
            if not resp.is_success:
                try:
                    body = resp.json()
                except Exception:
                    body = resp.text[:300]
                log.error(
                    "manifold_create_market_failed",
                    status=resp.status_code,
                    body=body,
                    question=question[:80],
                )
                return None
            result = resp.json()
            log.info(
                "manifold_market_created",
                question=question[:60],
                id=result.get("id"),
                url=result.get("url"),
            )
            return result
        except httpx.HTTPError as exc:
            log.error("manifold_create_market_failed", error=str(exc))
            return None

    # ── Real-time WebSocket ──────────────────────────────────────────────────

    async def stream_global_bets(
        self,
        on_bet: Callable[[dict], None],
    ) -> None:
        """
        Subscribe to global/new-bet via Manifold WebSocket.
        Calls on_bet(bet_data) for every new bet placed on the platform.
        Reconnects automatically on disconnect.
        """
        import ssl
        import websockets  # type: ignore[import]

        # On macOS the default SSL context may not have the system CA bundle.
        # Use an unverified context for the WebSocket stream (it's just bet data).
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE

        txid = 0

        while True:
            try:
                async with websockets.connect(WS_URL, ping_interval=30, ssl=ssl_ctx) as ws:
                    log.info("manifold_ws_connected")

                    # Subscribe to all new bets globally
                    await ws.send(json.dumps({
                        "type": "subscribe",
                        "txid": txid,
                        "topics": ["global/new-bet"],
                    }))
                    txid += 1

                    async for raw in ws:
                        try:
                            msg = json.loads(raw)
                            if msg.get("type") == "broadcast" and msg.get("topic") == "global/new-bet":
                                on_bet(msg.get("data", {}))
                        except (json.JSONDecodeError, KeyError):
                            pass

            except Exception as exc:
                log.warning("manifold_ws_disconnected", error=str(exc))
                await asyncio.sleep(5)  # reconnect after 5s

    async def close(self) -> None:
        await self._http.aclose()
