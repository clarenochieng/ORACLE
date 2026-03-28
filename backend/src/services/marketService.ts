/**
 * In-memory market store with Redis persistence.
 * In production, swap the in-memory map for a Postgres query.
 */

import { Market, MarketStatus } from "../types";
import { getPublisher } from "./redisService";

const MARKETS_KEY = "oracle:markets";

// In-memory cache (seed with demo data)
const cache = new Map<string, Market>();

function seedDemoMarkets(): void {
  const now = Math.floor(Date.now() / 1000);
  const demos: Market[] = [
    {
      id: "demo-1",
      question: "Will Bitcoin close above $100k this week?",
      resolutionCriteria: "Resolves YES if BTC/USD closes above $100,000 on any day this week per Coinbase.",
      category: "crypto",
      status: "open",
      yesPrice: 0.31,
      noPrice: 0.69,
      yesPool: 4500,
      noPool: 10200,
      feeBps: 200,
      volume24h: 2340,
      createdAt: now - 86400,
      closesAt: now + 86400 * 5,
    },
    {
      id: "demo-2",
      question: "Will Solana process 100M+ transactions this week?",
      resolutionCriteria: "Resolves YES if Solana mainnet cumulative tx count increases by 100M+ this week per Solscan.",
      category: "crypto",
      status: "open",
      yesPrice: 0.77,
      noPrice: 0.23,
      yesPool: 18900,
      noPool: 5600,
      feeBps: 200,
      volume24h: 8100,
      createdAt: now - 43200,
      closesAt: now + 86400 * 6,
    },
    {
      id: "demo-3",
      question: "Will OpenAI release a new flagship model before April?",
      resolutionCriteria: "Resolves YES if OpenAI publicly announces and releases a new frontier model by April 1st.",
      category: "tech",
      status: "open",
      yesPrice: 0.58,
      noPrice: 0.42,
      yesPool: 7200,
      noPool: 5100,
      feeBps: 200,
      volume24h: 3400,
      createdAt: now - 172800,
      closesAt: now + 86400 * 12,
    },
    {
      id: "demo-4",
      question: "Will ETH flip BTC market cap this quarter?",
      resolutionCriteria: "Resolves YES if ETH market cap exceeds BTC market cap at any point this quarter per CoinGecko.",
      category: "crypto",
      status: "open",
      yesPrice: 0.08,
      noPrice: 0.92,
      yesPool: 1200,
      noPool: 14300,
      feeBps: 200,
      volume24h: 980,
      createdAt: now - 259200,
      closesAt: now + 86400 * 45,
    },
    {
      id: "demo-5",
      question: "Will the Fed cut rates at the next FOMC meeting?",
      resolutionCriteria: "Resolves YES if the Federal Reserve announces a rate cut at the next FOMC meeting.",
      category: "finance",
      status: "open",
      yesPrice: 0.22,
      noPrice: 0.78,
      yesPool: 2100,
      noPool: 7400,
      feeBps: 200,
      volume24h: 4200,
      createdAt: now - 86400 * 2,
      closesAt: now + 86400 * 20,
    },
  ];
  for (const m of demos) {
    cache.set(m.id, m);
  }
}

seedDemoMarkets();

export async function getAllMarkets(): Promise<Market[]> {
  return Array.from(cache.values()).sort((a, b) => b.volume24h - a.volume24h);
}

export async function getMarket(id: string): Promise<Market | null> {
  return cache.get(id) ?? null;
}

export async function upsertMarket(market: Market): Promise<void> {
  cache.set(market.id, market);
  await getPublisher().hset(MARKETS_KEY, market.id, JSON.stringify(market));
}

export async function getOpenMarkets(): Promise<Market[]> {
  const all = await getAllMarkets();
  return all.filter((m) => m.status === "open");
}

export function getStats(): { total: number; open: number; totalVolume: number } {
  const all = Array.from(cache.values());
  return {
    total: all.length,
    open: all.filter((m) => m.status === "open").length,
    totalVolume: all.reduce((sum, m) => sum + m.yesPool + m.noPool, 0),
  };
}
