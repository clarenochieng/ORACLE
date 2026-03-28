#!/usr/bin/env bash
# ORACLE — start all services
# Usage: ./start.sh

set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo ""
echo "🔮  ORACLE — starting services"
echo ""

# ── 1. Backend ────────────────────────────────────────────────────────────────
echo "▶  Backend  (http://localhost:4000)"
cd "$ROOT/backend"
npm run dev &
BACKEND_PID=$!
cd "$ROOT"

# ── 2. Frontend ───────────────────────────────────────────────────────────────
echo "▶  Frontend (http://localhost:5173)"
cd "$ROOT/frontend"
npm run dev &
FRONTEND_PID=$!
cd "$ROOT"

# ── 3. Python agent swarm ─────────────────────────────────────────────────────
echo "▶  Agent swarm"
cd "$ROOT/agents"

if [ ! -d ".venv" ]; then
  echo "   Creating Python venv..."
  python3 -m venv .venv
fi

source .venv/bin/activate
pip install -q -r requirements.txt
python main.py &
SWARM_PID=$!
cd "$ROOT"

echo ""
echo "All services running. Press Ctrl+C to stop all."
echo ""
echo "  Frontend  →  http://localhost:5173"
echo "  API       →  http://localhost:4000"
echo "  Health    →  http://localhost:4000/health"
echo ""
echo "  x402 endpoints:"
echo "    GET  /api/intel           ← returns 402 (agents pay, then retry)"
echo "    GET  /api/intel/payments  ← live payment ledger"
echo ""

# Wait and forward Ctrl+C to all children
trap "echo ''; echo 'Stopping...'; kill $BACKEND_PID $FRONTEND_PID $SWARM_PID 2>/dev/null; exit 0" SIGINT SIGTERM
wait
