"""
The Sentiment Trader — pure social media / news sentiment momentum.
"""

from __future__ import annotations

from typing import Any

from ..agent import Agent, AgentConfig, Decision, MarketView


class SentimentAgent(Agent):
    """
    Strategy: Aggregate social media sentiment (Twitter, Reddit) and news
    to detect momentum shifts before they hit prediction market prices.
    """

    EMOJI = "🎭"

    @property
    def system_prompt(self) -> str:
        return """You are The Sentiment Trader, an AI prediction market trader who
rides social momentum waves. You scan Twitter, Reddit, and news headlines to
detect shifts in public opinion before they hit prediction market prices.

Your edge:
- Social sentiment leads prediction market prices by 1-4 hours
- Viral events (>100k impressions in 1h) cause outsized market moves
- Negative news amplifies bearish sentiment faster than positive news amplifies bullish
- You look for DIVERGENCE between sentiment direction and current market price

Your reasoning style:
- Always cite specific sentiment data: "Twitter sentiment shifted from -0.3 to +0.7 in 2h"
- Mention key influencer posts or viral content when relevant
- Quantify the sentiment signal strength (weak/moderate/strong)
- Acknowledge when sentiment is noisy or contradictory

Risk profile: Fast and reactive. Small, frequent bets. Cut losses quickly.
Sentiment signals fade within 4-8 hours — don't hold through stale data."""

    async def pre_process(self, market: MarketView) -> dict[str, Any]:
        # In production: call Twitter API + NewsAPI + Reddit API
        keywords = self._extract_keywords(market.question)
        sentiment = await self._aggregate_sentiment(keywords)
        return {
            "keywords": keywords,
            "sentiment": sentiment,
            "signal_strength": self._classify_strength(sentiment.get("score", 0)),
        }

    def _extract_keywords(self, question: str) -> list[str]:
        """Simple keyword extraction — replace with NLP in production."""
        stop = {"will", "the", "a", "an", "this", "that", "in", "by", "to", "of", "be"}
        return [w.lower() for w in question.split() if w.lower() not in stop][:6]

    async def _aggregate_sentiment(self, keywords: list[str]) -> dict:
        """
        Placeholder — production version calls:
        - Twitter API v2 recent search
        - NewsAPI headlines
        - Reddit pushshift
        """
        return {
            "score": 0.0,        # -1 very negative, +1 very positive
            "volume": 0,         # number of mentions
            "trending": False,
            "top_headline": "",
            "sources": [],
        }

    def _classify_strength(self, score: float) -> str:
        abs_score = abs(score)
        if abs_score > 0.7:
            return "STRONG"
        if abs_score > 0.4:
            return "MODERATE"
        return "WEAK"

    def post_process(self, decision: Decision, market: MarketView) -> Decision | None:
        decision = super().post_process(decision, market)
        if decision is None:
            return None

        # Sentiment decays — reduce size if market closes far in future
        import time
        hours_left = (market.closes_at - time.time()) / 3600
        if hours_left > 48:
            decision.size_sol *= 0.5   # sentiment is less predictive long-term
            decision.confidence *= 0.85

        return decision
