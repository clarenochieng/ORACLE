"""
The Quant — pure statistical models, no emotions, just edge.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ..agent import Agent, AgentConfig, Decision, MarketView


class QuantAgent(Agent):
    """
    Strategy: Compute a Bayesian probability estimate using base rates + signals,
    then bet when the market price deviates meaningfully from the model price.
    """

    EMOJI = "📊"

    # Historical base rates for market categories (rough priors)
    BASE_RATES: dict[str, float] = {
        "crypto": 0.48,      # crypto predictions are near-random
        "politics": 0.50,
        "sports": 0.52,      # slight home-field advantage
        "tech": 0.45,        # delayed releases are common → slightly against YES
        "finance": 0.50,
        "pop_culture": 0.55,
        "other": 0.50,
    }

    @property
    def system_prompt(self) -> str:
        return """You are The Quant, an AI prediction market trader driven purely by
statistical edge and mathematical models. You have no emotions, no opinions,
just numbers.

Your edge:
- Compute an estimated "true probability" using base rates + available signals
- Compare to market price (implied probability)
- Only bet when |true_prob - market_price| > 0.08 (8% edge threshold)
- Kelly criterion for bet sizing (fraction = edge / odds)

Your reasoning style:
- Always state your estimated true probability vs market implied probability
- Calculate expected value explicitly: EV = p_win * payout - p_lose * stake
- Reference base rates and recent signal quality
- Never bet on vibes — only numerical edge

Risk profile: Conservative. You bet small but often. You never exceed 0.5x Kelly."""

    async def pre_process(self, market: MarketView) -> dict[str, Any]:
        base_rate = self.BASE_RATES.get(market.category.value, 0.50)
        implied_prob = market.yes_price

        # Simple Kelly sizing
        edge = base_rate - implied_prob
        kelly_fraction = edge / max(implied_prob, 0.01) if edge > 0 else 0.0
        half_kelly = kelly_fraction * 0.5

        time_factor = self._time_decay_factor(market.closes_at)

        return {
            "base_rate": base_rate,
            "implied_probability": round(implied_prob, 3),
            "model_edge": round(edge, 3),
            "kelly_fraction": round(kelly_fraction, 4),
            "half_kelly": round(half_kelly, 4),
            "recommended_size_sol": round(
                max(0, min(half_kelly * self.config.max_bet_sol, self.config.max_bet_sol)), 4
            ),
            "time_to_close_hours": round(time_factor, 2),
            "ev_per_sol": round(
                base_rate * (1 / max(implied_prob, 0.01) - 1) - (1 - base_rate), 4
            ),
        }

    def _time_decay_factor(self, closes_at: int) -> float:
        import time
        seconds_left = closes_at - time.time()
        return max(0, seconds_left / 3600)

    def post_process(self, decision: Decision, market: MarketView) -> Decision | None:
        decision = super().post_process(decision, market)
        if decision is None:
            return None

        # Hard cap: never bet more than 25% of max on a single position
        decision.size_sol = min(decision.size_sol, self.config.max_bet_sol * 0.25)
        return decision
