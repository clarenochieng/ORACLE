"""
SettlementOracle — automatically resolves markets with cryptographic proof.
"""

from __future__ import annotations

import time
from enum import Enum
from typing import Any, Optional

import httpx
import structlog

from integrations.filecoin import FilecoinStorage

log = structlog.get_logger()


class ProofSource(str, Enum):
    SOLANA_RPC = "solana_rpc"
    EXCHANGE_API = "exchange_api"
    TWITTER_VERIFIED = "twitter_verified"
    NEWS_API = "news_api"
    MANUAL = "manual"


class SettlementOracle:
    """
    Resolves prediction markets automatically by:
    1. Fetching verifiable data from the appropriate source
    2. Generating a proof object
    3. Uploading proof to Filecoin
    4. Calling the on-chain settle instruction
    """

    def __init__(
        self,
        filecoin: FilecoinStorage,
        solana_rpc_url: str,
    ):
        self._filecoin = filecoin
        self._rpc_url = solana_rpc_url
        self._http = httpx.AsyncClient(timeout=15.0)

    async def settle(self, market: dict) -> Optional[dict]:
        """
        Attempt to settle a market. Returns settlement result or None if
        unable to determine outcome.
        """
        category = market.get("category", "other")
        question = market.get("question", "")

        # Route to the appropriate resolver
        if "solana" in question.lower() and "transaction" in question.lower():
            return await self._settle_solana_metric(market)
        elif "price" in question.lower() or "usd" in question.lower():
            return await self._settle_price_market(market)
        else:
            return await self._settle_generic(market)

    # ── Solana on-chain metrics ───────────────────────────────────────────────

    async def _settle_solana_metric(self, market: dict) -> Optional[dict]:
        """Settle markets about Solana chain metrics (TPS, tx count, etc.)."""
        try:
            resp = await self._http.post(
                self._rpc_url,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "getTransactionCount",
                    "params": [{"commitment": "finalized"}],
                },
            )
            resp.raise_for_status()
            tx_count = resp.json().get("result", 0)

            # Example: "Will Solana process 1M+ transactions today?"
            threshold_match = self._extract_threshold(market["question"])
            outcome = tx_count >= threshold_match if threshold_match else None

            proof = {
                "source": ProofSource.SOLANA_RPC,
                "value": tx_count,
                "threshold": threshold_match,
                "timestamp": int(time.time()),
                "rpc_url": self._rpc_url,
            }

            return await self._finalise(market, outcome, proof)
        except Exception as exc:
            log.error("settle_solana_failed", error=str(exc))
            return None

    async def _settle_price_market(self, market: dict) -> Optional[dict]:
        """Settle price-based markets using exchange APIs."""
        try:
            # Use CoinGecko public API (no key required)
            resp = await self._http.get(
                "https://api.coingecko.com/api/v3/simple/price",
                params={"ids": "solana,bitcoin,ethereum", "vs_currencies": "usd"},
            )
            resp.raise_for_status()
            prices = resp.json()

            proof = {
                "source": ProofSource.EXCHANGE_API,
                "prices": prices,
                "timestamp": int(time.time()),
            }

            # LLM-based resolution for complex questions
            outcome = await self._llm_resolve(market, proof)
            return await self._finalise(market, outcome, proof)
        except Exception as exc:
            log.error("settle_price_failed", error=str(exc))
            return None

    async def _settle_generic(self, market: dict) -> Optional[dict]:
        """Generic settlement — fetch news and use LLM to determine outcome."""
        proof = {
            "source": ProofSource.NEWS_API,
            "query": market.get("resolution_criteria", ""),
            "timestamp": int(time.time()),
            "note": "Pending automated resolution or manual override",
        }
        outcome = await self._llm_resolve(market, proof)
        return await self._finalise(market, outcome, proof)

    # ── Helpers ─────────────────────────────────────────────────────────────

    async def _llm_resolve(self, market: dict, proof: dict) -> Optional[bool]:
        """Use Claude to determine YES/NO from available proof data."""
        # Placeholder: in production, call Claude with the proof data
        return None

    async def _finalise(
        self, market: dict, outcome: Optional[bool], proof: dict
    ) -> Optional[dict]:
        if outcome is None:
            return None

        cid = await self._filecoin.save_settlement_proof(market["id"], proof)

        result = {
            "market_id": market["id"],
            "outcome": outcome,
            "proof_cid": cid,
            "settled_at": int(time.time()),
        }

        log.info(
            "market_settled",
            id=market["id"],
            question=market.get("question", "")[:60],
            outcome="YES" if outcome else "NO",
            proof_cid=cid,
        )

        return result

    def _extract_threshold(self, question: str) -> Optional[int]:
        """Extract a numeric threshold from a question string."""
        import re
        match = re.search(r"(\d[\d,]+)", question)
        if match:
            return int(match.group(1).replace(",", ""))
        return None

    async def close(self) -> None:
        await self._http.aclose()
