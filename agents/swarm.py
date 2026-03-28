"""
AgentSwarm — orchestrates all agents, routes markets to them, and
pushes activity events directly to the backend API (no Redis required).
"""

from __future__ import annotations

import asyncio
import json
import random
import time
from typing import Optional, TYPE_CHECKING

import httpx
import structlog

from core.agent import Agent, AgentConfig, MarketView, Personality
from core.llm import LLMClient
from core.personalities import (
    ContrarianAgent,
    InsiderAgent,
    QuantAgent,
    RandomWalkerAgent,
    SentimentAgent,
)
from integrations.filecoin import FilecoinStorage
from integrations.gemini import GeminiMarketsClient
from integrations.manifold import ManifoldClient
from integrations.x402 import X402PaymentClient

log = structlog.get_logger()

PERSONALITY_MAP = {
    Personality.CONTRARIAN: ContrarianAgent,
    Personality.QUANT: QuantAgent,
    Personality.INSIDER: InsiderAgent,
    Personality.SENTIMENT: SentimentAgent,
    Personality.RANDOM_WALKER: RandomWalkerAgent,
}


class AgentSwarm:
    """
    Manages the full lifecycle of the agent swarm:
    - Instantiates all agents from config
    - Polls markets from Manifold
    - Fetches premium signals via x402 before each analysis round
    - Dispatches markets to agents for analysis
    - Publishes decisions + activity to backend API
    - Snapshots agent memory to Filecoin periodically
    """

    MEMORY_SNAPSHOT_INTERVAL = 3600  # snapshot memory every hour
    MARKET_POLL_INTERVAL = 30        # poll for new markets every 30 seconds
    ANALYSIS_CONCURRENCY = 5         # one slot per agent — all fire in parallel
    AGENT_STAGGER_SECONDS = (1, 4)   # tight stagger for dense activity feed
    X402_INTEL_INTERVAL = 120        # buy premium intel every 2 minutes

    def __init__(
        self,
        configs: list[AgentConfig],
        llm: LLMClient,
        filecoin: FilecoinStorage,
        manifold: ManifoldClient,
        backend_url: str = "http://localhost:4000",
        x402_client: Optional[X402PaymentClient] = None,
        gemini: Optional[GeminiMarketsClient] = None,
    ):
        self._filecoin = filecoin
        self._manifold = manifold
        self._gemini = gemini
        self._backend_url = backend_url
        self._http = httpx.AsyncClient(base_url=backend_url, timeout=5.0)
        self._x402 = x402_client
        self._agents: list[Agent] = []
        self._semaphore = asyncio.Semaphore(self.ANALYSIS_CONCURRENCY)
        self._last_memory_snapshot = 0.0
        self._latest_intel: Optional[dict] = None

        for cfg in configs:
            cls = PERSONALITY_MAP.get(cfg.personality, ContrarianAgent)
            self._agents.append(cls(cfg, llm))

        log.info(
            "swarm_initialised",
            agent_count=len(self._agents),
            x402_enabled=self._x402 is not None,
            gemini_enabled=self._gemini is not None,
        )

    async def start(self) -> None:
        tasks = [
            self._market_loop(),
            self._memory_snapshot_loop(),
            self._manifold_ws_loop(),
        ]
        if self._x402:
            tasks.append(self._x402_intel_loop())
        await asyncio.gather(*tasks)

    # ── x402 Premium intel loop ──────────────────────────────────────────────

    async def _x402_intel_loop(self) -> None:
        """
        Periodically purchases premium intelligence via x402.
        The paid intel is cached in `self._latest_intel` and injected
        into each agent's pre_process signals before LLM reasoning.
        """
        intel_url = f"{self._backend_url}/api/intel"
        while True:
            try:
                intel = await self._x402.fetch_with_payment(
                    intel_url, max_price_sol=0.005
                )
                if intel:
                    self._latest_intel = intel
                    log.info(
                        "x402_intel_acquired",
                        summary=intel.get("summary", "")[:80],
                        payments=self._x402.payment_count,
                        total_spent_sol=self._x402.total_spent_sol,
                    )
                else:
                    log.warning("x402_intel_fetch_failed")
            except Exception as exc:
                log.error("x402_intel_loop_error", error=str(exc))

            await asyncio.sleep(self.X402_INTEL_INTERVAL)

    # ── Market analysis loop ────────────────────────────────────────────────

    async def _market_loop(self) -> None:
        while True:
            try:
                markets = await self._fetch_markets()
                log.info("market_poll", count=len(markets))
                # Stagger: launch one background task per agent that works
                # through the market list with a random delay between each pick.
                agent_tasks = [
                    asyncio.create_task(self._agent_loop(agent, markets))
                    for agent in self._agents
                ]
                await asyncio.gather(*agent_tasks, return_exceptions=True)
            except Exception as exc:
                log.error("market_loop_error", error=str(exc))
            await asyncio.sleep(self.MARKET_POLL_INTERVAL)

    async def _agent_loop(self, agent: Agent, markets: list[MarketView]) -> None:
        """
        Each agent works through the market list independently.
        A random delay between markets creates the natural trickle effect
        visible in the activity feed.
        """
        # Shuffle so agents don't all start on the same market
        shuffled = markets.copy()
        random.shuffle(shuffled)

        for market in shuffled:
            await self._agent_analyze(agent, market)
            lo, hi = self.AGENT_STAGGER_SECONDS
            await asyncio.sleep(random.uniform(lo, hi))

    def _parse_ts(self, value: object) -> int:
        """Accept a unix int OR an ISO-8601 string from Polymarket."""
        if isinstance(value, (int, float)):
            return int(value)
        from datetime import datetime, timezone
        try:
            return int(
                datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                .timestamp()
            )
        except Exception:
            return int(time.time()) + 86400

    async def _fetch_markets(self) -> list[MarketView]:
        """
        Fetch markets from Gemini (primary, real data) and Manifold (secondary).
        Gemini markets always go first so agents spend most of their time on
        real Gemini prediction market data.
        """
        views: list[MarketView] = []

        # ── Gemini (primary) ─────────────────────────────────────────────────
        if self._gemini:
            try:
                gemini_views = await self._gemini.get_market_views(limit=50)
                views.extend(gemini_views)
                log.info("gemini_markets_loaded", count=len(gemini_views))
            except Exception as exc:
                log.error("gemini_fetch_error", error=str(exc))

        # ── Manifold (secondary, play-money only) ─────────────────────────────
        try:
            raw = await self._manifold.get_markets(limit=20)
            for m in raw:
                try:
                    yes_price = float(m.get("probability", 0.5))
                    total_vol = float(m.get("volume", 0) or 0)
                    close_ts = self._parse_ts(
                        m.get("closeTime", (time.time() + 86400) * 1000)
                    )
                    if close_ts > time.time() * 10:
                        close_ts = int(close_ts / 1000)
                    views.append(MarketView(
                        id=m.get("id", ""),
                        question=m.get("question", ""),
                        resolution_criteria=m.get("description", ""),
                        category=self._map_category(
                            m.get("groupSlugs", [""])[0] if m.get("groupSlugs") else ""
                        ),
                        yes_price=yes_price,
                        no_price=1.0 - yes_price,
                        yes_pool=total_vol * yes_price,
                        no_pool=total_vol * (1.0 - yes_price),
                        closes_at=close_ts,
                        volume_24h=float(m.get("volume24Hours", 0) or 0),
                    ))
                except (KeyError, ValueError, TypeError) as exc:
                    log.warning("market_parse_error", error=str(exc))
        except Exception as exc:
            log.error("manifold_fetch_error", error=str(exc))

        return views

    async def _agent_analyze(self, agent: Agent, market: MarketView) -> None:
        async with self._semaphore:
            # Attach latest premium intel to the market view's recent_trades
            # field as a structured signal dict that agents can use in reasoning
            if self._latest_intel:
                market = market.model_copy(
                    update={
                        "recent_trades": [
                            {
                                "__x402_intel__": True,
                                "sentiment": self._latest_intel.get(
                                    "sentimentSnapshot", {}
                                ),
                                "alpha_signals": [
                                    s.get("description", "")
                                    for s in self._latest_intel.get("alphaSignals", [])
                                ],
                                "whale_action": next(
                                    (
                                        w.get("action")
                                        for w in self._latest_intel.get(
                                            "whaleSignals", []
                                        )
                                        if w.get("marketId") == market.id
                                    ),
                                    None,
                                ),
                                "paid_intel": True,
                            }
                        ]
                    }
                )

            decision = await agent.analyze(market)
            if decision:
                await self._publish_activity(agent, market, decision)

    # ── Backend HTTP push (no Redis needed) ─────────────────────────────────

    async def _publish_activity(self, agent: Agent, market: MarketView, decision) -> None:
        outcome_str = "YES" if decision.outcome else "NO"

        # Place a real Manifold bet if API key is configured
        if self._manifold._api_key and decision.confidence >= 1.01:  # mana exhausted — betting paused
            mana_amount = max(5, int(decision.confidence * 15))  # M$5-15 — conservative to preserve mana
            asyncio.create_task(
                self._manifold.place_bet(market.id, outcome_str, mana_amount)
            )

        payload = {
            "type": "trade",
            "agentName": agent.config.name,
            "agentEmoji": agent.EMOJI,
            "personality": agent.config.personality.value,
            "marketId": decision.market_id,
            "marketQuestion": market.question,
            "outcome": outcome_str,
            "confidence": round(decision.confidence, 3),
            "sizeSol": round(decision.size_sol, 4),
            "reasoning": decision.reasoning,
            "timestamp": decision.created_at,
        }
        try:
            await self._http.post("/api/activity/push", json=payload)
        except Exception as exc:
            log.warning("push_activity_failed", error=str(exc))

        # Sync real performance stats to the backend immediately after each trade
        await self._push_agent_stats(agent)

    async def publish_settlement(self, market_id: str, outcome: bool, proof_cid: str) -> None:
        payload = {
            "type": "settlement",
            "marketId": market_id,
            "outcome": "YES" if outcome else "NO",
            "proofCid": proof_cid,
            "timestamp": int(time.time()),
        }
        try:
            await self._http.post("/api/activity/push", json=payload)
        except Exception as exc:
            log.warning("push_settlement_failed", error=str(exc))
        for agent in self._agents:
            agent.record_settlement(market_id, outcome)

        # Push updated P&L for every agent now that settlement changed their stats
        await asyncio.gather(
            *[self._push_agent_stats(a) for a in self._agents],
            return_exceptions=True,
        )

    async def _push_agent_stats(self, agent: Agent) -> None:
        """Push the agent's live stats to the backend so the leaderboard reflects real performance."""
        try:
            await self._http.post("/api/agents/stats", json=agent.to_dict())
        except Exception as exc:
            log.warning("push_agent_stats_failed", agent=agent.config.name, error=str(exc))

    # ── Memory snapshots ─────────────────────────────────────────────────────

    async def _memory_snapshot_loop(self) -> None:
        while True:
            await asyncio.sleep(self.MEMORY_SNAPSHOT_INTERVAL)
            for agent in self._agents:
                try:
                    memory = agent.to_dict()
                    cid = await self._filecoin.save_agent_memory(agent.config.name, memory)
                    if cid:
                        agent.config.memory_cid = cid
                except Exception as exc:
                    log.error("memory_snapshot_failed", agent=agent.config.name, error=str(exc))

    # ── Manifold WebSocket — real-time bet feed ──────────────────────────────

    async def _manifold_ws_loop(self) -> None:
        """
        Stream real Manifold bets into the activity feed so the frontend
        shows actual market activity even before our agents fire.
        """
        def on_bet(bet: dict) -> None:
            asyncio.create_task(self._publish_manifold_bet(bet))

        await self._manifold.stream_global_bets(on_bet)

    async def _publish_manifold_bet(self, bet: dict) -> None:
        """Forward a real Manifold bet to the backend activity feed."""
        amount = bet.get("amount", 0)
        if not amount or amount < 5:      # skip tiny/noise bets
            return
        payload = {
            "type": "trade",
            "agentName": bet.get("userName", "Manifold Trader"),
            "agentEmoji": "🌐",
            "personality": "real_user",
            "marketId": bet.get("contractId", ""),
            "marketQuestion": bet.get("contractQuestion", "Real Manifold market"),
            "outcome": bet.get("outcome", "YES"),
            "confidence": round(abs(bet.get("probAfter", 0.5) - bet.get("probBefore", 0.5)) + 0.5, 2),
            "sizeSol": round(amount / 100, 3),   # convert mana to display units
            "reasoning": f"Real Manifold bet — M${int(amount)} {bet.get('outcome','?')}",
            "timestamp": int(bet.get("createdTime", time.time() * 1000) / 1000),
        }
        try:
            await self._http.post("/api/activity/push", json=payload)
        except Exception:
            pass

    async def close(self) -> None:
        await self._http.aclose()
        if self._x402:
            await self._x402.close()

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _map_category(self, raw: str):
        from core.agent import MarketCategory
        raw = raw.lower()
        mapping = {
            "crypto": MarketCategory.CRYPTO,
            "cryptocurrency": MarketCategory.CRYPTO,
            "bitcoin": MarketCategory.CRYPTO,
            "ethereum": MarketCategory.CRYPTO,
            "politics": MarketCategory.POLITICS,
            "us-politics": MarketCategory.POLITICS,
            "elections": MarketCategory.POLITICS,
            "sports": MarketCategory.SPORTS,
            "nba": MarketCategory.SPORTS,
            "nfl": MarketCategory.SPORTS,
            "soccer": MarketCategory.SPORTS,
            "technology": MarketCategory.TECH,
            "ai": MarketCategory.TECH,
            "science": MarketCategory.TECH,
            "finance": MarketCategory.FINANCE,
            "economics": MarketCategory.FINANCE,
            "entertainment": MarketCategory.POP_CULTURE,
            "movies": MarketCategory.POP_CULTURE,
            "television": MarketCategory.POP_CULTURE,
        }
        for key, cat in mapping.items():
            if key in raw:
                return cat
        return MarketCategory.OTHER

    def leaderboard(self) -> list[dict]:
        agents_data = [a.to_dict() for a in self._agents]
        return sorted(agents_data, key=lambda x: x["roi"], reverse=True)
