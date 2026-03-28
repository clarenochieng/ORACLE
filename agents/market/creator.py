"""
MarketCreator — converts high-potential news events into on-chain markets.
"""

from __future__ import annotations

import asyncio
import time
from typing import Optional

import structlog

from .monitor import NewsEvent

log = structlog.get_logger()

# Duration options for new markets (seconds)
DURATION_MAP = {
    "crypto": 86400 * 3,     # 3 days
    "politics": 86400 * 30,  # 30 days
    "sports": 86400 * 7,     # 7 days
    "tech": 86400 * 14,      # 14 days
    "finance": 86400 * 7,
    "pop_culture": 86400 * 3,
    "other": 86400 * 7,
}


class MarketCreator:
    """
    Listens to MarketMonitor's event queue and creates prediction markets
    on-chain (Solana) for each qualifying event.
    """

    def __init__(
        self,
        event_queue: asyncio.Queue[NewsEvent],
        solana_client,     # SolanaClient (imported from backend or solders)
        program_id: str,
        admin_keypair,
        fee_bps: int = 200,  # 2%
    ):
        self._queue = event_queue
        self._solana = solana_client
        self._program_id = program_id
        self._admin = admin_keypair
        self._fee_bps = fee_bps
        self._created_markets: list[dict] = []

    async def run_forever(self) -> None:
        log.info("market_creator_started")
        while True:
            event = await self._queue.get()
            try:
                market = await self._create_market(event)
                if market:
                    self._created_markets.append(market)
                    log.info(
                        "market_created",
                        question=market["question"][:80],
                        closes_at=market["closes_at"],
                    )
            except Exception as exc:
                log.error("create_market_failed", error=str(exc))
            finally:
                self._queue.task_done()

    async def _create_market(self, event: NewsEvent) -> Optional[dict]:
        closes_at = int(time.time()) + DURATION_MAP.get(event.category, 86400 * 7)

        market_data = {
            "question": event.suggested_question,
            "resolution_criteria": event.suggested_criteria,
            "category": event.category,
            "closes_at": closes_at,
            "fee_bps": self._fee_bps,
            "source_url": event.url,
            "created_at": int(time.time()),
        }

        # In production: call the Solana program's create_market instruction
        # tx = await self._solana.create_market(market_data, self._admin)
        # market_data["tx_signature"] = tx
        # market_data["on_chain_id"] = derived_pda

        # Stub: generate a deterministic placeholder ID for now
        import hashlib
        market_data["id"] = hashlib.sha256(
            event.suggested_question.encode()
        ).hexdigest()[:16]

        return market_data

    @property
    def created_markets(self) -> list[dict]:
        return list(self._created_markets)
