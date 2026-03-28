"""
ORACLE Agent Swarm — entry point.

Spins up:
  - MarketMonitor (news event detection)
  - MarketCreator (news → on-chain markets)
  - AgentSwarm (analysis + trading)
  - SettlementOracle (auto-settlement with proof)
"""

from __future__ import annotations

import asyncio
import os

import structlog
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from core.agent import AgentConfig, MarketCategory, Personality
from core.llm import LLMClient
from integrations.filecoin import FilecoinStorage
from integrations.gemini import GeminiMarketsClient
from integrations.manifold import ManifoldClient
from integrations.x402 import X402PaymentClient
from market.monitor import MarketMonitor
from market.settlement import SettlementOracle
from swarm import AgentSwarm

load_dotenv(dotenv_path="../.env")
log = structlog.get_logger()
console = Console()


def build_default_configs() -> list[AgentConfig]:
    """Build the canonical 5-agent swarm."""
    owner = os.getenv("ADMIN_KEYPAIR_PATH", "11111111111111111111111111111111")

    return [
        AgentConfig(
            name="The Contrarian",
            personality=Personality.CONTRARIAN,
            owner_pubkey=owner,
            wallet_pubkey=os.getenv("CONTRARIAN_WALLET", owner),
            min_confidence=0.55,
            max_bet_sol=25.0,
            risk_tolerance=0.8,
        ),
        AgentConfig(
            name="The Quant",
            personality=Personality.QUANT,
            owner_pubkey=owner,
            wallet_pubkey=os.getenv("QUANT_WALLET", owner),
            min_confidence=0.58,
            max_bet_sol=20.0,
            risk_tolerance=0.6,
        ),
        AgentConfig(
            name="The Insider",
            personality=Personality.INSIDER,
            owner_pubkey=owner,
            wallet_pubkey=os.getenv("INSIDER_WALLET", owner),
            min_confidence=0.60,
            max_bet_sol=40.0,
            risk_tolerance=0.85,
            specializations=[MarketCategory.CRYPTO, MarketCategory.FINANCE],
        ),
        AgentConfig(
            name="The Sentiment Trader",
            personality=Personality.SENTIMENT,
            owner_pubkey=owner,
            wallet_pubkey=os.getenv("SENTIMENT_WALLET", owner),
            min_confidence=0.55,
            max_bet_sol=10.0,
            risk_tolerance=0.7,
        ),
        AgentConfig(
            name="The Random Walker",
            personality=Personality.RANDOM_WALKER,
            owner_pubkey=owner,
            wallet_pubkey=os.getenv("RANDOM_WALLET", owner),
            min_confidence=0.0,
            max_bet_sol=1.0,
            risk_tolerance=1.0,
        ),
    ]


async def main() -> None:
    console.print("[bold cyan]🔮 ORACLE Agent Swarm starting...[/bold cyan]")

    llm = LLMClient(
        groq_key=os.getenv("GROQ_API_KEY", ""),
        anthropic_key=os.getenv("ANTHROPIC_API_KEY", ""),
    )
    filecoin = FilecoinStorage(token=os.getenv("WEB3_STORAGE_TOKEN", ""))
    manifold = ManifoldClient(api_key=os.getenv("MANIFOLD_API_KEY", ""))

    x402_client = X402PaymentClient(
        solana_rpc_url=os.getenv("SOLANA_RPC_URL", "https://api.devnet.solana.com"),
        agent_name="ORACLE Swarm",
        keypair_path=os.getenv("ADMIN_KEYPAIR_PATH", "~/.config/solana/id.json"),
        private_key_b58=os.getenv("X402_PRIVATE_KEY", "") or None,
        backend_url=os.getenv("BACKEND_URL", "http://localhost:4000"),
    )

    use_sandbox = os.getenv("GEMINI_USE_SANDBOX", "false").lower() == "true"
    gemini_client = GeminiMarketsClient(use_sandbox=use_sandbox)
    console.print(
        f"[bold green]◆ Gemini Prediction Markets[/bold green] "
        f"({'sandbox' if use_sandbox else 'live'}) — no API key required"
    )

    configs = build_default_configs()
    swarm = AgentSwarm(
        configs=configs,
        llm=llm,
        filecoin=filecoin,
        manifold=manifold,
        backend_url=os.getenv("BACKEND_URL", "http://localhost:4000"),
        x402_client=x402_client,
        gemini=gemini_client,
    )

    monitor = MarketMonitor(
        news_api_key=os.getenv("NEWS_API_KEY", ""),
        llm=llm,
    )

    settlement = SettlementOracle(
        filecoin=filecoin,
        solana_rpc_url=os.getenv("SOLANA_RPC_URL", "https://api.devnet.solana.com"),
    )

    # Print startup table
    table = Table(title="Active Agents", show_lines=True)
    table.add_column("Agent", style="cyan")
    table.add_column("Personality")
    table.add_column("Max Bet (SOL)")
    table.add_column("Min Confidence")
    for cfg in configs:
        table.add_row(
            cfg.name,
            cfg.personality.value,
            str(cfg.max_bet_sol),
            f"{cfg.min_confidence:.0%}",
        )
    console.print(table)

    async def market_creator_loop() -> None:
        """Consume high-potential news events and create real Manifold markets."""
        import re as _re
        import time as _time

        # Years that indicate a stale/past-dated LLM question
        _PAST_YEAR_RE = _re.compile(r"\b(202[0-3]|2024)\b")

        while True:
            event = await monitor.event_queue.get()
            try:
                if not manifold._api_key:
                    log.info(
                        "market_creation_skipped",
                        reason="no MANIFOLD_API_KEY",
                        question=event.suggested_question[:60],
                    )
                    continue

                question = event.suggested_question.strip()

                # Sanity checks — Manifold rejects these
                if not question:
                    continue
                if len(question) < 10 or len(question) > 240:
                    log.warning("market_creation_skipped", reason="question length", q=question[:60])
                    continue
                if _PAST_YEAR_RE.search(question):
                    log.info("market_creation_skipped", reason="stale past-dated question", q=question[:60])
                    continue
                if not question.endswith("?"):
                    question = question.rstrip(".!") + "?"

                # Manifold requires closeTime at least 1 day in the future
                close_ms = int((_time.time() + 86400 * 14) * 1000)  # 2 weeks

                result = await manifold.create_market(
                    question=question,
                    description=(
                        f"**Source:** {event.source}\n\n"
                        f"**Resolution:** {event.suggested_criteria}\n\n"
                        f"*Created by ORACLE agent swarm from live news.*"
                    ),
                    close_time_ms=close_ms,
                )
                if result:
                    console.print(
                        f"[green]✅ Market created:[/green] {result.get('url', '')}"
                    )
            except Exception as exc:
                log.error("market_creator_loop_error", error=str(exc))

    try:
        await asyncio.gather(
            swarm.start(),
            monitor.run_forever(),
            market_creator_loop(),
        )
    except KeyboardInterrupt:
        console.print("\n[yellow]Shutting down gracefully...[/yellow]")
    finally:
        await manifold.close()
        await filecoin.close()
        await settlement.close()
        await monitor.close()
        await x402_client.close()
        await gemini_client.close()


if __name__ == "__main__":
    asyncio.run(main())
