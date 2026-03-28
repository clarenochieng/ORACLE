import { Router, Request, Response } from "express";
import { ActivityEvent } from "../types";
import { broadcastToAll } from "../websocket/hub";
import { getLeaderboard } from "../services/agentService";

const router = Router();

// In-memory history (no Redis needed)
const history: ActivityEvent[] = [];

router.get("/", (req: Request, res: Response) => {
  const limit = Math.min(Number(req.query.limit ?? 50), 200);
  res.json({ data: history.slice(0, limit) });
});

// Called by the Python swarm to push a new event — no Redis required
router.post("/push", (req: Request, res: Response) => {
  const event = req.body as ActivityEvent;
  if (!event?.type) {
    res.status(400).json({ error: "Missing event type" });
    return;
  }

  // Keep last 500 events in memory
  history.unshift(event);
  if (history.length > 500) history.pop();

  // Broadcast to all WebSocket clients immediately
  broadcastToAll({ type: "activity", payload: event, timestamp: Date.now() });

  // Every ~10 events also push the leaderboard
  if (history.length % 10 === 0) {
    broadcastToAll({
      type: "leaderboard_update",
      payload: getLeaderboard(),
      timestamp: Date.now(),
    });
  }

  res.json({ ok: true });
});

export default router;
