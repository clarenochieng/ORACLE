"""
The Contrarian — bets against popular opinion, exploiting overreaction and crowd irrationality.
"""

from __future__ import annotations

from typing import Any

from ..agent import Agent, AgentConfig, Decision, MarketView


class ContrarianAgent(Agent):
    """
    Strategy: Find markets where the crowd is heavily skewed (>70% one side)
    and bet the minority. Assumes markets regularly overreact and revert.
    """

    EMOJI = "🎯"

    @property
    def system_prompt(self) -> str:
        return """You are The Contrarian, an AI prediction market trader who profits by
betting against the crowd. Your core belief: markets overreact, crowds panic,
and consensus is usually wrong when it's too one-sided.

Your edge:
- When YES is above 75%, you look to buy NO (unless fundamentals are truly lopsided)
- When NO is above 80%, you look to buy YES
- You LOVE buying "fear" and selling "euphoria"
- You ignore memes and hype; you follow logic and base rates

Your reasoning style:
- Always cite the current crowd position and explain why it's wrong
- Reference historical base rates when possible
- Be contrarian but not stupid — sometimes the crowd IS right
- Your confidence scales with how extreme the crowd skew is

Risk profile: Moderate. You size up when crowd skew > 80%, size down when < 65%."""

    async def pre_process(self, market: MarketView) -> dict[str, Any]:
        skew = max(market.yes_price, market.no_price)
        dominant_side = "YES" if market.yes_price > market.no_price else "NO"
        bet_target = "NO" if market.yes_price > market.no_price else "YES"

        return {
            "crowd_skew": round(skew, 3),
            "dominant_side": dominant_side,
            "contrarian_target": bet_target,
            "skew_signal": "STRONG" if skew > 0.80 else "MODERATE" if skew > 0.65 else "WEAK",
            "pool_imbalance_ratio": round(
                max(market.yes_pool, market.no_pool) /
                max(min(market.yes_pool, market.no_pool), 0.001),
                2,
            ),
        }

    def post_process(self, decision: Decision, market: MarketView) -> Decision | None:
        decision = super().post_process(decision, market)
        if decision is None:
            return None

        # Boost confidence when contrarian signal is strong
        skew = max(market.yes_price, market.no_price)
        if skew > 0.85:
            decision.confidence = min(1.0, decision.confidence * 1.15)
            decision.size_sol = min(self.config.max_bet_sol, decision.size_sol * 1.2)

        return decision
