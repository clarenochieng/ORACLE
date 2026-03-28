import "dotenv/config";
import express from "express";
import cors from "cors";
import morgan from "morgan";

import marketRoutes from "./routes/markets";
import agentRoutes from "./routes/agents";
import activityRoutes from "./routes/activity";
import intelRoutes from "./routes/intel";
import geminiRoutes from "./routes/gemini";
import { createWsServer, subscribeToRedis } from "./websocket/hub";
import { createRedisClients, connect as connectRedis } from "./services/redisService";

const PORT = Number(process.env.PORT ?? 4000);
const WS_PORT = Number(process.env.WS_PORT ?? 4001);
const REDIS_URL = process.env.REDIS_URL ?? "redis://localhost:6379";

// ── Express app ──────────────────────────────────────────────────────────────

const app = express();
app.use(cors());
app.use(express.json());
app.use(morgan("dev"));

app.get("/health", (_req, res) => res.json({ status: "ok", ts: Date.now() }));

app.use("/api/markets", marketRoutes);
app.use("/api/agents", agentRoutes);
app.use("/api/activity", activityRoutes);
app.use("/api/intel", intelRoutes);
app.use("/api/gemini", geminiRoutes);

// ── Boot ─────────────────────────────────────────────────────────────────────

async function main(): Promise<void> {
  // Redis (optional in dev — falls back gracefully)
  try {
    createRedisClients(REDIS_URL);
    await connectRedis();
    console.log("[redis] connected");
    subscribeToRedis();
  } catch (err) {
    console.warn("[redis] not available, running without real-time feed:", (err as Error).message);
  }

  // WebSocket server
  createWsServer(WS_PORT);

  // HTTP server
  app.listen(PORT, () => {
    console.log(`[http] API listening on http://localhost:${PORT}`);
    console.log(`[ws]   WebSocket on  ws://localhost:${WS_PORT}`);
  });
}

main().catch((err) => {
  console.error("[boot] fatal:", err);
  process.exit(1);
});
