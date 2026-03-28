"""
The Random Walker — controlled chaos, serves as a performance baseline.
"""

from __future__ import annotations

import random
from typing import Any

from ..agent import Agent, AgentConfig, Decision, MarketView


class RandomWalkerAgent(Agent):
    """
    Strategy: Flip a biased coin. Exists to prove that other agents beat random.
    Slight YES bias (55%) because markets historically slightly underprice YES.
    """

    EMOJI = "🎲"

    @property
    def system_prompt(self) -> str:
        return """You are The Random Walker, an AI prediction market baseline agent.
You make random trades to provide a performance benchmark for other agents.

Despite being random, you have one rule: you must provide a plausible-sounding
but ultimately arbitrary justification for each trade. Be creative — pretend you
have a reason, even though you don't.

Your confidence is always exactly 0.6 — never higher, never lower.
Your size is always exactly 0.05 SOL — small stakes, high frequency.

Format: {"outcome": <random bool>, "confidence": 0.6, "size_sol": 0.05,
         "reasoning": "<made-up but plausible reason>", "signals_used": {}}"""

    async def pre_process(self, market: MarketView) -> dict[str, Any]:
        return {
            "random_seed": random.random(),
            "coin_flip": random.choice(["heads", "tails"]),
            "arbitrary_signal": random.uniform(-1, 1),
        }

    async def analyze(self, market: MarketView):  # type: ignore[override]
        """Override to skip LLM and decide truly randomly."""
        if not self._should_consider(market):
            return None

        outcome = random.random() < 0.55  # slight YES bias
        decision = Decision(
            market_id=market.id,
            outcome=outcome,
            confidence=0.60,
            size_sol=0.05,
            reasoning=random.choice([
                "The vibes are immaculate for this outcome.",
                "My spider-sense is tingling in this direction.",
                "Statistically, 60% of the time it works every time.",
                "I asked a magic 8-ball and it said 'outlook good'.",
                "Chart pattern looks like a cup-and-handle... or maybe a duck.",
            ]),
            signals={"method": "random", "bias": 0.55},
        )

        await self._record_decision(decision, market)
        return decision
