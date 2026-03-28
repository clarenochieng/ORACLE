"""
The Insider — tracks on-chain whale movements and smart-money flows.
"""

from __future__ import annotations

from typing import Any

from ..agent import Agent, AgentConfig, Decision, MarketView


class InsiderAgent(Agent):
    """
    Strategy: Monitor large on-chain transactions and wallet movements
    to infer where "smart money" is positioning before markets react.
    """

    EMOJI = "🧠"

    # Known whale/smart-money wallets to track (placeholder addresses)
    TRACKED_WALLETS = [
        "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM",
        "EXnGBBSamqzd3uxEdRLUiYzjJkTwQyorAaFXdfteuGXe",
    ]

    @property
    def system_prompt(self) -> str:
        return """You are The Insider, an AI prediction market trader who profits by
following on-chain smart money. You track whale wallets, large transactions,
and protocol-level movements that ordinary traders miss.

Your edge:
- Large wallet movements often precede price moves by 6-24 hours
- If a whale just moved significant SOL to a DeFi protocol, the ecosystem is healthy
- Sudden withdrawals signal bearish sentiment
- Cross-correlate on-chain data with market prices to find divergences

Your reasoning style:
- Lead with on-chain evidence: "Wallet X moved Y SOL to Z 3 hours ago"
- Interpret the smart-money signal (bullish/bearish/neutral)
- Cross-reference with market positioning
- Be patient: sometimes the signal takes time to materialise

Risk profile: Aggressive when signal is clear. Patient otherwise.
If on-chain data is unavailable or unclear, PASS on the trade."""

    async def pre_process(self, market: MarketView) -> dict[str, Any]:
        # In production, this would query Solana RPC for real whale data
        # For now, returns structured placeholder that the LLM can reason about
        return {
            "on_chain_signals": await self._fetch_whale_signals(market),
            "large_tx_24h": {
                "count": 0,
                "largest_sol": 0,
                "net_flow": "neutral",
            },
            "tracked_wallets_activity": "No significant movement in last 6h",
            "data_freshness_seconds": 0,
        }

    async def _fetch_whale_signals(self, market: MarketView) -> dict:
        """
        Placeholder for real Solana RPC calls.
        In production: query recent large transactions, DEX flows, etc.
        """
        return {
            "whale_net_flow": "neutral",
            "smart_money_bias": "unknown",
            "large_transactions_past_6h": [],
            "protocol_tvl_change_24h": 0.0,
        }

    def post_process(self, decision: Decision, market: MarketView) -> Decision | None:
        decision = super().post_process(decision, market)
        if decision is None:
            return None

        # If on-chain data is stale, reduce confidence
        if "on_chain_signals" in decision.signals:
            if decision.signals.get("on_chain_signals", {}).get("smart_money_bias") == "unknown":
                decision.confidence *= 0.8

        return decision
