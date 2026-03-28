"""
Event detection pipeline — monitors news + social media and scores
each event for "prediction market potential".
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional

import httpx
import structlog
from core.llm import LLMClient

log = structlog.get_logger()


@dataclass
class NewsEvent:
    title: str
    description: str
    url: str
    source: str
    published_at: int       # unix timestamp
    keywords: list[str] = field(default_factory=list)
    market_potential: float = 0.0   # 0-1 score from LLM
    suggested_question: str = ""
    suggested_criteria: str = ""
    category: str = "other"


class MarketMonitor:
    """
    Continuously polls news/social feeds and uses Claude to score events
    for prediction market potential. Emits high-potential events to the
    MarketCreator.
    """

    NEWSAPI_URL = "https://newsapi.org/v2/top-headlines"
    CRYPTO_KEYWORDS = ["bitcoin", "ethereum", "solana", "crypto", "defi", "nft"]
    SCORING_THRESHOLD = 0.70

    def __init__(
        self,
        news_api_key: str,
        llm: LLMClient,
        poll_interval_seconds: int = 300,  # 5 minutes
    ):
        self._news_key = news_api_key
        self._llm = llm
        self._poll_interval = poll_interval_seconds
        self._seen_urls: set[str] = set()
        self._event_queue: asyncio.Queue[NewsEvent] = asyncio.Queue()
        self._http = httpx.AsyncClient(timeout=15.0)

    @property
    def event_queue(self) -> asyncio.Queue[NewsEvent]:
        return self._event_queue

    async def run_forever(self) -> None:
        log.info("market_monitor_started", interval=self._poll_interval)
        while True:
            try:
                await self._poll_news()
            except Exception as exc:
                log.error("monitor_poll_error", error=str(exc))
            await asyncio.sleep(self._poll_interval)

    async def _poll_news(self) -> None:
        articles = await self._fetch_headlines()
        new_articles = [a for a in articles if a.get("url") not in self._seen_urls]
        log.info("news_poll", total=len(articles), new=len(new_articles))

        tasks = [self._score_article(a) for a in new_articles[:10]]  # batch limit
        events = await asyncio.gather(*tasks, return_exceptions=True)

        for event in events:
            if isinstance(event, NewsEvent) and event.market_potential >= self.SCORING_THRESHOLD:
                log.info(
                    "high_potential_event",
                    question=event.suggested_question[:80],
                    score=event.market_potential,
                )
                await self._event_queue.put(event)

        for a in new_articles:
            self._seen_urls.add(a.get("url", ""))

    async def _fetch_headlines(self) -> list[dict]:
        if not self._news_key:
            log.warning("news_api_key_not_set")
            return []
        try:
            resp = await self._http.get(
                self.NEWSAPI_URL,
                params={
                    "apiKey": self._news_key,
                    "language": "en",
                    "pageSize": 50,
                    "category": "business",
                },
            )
            resp.raise_for_status()
            return resp.json().get("articles", [])
        except httpx.HTTPError as exc:
            log.error("fetch_headlines_failed", error=str(exc))
            return []

    async def _score_article(self, article: dict) -> Optional[NewsEvent]:
        title = article.get("title", "")
        description = article.get("description", "") or ""
        url = article.get("url", "")
        source = article.get("source", {}).get("name", "unknown")

        prompt = f"""Analyze this news article and assess its potential as a prediction market.

Title: {title}
Description: {description[:300]}

Respond with ONLY JSON (no markdown):
{{
  "market_potential": 0.85,          // 0-1: how good is this for a prediction market?
  "category": "crypto",              // crypto/politics/sports/tech/finance/pop_culture/other
  "keywords": ["keyword1", "keyword2"],
  "suggested_question": "Will X happen by Y date?",
  "resolution_criteria": "Resolves YES if...",
  "reasoning": "Why this makes/doesn't make a good market (30 words max)"
}}

High potential: binary outcome, verifiable, time-bound, controversial
Low potential: too vague, already certain, no way to verify"""

        try:
            import json
            text = await self._llm.complete(
                system="You are a prediction market analyst. Respond only with valid JSON.",
                user=prompt,
                fast=True,
                max_tokens=512,
            )
            if text is None:
                return None
            data = json.loads(text.strip())
            published = article.get("publishedAt", "")
            # Parse ISO timestamp
            from datetime import datetime
            try:
                ts = int(datetime.fromisoformat(published.replace("Z", "+00:00")).timestamp())
            except Exception:
                ts = int(time.time())

            return NewsEvent(
                title=title,
                description=description,
                url=url,
                source=source,
                published_at=ts,
                keywords=data.get("keywords", []),
                market_potential=float(data.get("market_potential", 0)),
                suggested_question=data.get("suggested_question", title),
                suggested_criteria=data.get("resolution_criteria", ""),
                category=data.get("category", "other"),
            )
        except Exception as exc:
            log.warning("score_article_failed", title=title[:60], error=str(exc))
            return None

    async def close(self) -> None:
        await self._http.aclose()
