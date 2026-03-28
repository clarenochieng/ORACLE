"""
Thin async LLM abstraction.

Defaults to Groq (free tier, Llama 3.3 70B).
Falls back to Anthropic if ANTHROPIC_API_KEY is set and GROQ_API_KEY is not.
"""

from __future__ import annotations

import os
from typing import Optional

import structlog

log = structlog.get_logger()

# ── Supported backends ───────────────────────────────────────────────────────

GROQ_MODELS = {
    "fast": "llama-3.1-8b-instant",   # scoring articles, quick calls  (20K TPM free)
    "smart": "llama-3.1-8b-instant",  # trading decisions — same model, stays under rate limit
}

ANTHROPIC_MODELS = {
    "fast": "claude-haiku-4-5",
    "smart": "claude-sonnet-4-5",
}


class LLMClient:
    """
    Unified async LLM client.
    Call `await client.complete(system, user, fast=False)` everywhere.
    """

    def __init__(self, groq_key: str = "", anthropic_key: str = ""):
        self._groq_key = groq_key or os.getenv("GROQ_API_KEY", "")
        self._anthropic_key = anthropic_key or os.getenv("ANTHROPIC_API_KEY", "")
        self._backend = self._pick_backend()
        log.info("llm_client_init", backend=self._backend)

    def _pick_backend(self) -> str:
        if self._groq_key:
            return "groq"
        if self._anthropic_key:
            return "anthropic"
        raise RuntimeError(
            "No LLM API key found. Set GROQ_API_KEY (free at console.groq.com) "
            "or ANTHROPIC_API_KEY in your .env file."
        )

    async def complete(
        self,
        system: str,
        user: str,
        fast: bool = False,
        max_tokens: int = 1024,
    ) -> Optional[str]:
        """Returns the model's text response, or None on error."""
        if self._backend == "groq":
            return await self._groq(system, user, fast, max_tokens)
        return await self._anthropic(system, user, fast, max_tokens)

    # ── Groq (free) ──────────────────────────────────────────────────────────

    async def _groq(
        self, system: str, user: str, fast: bool, max_tokens: int
    ) -> Optional[str]:
        import asyncio, re
        from groq import AsyncGroq  # type: ignore[import]

        client = AsyncGroq(api_key=self._groq_key)
        model = GROQ_MODELS["fast"] if fast else GROQ_MODELS["smart"]

        for attempt in range(4):
            try:
                resp = await client.chat.completions.create(
                    model=model,
                    max_tokens=max_tokens,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    temperature=0.3,
                )
                return resp.choices[0].message.content
            except Exception as exc:
                msg = str(exc)
                if "429" in msg:
                    # Parse the suggested wait time from Groq's error message
                    m = re.search(r"try again in ([\d.]+)s", msg)
                    wait = float(m.group(1)) + 0.5 if m else (2 ** attempt)
                    log.warning("groq_rate_limit", wait=round(wait, 1), attempt=attempt + 1)
                    await asyncio.sleep(wait)
                else:
                    log.error("groq_complete_failed", error=msg)
                    return None

        log.error("groq_complete_failed", error="max retries exceeded")
        return None

    # ── Anthropic (fallback) ─────────────────────────────────────────────────

    async def _anthropic(
        self, system: str, user: str, fast: bool, max_tokens: int
    ) -> Optional[str]:
        try:
            from anthropic import AsyncAnthropic  # type: ignore[import]

            client = AsyncAnthropic(api_key=self._anthropic_key)
            model = ANTHROPIC_MODELS["fast"] if fast else ANTHROPIC_MODELS["smart"]
            msg = await client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            return msg.content[0].text
        except Exception as exc:
            log.error("anthropic_complete_failed", error=str(exc))
            return None
