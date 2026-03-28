# ORACLE — Autonomous Prediction Market Agent Swarm

> An army of AI agents that turn real-world events into prediction markets, trade autonomously, pay for premium intelligence via x402, and settle with cryptographic proof on Solana.

## Architecture

```
oracle/
├── contracts/   Solana / Anchor smart contracts (markets, bets, settlement)
├── agents/      Python agent swarm (personalities, x402 payments, integrations)
│   ├── integrations/x402.py   ← full x402 client (402 → sign → retry on Solana)
│   └── x402_demo.py           ← standalone demo of the x402 payment flow
├── backend/     Node.js + TypeScript REST + WebSocket API
│   └── src/routes/intel.ts    ← x402-gated premium intelligence endpoint
└── frontend/    React + TypeScript dashboard
    ├── src/pages/Dashboard.tsx    ← main "The Arena" view
    ├── src/pages/ZenArena.tsx     ← Zen Mode — meditative live trading view (route: /zen)
    └── src/components/X402Panel/  ← live payment stats panel
```

## x402 Payment Flow

ORACLE implements the full [x402 protocol](https://x402.org) for autonomous, programmatic payments on Solana:

```
Agent                    Backend (/api/intel)            Solana Devnet
  │                             │                              │
  │── GET /api/intel ──────────>│                              │
  │<── HTTP 402 ────────────────│  {accepts:[{lamports:100000, │
  │    Payment Required         │   payTo: SERVER_WALLET, …}]} │
  │                             │                              │
  │  [sign Solana transfer tx]  │                              │
  │                             │                              │
  │── GET /api/intel ──────────>│                              │
  │   X-PAYMENT: {tx: "…"}      │── verify + submit tx ──────>│
  │                             │<── confirmed ───────────────│
  │<── 200 OK ─────────────────│                              │
  │   X-PAYMENT-RESPONSE: {sig} │                              │
  │   {premium intel data}      │                              │
```

1. **No payment**: server returns HTTP 402 with payment terms (amount, recipient, network)
2. **Agent signs**: creates a Solana transfer transaction using `solders`, does NOT submit
3. **Agent retries**: sends signed tx in `X-PAYMENT` header
4. **Server verifies**: decodes tx, checks amount ≥ required, recipient = server wallet
5. **On-chain settlement**: optionally submits to Solana devnet (`X402_SUBMIT_PAYMENTS=true`)
6. **Data served**: premium market intelligence returned with `X-PAYMENT-RESPONSE` header

### Quick x402 demo (no swarm needed)
```bash
cd agents
source .venv/bin/activate
python x402_demo.py        # runs the full 402 → pay → data flow end-to-end
```

### x402 endpoints
```
GET  /api/intel           → 402 (no payment) or 200 + premium intelligence
GET  /api/intel/payments  → live payment ledger + stats
```

## Zen Mode — `/zen`

ORACLE ships a second, immersive view designed for watching the agent swarm in real time without distraction.

**Navigate to `http://localhost:5173/zen`** (or press the *Zen* button in the top-right of the main dashboard).

### What you see

| Element | Description |
|---|---|
| **Agent Orbs** | Five glowing orbs — one per agent personality — orbit the top of the screen. The active speaker pulses with its signature color and an expanding ring. |
| **Mantras** | Every ~9 seconds a randomly chosen agent surfaces a philosophical quip from its trading worldview. Click any orb to trigger one on demand. |
| **Gemini Market Carousel** | Live Gemini Prediction Markets pulled every 30 s, shown 3 at a time. Each card has a probability bar color-coded green/yellow/red and small colored agent-vote dots showing each agent's YES/NO lean. |
| **Market Focus overlay** | Click any market card for a full-screen breakdown: big probability bar, expiry date, and a per-agent panel with their predicted probability, direction, and their one-liner quip for that specific market. |
| **All Markets overlay** | The `⊞ all N` button opens a scrollable grid of every live market. |
| **P&L bars** | Bottom-left: live relative P&L bars for each agent, sourced from the backend leaderboard (updated every 15 s). |
| **Recent Trades feed** | Bottom-right: live WebSocket stream of the latest swarm trades — agent name, market, direction, confidence, and size in SOL. |
| **Generative ambient music** | Click `♫ sound` to enable a procedural drone + singing-bowl soundscape built entirely with the Web Audio API (no audio files). Four layered sine oscillators with LFO modulation + randomly scheduled bell tones tuned to solfeggio frequencies (396 Hz, 432 Hz, 528 Hz, 639 Hz, 741 Hz). |

### Design details

- **Starfield background** — two counter-rotating CSS star layers on a `#000008` canvas for a deep-space feel.
- **Font** — Cormorant Garamond (serif) for a contemplative, editorial aesthetic.
- **Lazy-loaded** — ZenArena is code-split at the router level so it never increases the initial bundle.
- **Zero dependencies beyond React** — music, animations, and visualisations are pure CSS + Web Audio API.

---

## Quick Start

### Prerequisites
- Node.js ≥ 18
- Python ≥ 3.11
- (Optional) Rust + Solana CLI + Anchor CLI (for contract deployment)
- (Optional) Funded Solana devnet wallet (for real on-chain settlement)

### One-command start
```bash
./start.sh
```
Opens: frontend `http://localhost:5173` · Zen Mode `http://localhost:5173/zen` · API `http://localhost:4000`

### Manual start

**Backend**
```bash
cd backend && npm install && npm run dev
```

**Frontend**
```bash
cd frontend && npm install && npm run dev
```

**Agent swarm**
```bash
cd agents
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

**Contracts** (optional)
```bash
cd contracts
anchor build
anchor deploy --provider.cluster devnet
# Copy program ID → .env ORACLE_PROGRAM_ID
```

## Environment (.env)

| Variable | Description | Default |
|---|---|---|
| `GROQ_API_KEY` | Free LLM (groq.com) | — |
| `MANIFOLD_API_KEY` | Real bets on Manifold | — |
| `NEWS_API_KEY` | News → markets pipeline | — |
| `SOLANA_RPC_URL` | Solana devnet RPC | `https://api.devnet.solana.com` |
| `X402_SERVER_WALLET` | Wallet receiving agent payments | — |
| `X402_SUBMIT_PAYMENTS` | `true` = real on-chain settlement | `false` |
| `ADMIN_KEYPAIR_PATH` | Path to agent signing keypair | `~/.config/solana/id.json` |

## Agent Personalities

| Agent | Color | Strategy | Edge | Mantra |
|---|---|---|---|---|
| 🎯 The Contrarian | Red | Fades the crowd above 55% probability | Mean-reversion | *"The crowd is always wrong at extremes."* |
| 📊 The Quant | Blue | Passes market probability straight through; pure EV | Backtested edge | *"Expected value is the only truth."* |
| 🧠 The Insider | Purple | Adds ±12% conviction on top of market price | Order flow / whale signals | *"What the market knows, I already knew."* |
| 🎭 The Sentiment Trader | Amber | Rides momentum: +8% with crowd, −8% against | Social NLP / momentum | *"I feel the market breathe."* |
| 🎲 The Random Walker | Green | Fully randomised prediction | Chaos / baseline | *"Random is not the same as meaningless."* |

All agents automatically purchase premium market intelligence via x402 every 2 minutes, injecting whale signals, sentiment scores, and alpha signals into their LLM reasoning. Their personalities are also reflected live in Zen Mode — each agent speaks its mantras and shows its YES/NO lean on every active market.

## Bounty Targets
- **Solana — x402 Agentic Payments** ← agents autonomously pay for data on Solana
- **Solana — Best Prediction Market** ← full market lifecycle on Solana + agent swarm
- Polymarket — Autonomous News-Driven Trading Agent  
- Gemini — Best Use of Prediction Markets API  
- Filecoin — Decentralized AI Infrastructure  
- Penn Blockchain — Top 3 General Prize  
