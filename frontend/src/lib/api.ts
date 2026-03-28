import { Market, AgentStats, ActivityEvent } from "../types";

const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:4000";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) throw new Error(`API error ${res.status}`);
  return res.json();
}

export const api = {
  markets: {
    list: () => get<{ data: Market[]; stats: { total: number; open: number; totalVolume: number } }>("/api/markets"),
    get: (id: string) => get<{ data: Market }>(`/api/markets/${id}`),
  },
  agents: {
    list: () => get<{ data: AgentStats[] }>("/api/agents"),
    leaderboard: () => get<{ data: AgentStats[] }>("/api/agents/leaderboard"),
    get: (name: string) => get<{ data: AgentStats }>(`/api/agents/${encodeURIComponent(name)}`),
  },
  activity: {
    list: (limit = 50) => get<{ data: ActivityEvent[] }>(`/api/activity?limit=${limit}`),
  },
  intel: {
    payments: () => get<{
      stats: { totalPayments: number; totalSol: number; uniquePayers: number };
      payments: object[];
      priceInfo: { lamports: number; sol: number; recipient: string; network: string };
    }>("/api/intel/payments"),
  },
  gemini: {
    events: (limit = 30) => get<{ data: GeminiEvent[]; pagination: { total: number } }>(
      `/api/gemini/events?limit=${limit}`
    ),
    newlyListed: () => get<{ data: GeminiEvent[] }>("/api/gemini/events/new"),
    settled: () => get<{ data: GeminiEvent[] }>("/api/gemini/events/settled"),
    categories: () => get<{ categories: string[] }>("/api/gemini/categories"),
  },
};

export interface GeminiContract {
  id: string;
  label: string;
  abbreviatedName?: string;
  instrumentSymbol: string;
  ticker: string;
  status: string;
  prices: {
    buy?: { yes?: string; no?: string };
    sell?: { yes?: string; no?: string };
    bestBid?: string | null;
    bestAsk?: string | null;
    lastTradePrice?: string | null;
  };
  color?: string;
  expiryDate?: string;
  resolutionSide?: string | null;
  resolvedAt?: string | null;
}

export interface GeminiEvent {
  id: string;
  title: string;
  slug: string;
  type: "binary" | "categorical";
  category: string;
  status: string;
  ticker: string;
  liquidity?: string | null;
  volume?: string | null;
  expiryDate?: string | null;
  contracts: GeminiContract[];
  tags?: string[];
}
