import { Router, Request, Response } from "express";
import { getAllAgents, getAgent, getLeaderboard, upsertAgent } from "../services/agentService";
import { broadcastToAll } from "../websocket/hub";
import { AgentStats, AgentPersonality } from "../types";

const router = Router();

router.get("/", (_req: Request, res: Response) => {
  res.json({ data: getAllAgents() });
});

router.get("/leaderboard", (_req: Request, res: Response) => {
  res.json({ data: getLeaderboard() });
});

// Called by the Python swarm after every trade / settlement to sync real stats.
// Accepts snake_case from Python and maps to camelCase AgentStats.
router.post("/stats", (req: Request, res: Response) => {
  const b = req.body;
  if (!b?.name || !b?.personality) {
    res.status(400).json({ error: "Missing required fields: name, personality" });
    return;
  }

  const existing = getAgent(b.name);
  const now = Math.floor(Date.now() / 1000);

  const updated: AgentStats = {
    name: b.name,
    personality: b.personality as AgentPersonality,
    emoji: b.emoji ?? existing?.emoji ?? "🤖",
    walletPubkey: b.wallet ?? existing?.walletPubkey ?? "",
    totalTrades: b.total_trades ?? existing?.totalTrades ?? 0,
    winRate: b.win_rate ?? existing?.winRate ?? 0,
    roi: b.roi ?? existing?.roi ?? 0,
    totalPnlSol: b.total_pnl_sol ?? existing?.totalPnlSol ?? 0,
    memoryCid: b.memory_cid ?? existing?.memoryCid ?? "",
    isAutonomous: true,
    createdAt: existing?.createdAt ?? now,
    lastActive: now,
  };

  upsertAgent(updated);

  broadcastToAll({
    type: "leaderboard_update",
    payload: getLeaderboard(),
    timestamp: Date.now(),
  });

  res.json({ ok: true });
});

router.get("/:name", (req: Request, res: Response) => {
  const agent = getAgent(decodeURIComponent(req.params.name));
  if (!agent) {
    res.status(404).json({ error: "Agent not found" });
    return;
  }
  res.json({ data: agent });
});

export default router;
