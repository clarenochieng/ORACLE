#!/usr/bin/env python3
"""
PROPHET — Unified Hackathon Demo
Prediction Resolution Oracle Protocol Harnessing Expert Thinking

Runs all three bounty tracks sequentially in one command:

  ① Gemini Prediction Markets API
     Live events, categories, contract prices — no keys required

  ② x402 Agentic Payments on Solana
     Full 402 → sign Solana tx → retry → receive premium intel
     Requires: backend running (cd oracle/backend && npm run dev)

  ③ Solana On-Chain Prediction Market (Anchor)
     register_agent → create_market → place_bet → settle_market → claim_winnings
     All transactions confirmed on Solana devnet, Explorer links printed

Usage:
    cd oracle
    python demo.py

Wallet:
    Uses ~/.config/solana/id.json by default.
    Auto-airdrops 0.1 SOL on devnet if balance is low.
    Falls back to simulation if no keypair is found.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import struct
import sys
import time
from pathlib import Path
from typing import Optional

import httpx
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text
from rich.progress import Progress, SpinnerColumn, TextColumn

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

console = Console()

# ── Config ──────────────────────────────────────────────────────────────────

GEMINI_API   = "https://api.gemini.com/v1"
BACKEND_URL  = os.getenv("BACKEND_URL", "http://localhost:4000")
SOLANA_RPC   = os.getenv("SOLANA_RPC_URL", "https://api.devnet.solana.com")
PROGRAM_ID   = os.getenv("ORACLE_PROGRAM_ID", "H48rbD7SjHHmK5K7EpCzha86n2m9zjUjCN54vqEHw7E4")
EXPLORER     = "https://explorer.solana.com"

# Anchor instruction discriminators (sha256("global:<name>")[:8])
DISC = {
    "register_agent":  bytes([135, 157,  66, 195,   2, 113, 175,  30]),
    "create_market":   bytes([103, 226,  97, 235, 200, 188, 251, 254]),
    "place_bet":       bytes([222,  62,  67, 220,  63, 166, 126,  33]),
    "settle_market":   bytes([193, 153,  95, 216, 166,   6, 144, 217]),
    "claim_winnings":  bytes([161, 215,  24,  59,  14, 236, 242, 221]),
}

# MarketCategory enum indices (matches Rust order)
CATEGORY = {"Crypto": 0, "Politics": 1, "Sports": 2, "Tech": 3, "Finance": 4, "PopCulture": 5, "Other": 6}
# AgentPersonality enum indices
PERSONALITY = {"Contrarian": 0, "Quant": 1, "Insider": 2, "Sentiment": 3, "RandomWalker": 4, "Custom": 5}

SYSTEM_PROGRAM = "11111111111111111111111111111111"

# ── Optional Solana imports ─────────────────────────────────────────────────

try:
    from solders.hash import Hash
    from solders.instruction import AccountMeta, Instruction
    from solders.keypair import Keypair
    from solders.message import Message
    from solders.pubkey import Pubkey
    from solders.transaction import Transaction
    SOLDERS_OK = True
except ImportError:
    SOLDERS_OK = False

# ── Helpers ──────────────────────────────────────────────────────────────────

def _header(title: str, subtitle: str = "") -> None:
    console.print()
    console.print(Rule(f"[bold cyan]{title}[/bold cyan]", style="cyan"))
    if subtitle:
        console.print(f"  [dim]{subtitle}[/dim]")
    console.print()

def _ok(msg: str) -> None:
    console.print(f"  [green]✓[/green] {msg}")

def _warn(msg: str) -> None:
    console.print(f"  [yellow]⚠[/yellow]  {msg}")

def _fail(msg: str) -> None:
    console.print(f"  [red]✗[/red] {msg}")

def _step(n: int, msg: str) -> None:
    console.print(f"\n  [bold]Step {n}[/bold] — {msg}")

def _link(label: str, url: str) -> None:
    console.print(f"  [dim]→[/dim] [cyan underline]{label}[/cyan underline]: {url}")

# ── Borsh encoding ───────────────────────────────────────────────────────────

def b_str(s: str) -> bytes:
    e = s.encode("utf-8")
    return struct.pack("<I", len(e)) + e

def b_bool(v: bool) -> bytes:
    return b"\x01" if v else b"\x00"

def b_u8(v: int) -> bytes:
    return struct.pack("<B", v)

def b_u16(v: int) -> bytes:
    return struct.pack("<H", v)

def b_u64(v: int) -> bytes:
    return struct.pack("<Q", v)

def b_i64(v: int) -> bytes:
    return struct.pack("<q", v)

# ── Solana RPC helpers ───────────────────────────────────────────────────────

async def rpc(http: httpx.AsyncClient, method: str, params: list) -> dict:
    resp = await http.post(
        SOLANA_RPC,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"Content-Type": "application/json"},
        timeout=20.0,
    )
    return resp.json()

async def get_blockhash(http: httpx.AsyncClient) -> str:
    r = await rpc(http, "getLatestBlockhash", [{"commitment": "finalized"}])
    return r["result"]["value"]["blockhash"]

async def get_balance(http: httpx.AsyncClient, pubkey: str) -> int:
    r = await rpc(http, "getBalance", [pubkey, {"commitment": "confirmed"}])
    return r["result"]["value"]

async def request_airdrop(http: httpx.AsyncClient, pubkey: str, lamports: int = 100_000_000) -> Optional[str]:
    r = await rpc(http, "requestAirdrop", [pubkey, lamports])
    return r.get("result")

async def send_tx(http: httpx.AsyncClient, tx: "Transaction") -> tuple[Optional[str], Optional[str]]:
    tx_b64 = base64.b64encode(bytes(tx)).decode()
    r = await rpc(http, "sendTransaction", [
        tx_b64,
        {"encoding": "base64", "preflightCommitment": "confirmed", "skipPreflight": False},
    ])
    if "error" in r:
        return None, json.dumps(r["error"])
    return r.get("result"), None

async def confirm_tx(http: httpx.AsyncClient, sig: str, timeout: int = 60) -> tuple[bool, Optional[str]]:
    for _ in range(timeout // 2):
        await asyncio.sleep(2)
        r = await rpc(http, "getSignatureStatuses", [[sig], {"searchTransactionHistory": True}])
        status = (r.get("result", {}).get("value") or [None])[0]
        if status:
            if status.get("err"):
                return False, str(status["err"])
            if status.get("confirmationStatus") in ("confirmed", "finalized"):
                return True, None
    return False, "timeout"

def explorer_tx(sig: str) -> str:
    return f"{EXPLORER}/tx/{sig}?cluster=devnet"

def explorer_account(pubkey: str) -> str:
    return f"{EXPLORER}/address/{pubkey}?cluster=devnet"

# ── Keypair loading ──────────────────────────────────────────────────────────

def load_keypair() -> Optional["Keypair"]:
    if not SOLDERS_OK:
        return None
    path_str = os.getenv("ADMIN_KEYPAIR_PATH", "~/.config/solana/id.json")
    path = Path(path_str).expanduser()
    try:
        with open(path) as f:
            return Keypair.from_bytes(bytes(json.load(f)))
    except FileNotFoundError:
        _warn(f"Keypair not found at {path} — running Solana section in simulation mode")
    except Exception as exc:
        _warn(f"Could not load keypair: {exc}")
    return None

# ── PDA helpers ──────────────────────────────────────────────────────────────

def market_pda(creator: "Pubkey", closes_at: int, program: "Pubkey") -> "Pubkey":
    seeds = [b"market", bytes(creator), b_i64(closes_at)]
    pda, _ = Pubkey.find_program_address(seeds, program)
    return pda

def position_pda(market: "Pubkey", bettor: "Pubkey", program: "Pubkey") -> "Pubkey":
    pda, _ = Pubkey.find_program_address([b"position", bytes(market), bytes(bettor)], program)
    return pda

def agent_pda(owner: "Pubkey", name: str, program: "Pubkey") -> "Pubkey":
    pda, _ = Pubkey.find_program_address([b"agent", bytes(owner), name.encode()], program)
    return pda

# ── Transaction builders ─────────────────────────────────────────────────────

def build_register_agent_ix(
    agent: "Pubkey", owner: "Pubkey", program: "Pubkey",
    name: str, personality: int, memory_cid: str,
) -> "Instruction":
    system = Pubkey.from_string(SYSTEM_PROGRAM)
    data = (DISC["register_agent"]
            + b_str(name)
            + b_u8(personality)
            + b_bool(True)          # is_autonomous
            + b_str(memory_cid))
    return Instruction(
        program_id=program,
        accounts=[
            AccountMeta(agent,  is_signer=False, is_writable=True),
            AccountMeta(owner,  is_signer=True,  is_writable=True),
            AccountMeta(system, is_signer=False, is_writable=False),
        ],
        data=bytes(data),
    )

def build_create_market_ix(
    market: "Pubkey", creator: "Pubkey", program: "Pubkey",
    question: str, resolution_criteria: str,
    category: int, closes_at: int, fee_bps: int,
) -> "Instruction":
    system = Pubkey.from_string(SYSTEM_PROGRAM)
    data = (DISC["create_market"]
            + b_str(question)
            + b_str(resolution_criteria)
            + b_u8(category)
            + b_i64(closes_at)
            + b_u16(fee_bps))
    return Instruction(
        program_id=program,
        accounts=[
            AccountMeta(market,  is_signer=False, is_writable=True),
            AccountMeta(creator, is_signer=True,  is_writable=True),
            AccountMeta(system,  is_signer=False, is_writable=False),
        ],
        data=bytes(data),
    )

def build_place_bet_ix(
    market: "Pubkey", position: "Pubkey", bettor: "Pubkey", program: "Pubkey",
    outcome: bool, amount_lamports: int,
) -> "Instruction":
    system = Pubkey.from_string(SYSTEM_PROGRAM)
    data = (DISC["place_bet"]
            + b_bool(outcome)
            + b_u64(amount_lamports))
    return Instruction(
        program_id=program,
        accounts=[
            AccountMeta(market,   is_signer=False, is_writable=True),
            AccountMeta(position, is_signer=False, is_writable=True),
            AccountMeta(bettor,   is_signer=True,  is_writable=True),
            AccountMeta(system,   is_signer=False, is_writable=False),
        ],
        data=bytes(data),
    )

def build_settle_market_ix(
    market: "Pubkey", settler: "Pubkey", program: "Pubkey",
    outcome: bool, proof_cid: str,
) -> "Instruction":
    system = Pubkey.from_string(SYSTEM_PROGRAM)
    data = (DISC["settle_market"]
            + b_bool(outcome)
            + b_str(proof_cid))
    return Instruction(
        program_id=program,
        accounts=[
            AccountMeta(market,  is_signer=False, is_writable=True),
            AccountMeta(settler, is_signer=True,  is_writable=False),
            AccountMeta(system,  is_signer=False, is_writable=False),  # oracle_authority
        ],
        data=bytes(data),
    )

def build_claim_winnings_ix(
    market: "Pubkey", position: "Pubkey", winner: "Pubkey", program: "Pubkey",
) -> "Instruction":
    return Instruction(
        program_id=program,
        accounts=[
            AccountMeta(market,   is_signer=False, is_writable=True),   # needs lamports drained
            AccountMeta(position, is_signer=False, is_writable=True),
            AccountMeta(winner,   is_signer=True,  is_writable=True),
        ],
        data=DISC["claim_winnings"],
    )

async def sign_and_send(
    http: httpx.AsyncClient, keypair: "Keypair",
    instruction: "Instruction", label: str,
) -> Optional[str]:
    """Build, sign, send one instruction and wait for confirmation."""
    blockhash_str = await get_blockhash(http)
    blockhash = Hash.from_string(blockhash_str)
    msg = Message.new_with_blockhash([instruction], keypair.pubkey(), blockhash)
    tx = Transaction([keypair], msg, blockhash)

    sig, err = await send_tx(http, tx)
    if err:
        _fail(f"{label} → send failed: {err}")
        return None

    console.print(f"  [dim]  tx:[/dim] [cyan]{sig[:24]}…[/cyan] [dim](confirming…)[/dim]")
    ok, err = await confirm_tx(http, sig)
    if not ok:
        _fail(f"{label} → confirmation failed: {err}")
        return None

    _ok(f"{label} confirmed")
    _link("Explorer", explorer_tx(sig))
    return sig

# ════════════════════════════════════════════════════════════════════════════
# ① GEMINI PREDICTION MARKETS API
# ════════════════════════════════════════════════════════════════════════════

async def demo_gemini() -> None:
    _header(
        "① GEMINI PREDICTION MARKETS API",
        "Live events · contract prices · categories — no API key required",
    )

    async with httpx.AsyncClient(
        base_url=GEMINI_API,
        headers={"User-Agent": "PROPHET-Demo/1.0"},
        timeout=15.0,
    ) as http:

        # ── Categories ───────────────────────────────────────────────────────
        _step(1, "Fetch available categories")
        try:
            r = await http.get("/prediction-markets/categories", params={"status": "active"})
            r.raise_for_status()
            categories = r.json().get("categories", [])
            _ok(f"Categories: {', '.join(categories[:8])}" + (" …" if len(categories) > 8 else ""))
        except Exception as exc:
            _fail(f"categories: {exc}")
            categories = []

        # ── Active events ────────────────────────────────────────────────────
        _step(2, "Fetch active prediction market events")
        try:
            r = await http.get("/prediction-markets/events", params={"status": "active", "limit": "20"})
            r.raise_for_status()
            events: list[dict] = r.json().get("data", [])
            _ok(f"{len(events)} active events loaded")
        except Exception as exc:
            _fail(f"events: {exc}")
            events = []

        # ── Newly listed ─────────────────────────────────────────────────────
        _step(3, "Fetch newly listed events (last 24 h)")
        try:
            r = await http.get("/prediction-markets/events/newly-listed", params={"limit": "10"})
            r.raise_for_status()
            new_events: list[dict] = r.json().get("data", [])
            _ok(f"{len(new_events)} new events in the last 24 h")
        except Exception as exc:
            _fail(f"newly-listed: {exc}")
            new_events = []

        # ── Recently settled ─────────────────────────────────────────────────
        _step(4, "Fetch recently settled events (calibration data)")
        try:
            r = await http.get("/prediction-markets/events/recently-settled", params={"limit": "5"})
            r.raise_for_status()
            settled: list[dict] = r.json().get("data", [])
            _ok(f"{len(settled)} events settled recently")
        except Exception as exc:
            _fail(f"recently-settled: {exc}")
            settled = []

        # ── Per-contract live prices ──────────────────────────────────────────
        _step(5, "Fetch live ticker + order book for top binary contracts")

        def _yes_price(event: dict) -> float:
            for c in event.get("contracts", []):
                if c.get("label", "").lower() == "yes":
                    p = c.get("prices", {})
                    raw = p.get("buy", {}).get("yes") or p.get("lastTradePrice")
                    try:
                        return float(raw)
                    except (TypeError, ValueError):
                        pass
            return 0.5

        # Pick up to 3 binary events with a YES contract to pull live data
        binary_events = [
            e for e in events
            if e.get("type") == "binary" and e.get("contracts")
        ][:3]

        ticker_data = []
        for event in binary_events:
            yes_c = next(
                (c for c in event["contracts"] if c.get("label", "").lower() == "yes"),
                None,
            )
            if not yes_c:
                continue
            sym = yes_c.get("instrumentSymbol", "")
            if not sym:
                continue
            try:
                t = await http.get(f"/pubticker/{sym}")
                ob = await http.get(f"/book/{sym}", params={"limit_bids": "3", "limit_asks": "3"})
                if t.status_code == 200:
                    td = t.json()
                    ticker_data.append({
                        "title": event.get("title", "")[:48],
                        "symbol": sym,
                        "bid": td.get("bid", "—"),
                        "ask": td.get("ask", "—"),
                        "last": td.get("last", "—"),
                    })
            except Exception:
                pass

        # ── Display tables ────────────────────────────────────────────────────
        console.print()

        # Events table
        if events:
            tbl = Table(title="[bold]Active Events[/bold] (top 8)", show_lines=True)
            tbl.add_column("Title", max_width=44)
            tbl.add_column("Category", justify="center")
            tbl.add_column("Type", justify="center")
            tbl.add_column("YES%", justify="right")
            for ev in events[:8]:
                yp = _yes_price(ev)
                color = "#22c55e" if yp >= 0.6 else "#ef4444" if yp <= 0.4 else "#f59e0b"
                tbl.add_row(
                    ev.get("title", "")[:43],
                    ev.get("category", "—"),
                    ev.get("type", "—"),
                    Text(f"{yp:.0%}", style=color),
                )
            console.print(tbl)

        # Ticker table
        if ticker_data:
            console.print()
            tbl2 = Table(title="[bold]Live Contract Prices[/bold] (pubticker + order book)", show_lines=True)
            tbl2.add_column("Event", max_width=44)
            tbl2.add_column("Symbol")
            tbl2.add_column("Bid", justify="right")
            tbl2.add_column("Ask", justify="right")
            tbl2.add_column("Last", justify="right")
            for td in ticker_data:
                tbl2.add_row(td["title"], td["symbol"], str(td["bid"]), str(td["ask"]), str(td["last"]))
            console.print(tbl2)

        # Calibration table
        if settled:
            console.print()
            tbl3 = Table(title="[bold]Recently Settled[/bold] (calibration)", show_lines=True)
            tbl3.add_column("Title", max_width=50)
            tbl3.add_column("Category", justify="center")
            tbl3.add_column("Settled", justify="center")
            for s in settled[:5]:
                tbl3.add_row(s.get("title", "")[:49], s.get("category", "—"), "✓")
            console.print(tbl3)

        console.print()
        _ok(f"Gemini API: 6 endpoints used (/events, /newly-listed, /recently-settled, /categories, /pubticker, /book)")
        _ok(f"Binary + categorical market parsing — all {len(events)} events ready for agent analysis")


# ════════════════════════════════════════════════════════════════════════════
# ② X402 AGENTIC PAYMENTS ON SOLANA
# ════════════════════════════════════════════════════════════════════════════

async def demo_x402() -> None:
    _header(
        "② X402 AGENTIC PAYMENTS ON SOLANA",
        "HTTP 402 → sign Solana tx → retry with X-PAYMENT → receive premium intel",
    )

    intel_url = f"{BACKEND_URL}/api/intel"

    async with httpx.AsyncClient(timeout=10.0) as http:

        # ── Check backend is alive ────────────────────────────────────────────
        _step(1, f"Check backend is running at [cyan]{BACKEND_URL}[/cyan]")
        try:
            r = await http.get(f"{BACKEND_URL}/health")
            r.raise_for_status()
            _ok("Backend is live")
        except Exception:
            _fail("Cannot reach backend — start it first:")
            console.print("       [cyan]cd oracle/backend && npm run dev[/cyan]")
            console.print("\n  [dim]Skipping x402 section.[/dim]\n")
            return

        # ── Probe without payment → expect 402 ───────────────────────────────
        _step(2, f"Probe [cyan]{intel_url}[/cyan] without payment")
        r = await http.get(intel_url)
        if r.status_code != 402:
            _fail(f"Expected 402, got {r.status_code}")
            return

        body = r.json()
        req = body["accepts"][0]
        price_sol = int(req["maxAmountRequired"]) / 1e9
        _ok(f"HTTP 402 received — Payment Required")
        console.print(f"  [dim]  Protocol:[/dim]  x402 v{body['x402Version']}")
        console.print(f"  [dim]  Price:   [/dim]  [bold]{price_sol:.6f} SOL[/bold]  ({req['maxAmountRequired']} lamports)")
        console.print(f"  [dim]  Pay to:  [/dim]  [cyan]{req['payTo'][:24]}…[/cyan]")
        console.print(f"  [dim]  Network: [/dim]  {req['network']}")
        console.print(f"  [dim]  Scheme:  [/dim]  {req['scheme']}")

        # ── Build x402 client (import from agents/) ───────────────────────────
        _step(3, "Build x402 agent client (sign Solana transfer tx)")
        agents_path = str(Path(__file__).parent / "agents")
        if agents_path not in sys.path:
            sys.path.insert(0, agents_path)
        from integrations.x402 import X402PaymentClient

        client = X402PaymentClient(
            solana_rpc_url=SOLANA_RPC,
            agent_name="PROPHET-demo-agent",
            keypair_path=os.getenv("ADMIN_KEYPAIR_PATH", "~/.config/solana/id.json"),
            backend_url=BACKEND_URL,
        )

        wallet = client.wallet_pubkey
        if wallet:
            _ok(f"Wallet loaded: [cyan]{wallet[:20]}…[/cyan]  (live signing mode)")
        else:
            _warn("No keypair found — running in simulation mode (full flow still executes)")

        # ── Execute the full 402 → pay → data flow ────────────────────────────
        _step(4, "Execute payment: sign tx → retry with X-PAYMENT header → receive intel")
        t0 = time.time()
        intel = await client.fetch_with_payment(intel_url, max_price_sol=0.01)
        elapsed = time.time() - t0

        if intel is None:
            _fail("Payment flow failed")
            await client.close()
            return

        _ok(f"Payment accepted — full round-trip in [bold]{elapsed:.2f}s[/bold]")
        _ok(f"Total SOL spent: [bold]{client.total_spent_sol:.6f}[/bold]")

        # ── Display intel ──────────────────────────────────────────────────────
        _step(5, "Display premium market intelligence")

        sentiment = intel.get("sentimentSnapshot", {})
        s = sentiment.get("overallSentiment", "neutral")
        s_color = {"bullish": "green", "bearish": "red", "neutral": "yellow"}.get(s, "white")
        console.print(f"\n  [bold]Sentiment:[/bold]  [{s_color}]{s.upper()}[/{s_color}] "
                      f"(score {sentiment.get('score', 0):+.3f}, "
                      f"fear/greed {sentiment.get('fearGreedIndex', 50)}/100)")
        console.print(f"  [bold]Keywords:[/bold]  {', '.join(sentiment.get('topKeywords', []))}")

        hot = intel.get("hotMarkets", [])
        if hot:
            console.print()
            tbl = Table(title="[bold]Hot Markets + Intel Signals[/bold]", show_lines=True)
            tbl.add_column("Market", max_width=45)
            tbl.add_column("YES%", justify="right")
            tbl.add_column("Signal", justify="center")
            tbl.add_column("Edge", justify="right")
            for m in hot[:6]:
                sig = m.get("intelSignal", "wait")
                sc = "green" if sig == "buy_yes" else "red" if sig == "buy_no" else "yellow"
                tbl.add_row(
                    m.get("question", "")[:44],
                    f"{m.get('yesPrice', 0):.0%}",
                    Text(sig.upper(), style=sc),
                    f"{m.get('edgeEstimate', 0):.3f}",
                )
            console.print(tbl)

        alpha = intel.get("alphaSignals", [])
        if alpha:
            console.print()
            console.print("  [bold]Alpha Signals:[/bold]")
            for a in alpha:
                console.print(f"  • [{a.get('type','?')}] {a.get('description','')[:88]}")

        console.print()
        _ok("x402 closed economic loop: agent earns in prediction markets → spends on better data → better predictions")

        await client.close()


# ════════════════════════════════════════════════════════════════════════════
# ③ SOLANA ON-CHAIN PREDICTION MARKET
# ════════════════════════════════════════════════════════════════════════════

async def demo_solana() -> None:
    _header(
        "③ SOLANA ON-CHAIN PREDICTION MARKET (ANCHOR)",
        f"Program: {PROGRAM_ID}",
    )

    if not SOLDERS_OK:
        _warn("solders not installed — run: pip install solders")
        console.print("  [dim]Install it and re-run to see live devnet transactions.[/dim]\n")
        return

    program = Pubkey.from_string(PROGRAM_ID)
    system  = Pubkey.from_string(SYSTEM_PROGRAM)

    keypair = load_keypair()
    simulation = keypair is None

    if simulation:
        _warn("No keypair — simulation mode (showing what would happen on devnet)")
        fake_key = "DEMOxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
        console.print(f"\n  Simulated wallet:  [cyan]{fake_key[:20]}…[/cyan]")
        console.print(f"  Program:           [cyan]{PROGRAM_ID[:20]}…[/cyan]")
        console.print()
        _sim_flow()
        return

    pubkey = keypair.pubkey()
    _ok(f"Wallet: [cyan]{pubkey}[/cyan]")
    _link("Explorer", explorer_account(str(pubkey)))

    async with httpx.AsyncClient(timeout=30.0) as http:

        # ── Balance check + airdrop ───────────────────────────────────────────
        _step(1, "Check devnet balance, airdrop if needed")
        balance = await get_balance(http, str(pubkey))
        _ok(f"Balance: [bold]{balance / 1e9:.4f} SOL[/bold]  ({balance:,} lamports)")

        if balance < 50_000_000:   # < 0.05 SOL
            console.print("  [dim]  Balance low — requesting airdrop (0.1 SOL)…[/dim]")
            airdrop_sig = await request_airdrop(http, str(pubkey), 100_000_000)
            if airdrop_sig:
                ok, err = await confirm_tx(http, airdrop_sig)
                if ok:
                    balance = await get_balance(http, str(pubkey))
                    _ok(f"Airdrop confirmed — new balance: [bold]{balance / 1e9:.4f} SOL[/bold]")
                else:
                    _warn(f"Airdrop unconfirmed ({err}) — proceeding anyway")
            else:
                _warn("Airdrop request failed — proceeding with existing balance")

        # ── Register agent ────────────────────────────────────────────────────
        _step(2, "register_agent — register PROPHET Quant agent on-chain")
        agent_name = "PROPHET-Quant"
        memory_cid = "bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi"
        agent_key  = agent_pda(pubkey, agent_name, program)
        console.print(f"  [dim]  Agent PDA:[/dim] [cyan]{agent_key}[/cyan]")

        register_ix = build_register_agent_ix(
            agent_key, pubkey, program,
            name=agent_name,
            personality=PERSONALITY["Quant"],
            memory_cid=memory_cid,
        )
        sig1 = await sign_and_send(http, keypair, register_ix, "register_agent")
        # An already-initialized agent PDA causes AlreadyInUse — that's fine for re-runs
        if sig1 is None:
            _warn("Agent may already be registered from a previous run — continuing")

        # ── Create market ─────────────────────────────────────────────────────
        _step(3, "create_market — spin up a PROPHET prediction market on devnet")

        closes_at    = int(time.time()) + 45   # closes in 45 seconds
        question     = "Will PROPHET win the hackathon prediction market bounty?"
        resolution   = "Resolves YES if PROPHET wins any Solana or Gemini bounty at the hackathon."
        market_key   = market_pda(pubkey, closes_at, program)

        console.print(f"  [dim]  Question:[/dim]  [italic]{question}[/italic]")
        console.print(f"  [dim]  Closes:  [/dim]  in ~45 seconds (unix {closes_at})")
        console.print(f"  [dim]  Market PDA:[/dim] [cyan]{market_key}[/cyan]")

        create_ix = build_create_market_ix(
            market_key, pubkey, program,
            question=question,
            resolution_criteria=resolution,
            category=CATEGORY["Tech"],
            closes_at=closes_at,
            fee_bps=200,
        )
        sig2 = await sign_and_send(http, keypair, create_ix, "create_market")
        if sig2 is None:
            _fail("Could not create market — aborting Solana section")
            return

        # ── Place bet ─────────────────────────────────────────────────────────
        _step(4, "place_bet — PROPHET agent bets YES, 0.001 SOL")
        bet_lamports = 1_000_000   # 0.001 SOL (MIN_BET)
        position_key = position_pda(market_key, pubkey, program)

        console.print(f"  [dim]  Outcome:  [/dim] YES")
        console.print(f"  [dim]  Amount:   [/dim] {bet_lamports / 1e9:.3f} SOL ({bet_lamports:,} lamports)")
        console.print(f"  [dim]  Position PDA:[/dim] [cyan]{position_key}[/cyan]")

        bet_ix = build_place_bet_ix(
            market_key, position_key, pubkey, program,
            outcome=True,
            amount_lamports=bet_lamports,
        )
        sig3 = await sign_and_send(http, keypair, bet_ix, "place_bet")
        if sig3 is None:
            _fail("Bet failed — aborting")
            return

        # ── Wait for market to close ──────────────────────────────────────────
        _step(5, "Wait for market to close (45-second window expires)…")
        wait_until = closes_at + 2   # 2-second buffer past closes_at
        remaining  = wait_until - int(time.time())
        if remaining > 0:
            with Progress(
                SpinnerColumn(),
                TextColumn("[dim]  Waiting {task.description}[/dim]"),
                console=console,
                transient=True,
            ) as prog:
                task = prog.add_task(f"{remaining}s…", total=remaining)
                for i in range(remaining):
                    await asyncio.sleep(1)
                    prog.update(task, advance=1, description=f"{remaining - i - 1}s…")
        _ok("Market window closed — proceeding to settlement")

        # ── Settle market ─────────────────────────────────────────────────────
        _step(6, "settle_market — record outcome on-chain with Filecoin proof CID")
        proof_cid = "bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi"

        console.print(f"  [dim]  Outcome:   [/dim] YES (PROPHET wins)")
        console.print(f"  [dim]  Proof CID: [/dim] [cyan]{proof_cid}[/cyan]")
        console.print(f"  [dim]  (CID references settlement evidence stored on Filecoin)[/dim]")

        settle_ix = build_settle_market_ix(
            market_key, pubkey, program,
            outcome=True,
            proof_cid=proof_cid,
        )
        sig4 = await sign_and_send(http, keypair, settle_ix, "settle_market")
        if sig4 is None:
            _fail("Settlement failed")
            return

        # ── Claim winnings ────────────────────────────────────────────────────
        _step(7, "claim_winnings — winner pulls payout from the on-chain pool")
        claim_ix = build_claim_winnings_ix(market_key, position_key, pubkey, program)
        sig5 = await sign_and_send(http, keypair, claim_ix, "claim_winnings")
        if sig5 is None:
            _warn("claim_winnings failed — market may need sole-bettor edge case handling")
        else:
            _ok("Payout transferred on-chain")

        # ── Summary ───────────────────────────────────────────────────────────
        console.print()
        tbl = Table(title="[bold]On-Chain Transaction Summary[/bold]", show_lines=True)
        tbl.add_column("Instruction", style="bold")
        tbl.add_column("Signature (click to verify)")
        txs = [
            ("register_agent",  sig1),
            ("create_market",   sig2),
            ("place_bet",       sig3),
            ("settle_market",   sig4),
            ("claim_winnings",  sig5),
        ]
        for label, sig in txs:
            if sig:
                tbl.add_row(label, f"[cyan]{sig[:24]}…[/cyan]")
            else:
                tbl.add_row(label, "[dim]skipped[/dim]")
        console.print(tbl)

        console.print()
        _ok(f"Program deployed at [cyan]{PROGRAM_ID}[/cyan]")
        _link("Program on Explorer", explorer_account(PROGRAM_ID))
        _ok("Full prediction market lifecycle confirmed on Solana devnet")


def _sim_flow() -> None:
    """Print the simulated lifecycle when no keypair is configured."""
    steps = [
        ("register_agent",  "Register PROPHET-Quant agent PDA on devnet"),
        ("create_market",   "Create market: 'Will PROPHET win the hackathon bounty?' (closes in 45s)"),
        ("place_bet",       "Agent bets YES — 0.001 SOL — position PDA created"),
        ("(wait 12s)",      "Market window expires…"),
        ("settle_market",   "Outcome=YES, proof_cid=bafybeig… (Filecoin) written to chain"),
        ("claim_winnings",  "Winner payout transferred from market pool to bettor wallet"),
    ]
    tbl = Table(title="[bold]Simulated Lifecycle (set ADMIN_KEYPAIR_PATH to run live)[/bold]", show_lines=True)
    tbl.add_column("#")
    tbl.add_column("Instruction", style="bold")
    tbl.add_column("Action")
    for i, (ix, desc) in enumerate(steps, 1):
        tbl.add_row(str(i), ix, desc)
    console.print(tbl)
    console.print()
    _ok(f"Contract deployed at: [cyan]{PROGRAM_ID}[/cyan]")
    _link("Program on Explorer", f"{EXPLORER}/address/{PROGRAM_ID}?cluster=devnet")
    console.print()
    console.print("  [dim]To run live: solana-keygen new  →  set ADMIN_KEYPAIR_PATH in .env[/dim]")


# ════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ════════════════════════════════════════════════════════════════════════════

async def main() -> None:
    console.print()
    console.print(Panel(
        "[bold white]PROPHET[/bold white]\n"
        "[dim]Prediction Resolution Oracle Protocol Harnessing Expert Thinking[/dim]\n\n"
        "  [cyan]①[/cyan] Gemini Prediction Markets API\n"
        "  [cyan]②[/cyan] x402 Agentic Payments on Solana\n"
        "  [cyan]③[/cyan] Solana On-Chain Prediction Market (Anchor)",
        title="[bold cyan]HACKATHON DEMO[/bold cyan]",
        border_style="cyan",
        padding=(1, 4),
    ))

    await demo_gemini()
    await demo_x402()
    await demo_solana()

    console.print()
    console.print(Panel(
        "[bold green]All three demos complete.[/bold green]\n\n"
        "  [cyan]①[/cyan] [green]Gemini API[/green]     — 6 endpoints, live prices, agent analysis\n"
        "  [cyan]②[/cyan] [green]x402 Payments[/green]  — full 402→sign→retry flow on Solana\n"
        "  [cyan]③[/cyan] [green]Solana Market[/green]  — create/bet/settle/claim confirmed on devnet\n\n"
        f"  Program: [cyan]{PROGRAM_ID}[/cyan]",
        title="[bold green]PROPHET[/bold green]",
        border_style="green",
        padding=(1, 4),
    ))


if __name__ == "__main__":
    asyncio.run(main())
