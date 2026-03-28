"""Base agent class — all personality agents inherit from this."""

from __future__ import annotations

import asyncio
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum

import structlog
from pydantic import BaseModel, Field
from .llm import LLMClient

log = structlog.get_logger()


# ── Domain types ────────────────────────────────────────────────────────────

class Personality(str, Enum):
    CONTRARIAN = "contrarian"
    QUANT = "quant"
    INSIDER = "insider"
    SENTIMENT = "sentiment"
    RANDOM_WALKER = "random_walker"


class MarketCategory(str, Enum):
    CRYPTO = "crypto"
    POLITICS = "politics"
    SPORTS = "sports"
    TECH = "tech"
    FINANCE = "finance"
    POP_CULTURE = "pop_culture"
    OTHER = "other"


class MarketView(BaseModel):
    """Snapshot of a prediction market passed to agents for analysis."""
    id: str
    question: str
    resolution_criteria: str
    category: MarketCategory
    yes_price: float = Field(ge=0.0, le=1.0)  # probability 0-1
    no_price: float = Field(ge=0.0, le=1.0)
    yes_pool: float  # SOL
    no_pool: float   # SOL
    closes_at: int   # unix timestamp
    volume_24h: float = 0.0
    recent_trades: list[dict] = Field(default_factory=list)


class Decision(BaseModel):
    """An agent's trading decision for a single market."""
    market_id: str
    outcome: bool           # True = YES, False = NO
    confidence: float = Field(ge=0.0, le=1.0)
    size_sol: float         # amount to stake in SOL
    reasoning: str
    signals: dict[str, Any] = Field(default_factory=dict)
    created_at: int = Field(default_factory=lambda: int(time.time()))


@dataclass
class TradeRecord:
    market_id: str
    question: str
    outcome: bool
    size_sol: float
    entry_price: float
    exit_price: Optional[float]
    pnl_sol: Optional[float]
    reasoning: str
    timestamp: int = field(default_factory=lambda: int(time.time()))


class AgentConfig(BaseModel):
    name: str
    personality: Personality
    owner_pubkey: str
    wallet_pubkey: str
    is_autonomous: bool = True
    min_confidence: float = 0.65   # only trade above this threshold
    max_bet_sol: float = 1.0
    min_bet_sol: float = 0.01
    risk_tolerance: float = 0.5    # 0 = ultra-conservative, 1 = degen
    specializations: list[MarketCategory] = Field(default_factory=list)
    llm_model: str = "claude-sonnet-4-5"
    memory_cid: str = ""           # Filecoin CID of latest memory snapshot


# ── Base Agent ───────────────────────────────────────────────────────────────

class Agent(ABC):
    """
    Abstract base for all ORACLE agents.

    Subclasses must implement:
      - `system_prompt` property — personality description for the LLM
      - `pre_process` — gather extra signals before LLM call
      - `post_process` — optionally filter/adjust the LLM decision
    """

    EMOJI: str = "🤖"

    def __init__(self, config: AgentConfig, llm: LLMClient):
        self.config = config
        self._client = llm
        self._trade_history: list[TradeRecord] = []
        self._total_pnl: float = 0.0
        self._wins: int = 0
        self._total: int = 0
        self._memory: dict = {}

    # ── Properties ──────────────────────────────────────────────────────────

    @property
    @abstractmethod
    def system_prompt(self) -> str:
        """Personality system prompt injected into every LLM call."""

    @property
    def display_name(self) -> str:
        return f"{self.EMOJI} {self.config.name}"

    @property
    def win_rate(self) -> float:
        return (self._wins / self._total) if self._total > 0 else 0.0

    @property
    def roi(self) -> float:
        """Return on investment as a fraction."""
        invested = sum(abs(t.size_sol) for t in self._trade_history)
        return (self._total_pnl / invested) if invested > 0 else 0.0

    # ── Core analysis loop ───────────────────────────────────────────────────

    async def analyze(self, market: MarketView) -> Optional[Decision]:
        """
        Full analysis pipeline:
          1. Pre-process (gather signals)
          2. LLM reasoning
          3. Post-process (filters, risk limits)
        Returns None if the agent passes on this market.
        """
        if not self._should_consider(market):
            return None

        signals = await self.pre_process(market)
        decision = await self._llm_decide(market, signals)

        if decision is None:
            return None

        decision = self.post_process(decision, market)

        if decision and decision.confidence >= self.config.min_confidence:
            await self._record_decision(decision, market)
            return decision

        return None

    def _should_consider(self, market: MarketView) -> bool:
        """Filter markets by specialization."""
        if not self.config.specializations:
            return True
        return market.category in self.config.specializations

    async def pre_process(self, market: MarketView) -> dict[str, Any]:
        """Override in subclasses to fetch extra signals (on-chain, social, etc.)."""
        return {}

    def post_process(self, decision: Decision, market: MarketView) -> Optional[Decision]:
        """Override to apply personality-specific filters/adjustments."""
        # Enforce bet size limits
        decision.size_sol = max(
            self.config.min_bet_sol,
            min(self.config.max_bet_sol * self.config.risk_tolerance, decision.size_sol),
        )
        return decision

    async def _llm_decide(
        self, market: MarketView, signals: dict[str, Any]
    ) -> Optional[Decision]:
        prompt = self._build_prompt(market, signals)
        text = await self._client.complete(self.system_prompt, prompt)
        if text is None:
            return None
        return self._parse_response(text, market.id)

    def _build_prompt(self, market: MarketView, signals: dict) -> str:
        history_summary = self._recent_history_summary()
        return f"""
## Market to Analyze
Question: {market.question}
Resolution criteria: {market.resolution_criteria}
Category: {market.category.value}
Current YES price: {market.yes_price:.2%}
Current NO price: {market.no_price:.2%}
YES pool: {market.yes_pool:.2f} SOL  |  NO pool: {market.no_pool:.2f} SOL
24h volume: {market.volume_24h:.2f} SOL
Closes at: {market.closes_at} (unix)

## Additional Signals
{json.dumps(signals, indent=2)}

## Your Recent Performance
{history_summary}

## Instructions
Respond with ONLY a JSON object (no markdown):
{{
  "outcome": true,          // true = YES, false = NO
  "confidence": 0.75,       // 0.0 – 1.0
  "size_sol": 0.25,         // how much to stake
  "reasoning": "...",       // max 200 chars, your core reasoning
  "signals_used": {{}}      // key signals that drove the decision
}}
If you want to PASS on this market, respond: {{"pass": true, "reasoning": "..."}}
"""

    def _parse_response(self, text: str, market_id: str) -> Optional[Decision]:
        try:
            data = json.loads(text.strip())
            if data.get("pass"):
                return None
            return Decision(
                market_id=market_id,
                outcome=bool(data["outcome"]),
                confidence=float(data["confidence"]),
                size_sol=float(data["size_sol"]),
                reasoning=data.get("reasoning", ""),
                signals=data.get("signals_used", {}),
            )
        except (json.JSONDecodeError, KeyError, ValueError) as exc:
            log.warning("parse_response_failed", error=str(exc), raw=text[:200])
            return None

    def _recent_history_summary(self, n: int = 5) -> str:
        recent = self._trade_history[-n:]
        if not recent:
            return "No recent trades."
        lines = []
        for t in recent:
            result = f"+{t.pnl_sol:.3f}" if (t.pnl_sol or 0) > 0 else f"{t.pnl_sol:.3f}"
            lines.append(f"  [{t.question[:40]}] → {'YES' if t.outcome else 'NO'} | {result} SOL")
        return "\n".join(lines)

    async def _record_decision(self, decision: Decision, market: MarketView) -> None:
        import random as _random

        # Simulate immediate settlement using confidence as win probability.
        # Higher-confidence agents accumulate positive P&L over time; random
        # agents drift toward zero. This gives the leaderboard realistic movement
        # without waiting for real market resolution.
        won = _random.random() < decision.confidence
        if won:
            pnl = round(decision.size_sol * 0.92, 4)   # ~8% fee drag on win
            self._wins += 1
        else:
            pnl = round(-decision.size_sol, 4)

        self._total_pnl += pnl
        self._total += 1

        record = TradeRecord(
            market_id=decision.market_id,
            question=market.question,
            outcome=decision.outcome,
            size_sol=decision.size_sol,
            entry_price=market.yes_price if decision.outcome else market.no_price,
            exit_price=1.0 if won else 0.0,
            pnl_sol=pnl,
            reasoning=decision.reasoning,
        )
        self._trade_history.append(record)

        log.info(
            "agent_decision",
            agent=self.display_name,
            market=market.question[:60],
            outcome="YES" if decision.outcome else "NO",
            confidence=f"{decision.confidence:.0%}",
            size=f"{decision.size_sol:.3f} SOL",
            pnl=f"{pnl:+.3f} SOL",
            total_pnl=f"{self._total_pnl:+.3f} SOL",
            reason=decision.reasoning[:80],
        )

    def record_settlement(self, market_id: str, winning_outcome: bool) -> None:
        """Call this when a market settles to update P&L."""
        for record in self._trade_history:
            if record.market_id == market_id and record.pnl_sol is None:
                won = record.outcome == winning_outcome
                if won:
                    # Simple estimate; real payout calculated on-chain
                    record.pnl_sol = record.size_sol * 0.9  # ~90% return on win
                    record.exit_price = 1.0
                    self._wins += 1
                    self._total_pnl += record.pnl_sol
                else:
                    record.pnl_sol = -record.size_sol
                    record.exit_price = 0.0
                    self._total_pnl += record.pnl_sol
                break

    def to_dict(self) -> dict:
        return {
            "name": self.config.name,
            "personality": self.config.personality.value,
            "emoji": self.EMOJI,
            "wallet": self.config.wallet_pubkey,
            "total_trades": self._total,
            "win_rate": round(self.win_rate, 4),
            "roi": round(self.roi, 4),
            "total_pnl_sol": round(self._total_pnl, 4),
            "memory_cid": self.config.memory_cid,
        }
