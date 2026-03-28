/**
 * WebSocket hub — broadcasts activity events to all connected clients.
 * Listens to Redis pub/sub channel "oracle:activity".
 */

import { WebSocketServer, WebSocket } from "ws";
import { IncomingMessage } from "http";
import { getSubscriber } from "../services/redisService";
import { WsMessage, ActivityEvent } from "../types";
import { getLeaderboard } from "../services/agentService";
import { getStats } from "../services/marketService";

const clients = new Set<WebSocket>();

export function createWsServer(port: number): WebSocketServer {
  const wss = new WebSocketServer({ port });

  wss.on("connection", (ws: WebSocket, req: IncomingMessage) => {
    clients.add(ws);
    console.log(`[ws] client connected (total: ${clients.size})`);

    // Send initial state on connect
    ws.send(
      JSON.stringify({
        type: "leaderboard_update",
        payload: getLeaderboard(),
        timestamp: Date.now(),
      } satisfies WsMessage)
    );

    ws.on("message", (data) => {
      try {
        const msg = JSON.parse(data.toString());
        if (msg.type === "ping") {
          ws.send(JSON.stringify({ type: "pong", payload: {}, timestamp: Date.now() }));
        }
      } catch {
        // ignore malformed messages
      }
    });

    ws.on("close", () => {
      clients.delete(ws);
      console.log(`[ws] client disconnected (total: ${clients.size})`);
    });

    ws.on("error", (err) => {
      console.error("[ws] error:", err.message);
      clients.delete(ws);
    });
  });

  console.log(`[ws] server listening on port ${port}`);
  return wss;
}

export function subscribeToRedis(): void {
  const sub = getSubscriber();

  sub.subscribe("oracle:activity", (err) => {
    if (err) console.error("[redis] subscribe error:", err);
    else console.log("[redis] subscribed to oracle:activity");
  });

  sub.on("message", (_channel: string, message: string) => {
    try {
      const event = JSON.parse(message) as ActivityEvent;
      const wsMsg: WsMessage<ActivityEvent> = {
        type: "activity",
        payload: event,
        timestamp: Date.now(),
      };
      broadcast(wsMsg);

      // Periodically broadcast leaderboard
      if (Math.random() < 0.1) {
        broadcast({
          type: "leaderboard_update",
          payload: getLeaderboard(),
          timestamp: Date.now(),
        });
      }
    } catch (err) {
      console.error("[ws] broadcast error:", err);
    }
  });
}

function broadcast(msg: WsMessage): void {
  const str = JSON.stringify(msg);
  for (const client of clients) {
    if (client.readyState === WebSocket.OPEN) {
      client.send(str);
    }
  }
}

export function broadcastToAll(msg: WsMessage): void {
  broadcast(msg);
}
