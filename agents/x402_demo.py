#!/usr/bin/env python3
"""
x402 End-to-End Demo Script

Demonstrates the complete x402 agentic payment flow on Solana:
  1. Agent hits /api/intel  →  receives HTTP 402 with payment requirements
  2. Agent signs a Solana transfer transaction (devnet)
  3. Agent retries with signed tx in X-PAYMENT header
  4. Server verifies, returns premium market intelligence
  5. Results printed to terminal

Usage:
    python x402_demo.py

Requires:
    - Backend running: cd backend && npm run dev
    - (Optional) Funded devnet wallet at ~/.config/solana/id.json
      or X402_PRIVATE_KEY set in .env
      If neither is set, runs in simulation mode.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

sys.path.insert(0, str(Path(__file__).parent))
from integrations.x402 import X402PaymentClient

console = Console()

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:4000")
INTEL_URL = f"{BACKEND_URL}/api/intel"
SOLANA_RPC = os.getenv("SOLANA_RPC_URL", "https://api.devnet.solana.com")


async def run_demo() -> None:
    console.print()
    console.print(Panel(
        "[bold cyan]x402 Agentic Payments — Live Demo[/bold cyan]\n"
        "[dim]Protocol: https://x402.org  |  Network: Solana Devnet[/dim]",
        border_style="cyan",
    ))
    console.print()

    # ── Step 1: Probe the endpoint (expect 402) ────────────────────────────
    import httpx
    console.print("[bold]Step 1[/bold] — Probing [cyan]/api/intel[/cyan] without payment...")

    try:
        async with httpx.AsyncClient(timeout=5.0) as http:
            resp = await http.get(INTEL_URL)
    except httpx.ConnectError:
        console.print(
            "[red]Cannot connect to backend.[/red] "
            "Start it first: [cyan]cd oracle/backend && npm run dev[/cyan]"
        )
        return

    if resp.status_code == 402:
        body = resp.json()
        console.print(f"  [green]✓[/green] Got HTTP 402 — Payment Required")
        req = body["accepts"][0]
        console.print(f"  [yellow]→[/yellow] Required: [bold]{int(req['maxAmountRequired']) / 1e9:.6f} SOL[/bold] "
                      f"({req['maxAmountRequired']} lamports)")
        console.print(f"  [yellow]→[/yellow] Pay to:   [cyan]{req['payTo'][:20]}…[/cyan]")
        console.print(f"  [yellow]→[/yellow] Network:  {req['network']}")
        console.print(f"  [yellow]→[/yellow] Scheme:   {req['scheme']}")
    else:
        console.print(f"  [red]Unexpected status {resp.status_code}[/red] — is the x402 middleware active?")
        return

    console.print()

    # ── Step 2: Create x402 client and pay ────────────────────────────────
    console.print("[bold]Step 2[/bold] — Creating x402 agent client...")

    client = X402PaymentClient(
        solana_rpc_url=SOLANA_RPC,
        agent_name="x402-demo-agent",
        keypair_path=os.getenv("ADMIN_KEYPAIR_PATH", "~/.config/solana/id.json"),
        private_key_b58=os.getenv("X402_PRIVATE_KEY") or None,
        backend_url=BACKEND_URL,
    )

    wallet = client.wallet_pubkey
    if wallet:
        console.print(f"  [green]✓[/green] Wallet loaded: [cyan]{wallet[:16]}…[/cyan]")
    else:
        console.print(f"  [yellow]⚠[/yellow] No keypair found — running in [bold]simulation mode[/bold]")
        console.print(f"    To use a real wallet: solana-keygen new (or set ADMIN_KEYPAIR_PATH)")

    console.print()

    # ── Step 3: Execute the x402 payment flow ─────────────────────────────
    console.print("[bold]Step 3[/bold] — Executing x402 payment flow...")
    console.print(f"  → GET {INTEL_URL}")

    t0 = time.time()
    intel = await client.fetch_with_payment(INTEL_URL, max_price_sol=0.01)
    elapsed = time.time() - t0

    if intel is None:
        console.print("[red]  ✗ Payment failed or server rejected it.[/red]")
        await client.close()
        return

    console.print(f"  [green]✓[/green] Payment accepted! Data received in {elapsed:.2f}s")
    console.print(f"  [green]✓[/green] Total spent: [bold]{client.total_spent_sol:.6f} SOL[/bold]")
    console.print()

    # ── Step 4: Display the premium intelligence ───────────────────────────
    console.print("[bold]Step 4[/bold] — Premium Intelligence received:\n")

    console.print(Panel(
        f"[dim]{intel.get('summary', 'No summary')}[/dim]",
        title="[cyan]Summary[/cyan]",
        border_style="dim cyan",
    ))

    sentiment = intel.get("sentimentSnapshot", {})
    s_color = {
        "bullish": "green", "bearish": "red", "neutral": "yellow"
    }.get(sentiment.get("overallSentiment", "neutral"), "white")

    console.print(f"\n  [bold]Market Sentiment:[/bold] "
                  f"[{s_color}]{sentiment.get('overallSentiment', '?').upper()}[/{s_color}] "
                  f"(score: {sentiment.get('score', 0):+.3f}, "
                  f"fear/greed: {sentiment.get('fearGreedIndex', 50)}/100)")

    hot_markets = intel.get("hotMarkets", [])
    if hot_markets:
        table = Table(title="\n[bold]Hot Markets + Signals[/bold]", show_lines=True)
        table.add_column("Market", style="cyan", max_width=45)
        table.add_column("YES%", justify="right")
        table.add_column("Signal", justify="center")
        table.add_column("Edge", justify="right")
        for m in hot_markets:
            sig = m.get("intelSignal", "wait")
            sig_color = "green" if sig == "buy_yes" else "red" if sig == "buy_no" else "yellow"
            table.add_row(
                m.get("question", "")[:44],
                f"{m.get('yesPrice', 0):.0%}",
                Text(sig.upper(), style=sig_color),
                f"{m.get('edgeEstimate', 0):.3f}",
            )
        console.print(table)

    alpha = intel.get("alphaSignals", [])
    if alpha:
        console.print("\n  [bold]Alpha Signals:[/bold]")
        for sig in alpha:
            console.print(f"  • [{sig.get('type','?')}] {sig.get('description','')[:90]}")
            console.print(f"    strength: {sig.get('strength', 0):.2f}  |  "
                          f"categories: {', '.join(sig.get('affectedCategories', []))}")

    console.print()
    console.print(Panel(
        f"[green bold]x402 flow complete![/green bold]\n"
        f"Payments made: [bold]{client.payment_count}[/bold]\n"
        f"Total SOL spent: [bold]{client.total_spent_sol:.6f}[/bold]\n"
        f"Intelligence data: [bold]{len(json.dumps(intel))} bytes[/bold]",
        title="[green]Result[/green]",
        border_style="green",
    ))

    await client.close()


if __name__ == "__main__":
    asyncio.run(run_demo())
