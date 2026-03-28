import { useEffect, useRef, useCallback, useState } from "react";
import { ActivityEvent, AgentStats } from "../types";

const WS_URL = import.meta.env.VITE_WS_URL ?? "ws://localhost:4001";

type WsMessage =
  | { type: "activity"; payload: ActivityEvent; timestamp: number }
  | { type: "leaderboard_update"; payload: AgentStats[]; timestamp: number }
  | { type: "pong"; payload: object; timestamp: number };

interface UseWebSocketReturn {
  connected: boolean;
  lastActivity: ActivityEvent | null;
  leaderboard: AgentStats[];
}

export function useWebSocket(): UseWebSocketReturn {
  const ws = useRef<WebSocket | null>(null);
  const [connected, setConnected] = useState(false);
  const [lastActivity, setLastActivity] = useState<ActivityEvent | null>(null);
  const [leaderboard, setLeaderboard] = useState<AgentStats[]>([]);
  const pingInterval = useRef<ReturnType<typeof setInterval> | null>(null);

  const connect = useCallback(() => {
    if (ws.current?.readyState === WebSocket.OPEN) return;

    const socket = new WebSocket(WS_URL);
    ws.current = socket;

    socket.onopen = () => {
      setConnected(true);
      pingInterval.current = setInterval(() => {
        if (socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ type: "ping" }));
        }
      }, 30_000);
    };

    socket.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data) as WsMessage;
        if (msg.type === "activity") {
          setLastActivity(msg.payload);
        } else if (msg.type === "leaderboard_update") {
          setLeaderboard(msg.payload);
        }
      } catch {
        // ignore
      }
    };

    socket.onclose = () => {
      setConnected(false);
      if (pingInterval.current) clearInterval(pingInterval.current);
      // Reconnect after 3s
      setTimeout(connect, 3000);
    };

    socket.onerror = () => {
      socket.close();
    };
  }, []);

  useEffect(() => {
    connect();
    return () => {
      if (pingInterval.current) clearInterval(pingInterval.current);
      ws.current?.close();
    };
  }, [connect]);

  return { connected, lastActivity, leaderboard };
}
