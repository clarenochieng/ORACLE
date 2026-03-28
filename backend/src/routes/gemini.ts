/**
 * /api/gemini — Live Gemini Prediction Markets data
 *
 * Endpoints:
 *   GET /api/gemini/events           — all active events (with contracts & prices)
 *   GET /api/gemini/events/new       — newly listed events (last 24h)
 *   GET /api/gemini/events/settled   — recently settled events
 *   GET /api/gemini/categories       — available categories
 *
 * Data is fetched from the public Gemini API, cached for 30 seconds
 * to avoid hammering the upstream endpoint on every frontend poll.
 */

import { Router, Request, Response } from "express";

const router = Router();

const GEMINI_BASE = "https://api.gemini.com/v1/prediction-markets";
const CACHE_TTL_MS = 30_000; // 30 second cache

interface CacheEntry<T> {
  data: T;
  fetchedAt: number;
}

const cache = new Map<string, CacheEntry<unknown>>();

async function fetchGemini<T>(path: string, params?: Record<string, string>): Promise<T> {
  const url = new URL(GEMINI_BASE + path);
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      url.searchParams.set(k, v);
    }
  }
  const cacheKey = url.toString();
  const cached = cache.get(cacheKey);
  if (cached && Date.now() - cached.fetchedAt < CACHE_TTL_MS) {
    return cached.data as T;
  }

  const resp = await fetch(url.toString(), {
    headers: { "User-Agent": "ORACLE-Arena/1.0" },
  });
  if (!resp.ok) {
    throw new Error(`Gemini API ${resp.status}: ${resp.statusText}`);
  }
  const data = (await resp.json()) as T;
  cache.set(cacheKey, { data, fetchedAt: Date.now() });
  return data;
}

// GET /api/gemini/events
router.get("/events", async (req: Request, res: Response) => {
  try {
    const limit = String(req.query.limit ?? "50");
    const data = await fetchGemini<{ data: unknown[]; pagination: unknown }>(
      "/events",
      { status: "active", limit }
    );
    res.json(data);
  } catch (err) {
    console.error("[gemini] events failed:", err);
    res.status(502).json({ error: "Failed to fetch Gemini events" });
  }
});

// GET /api/gemini/events/new
router.get("/events/new", async (_req: Request, res: Response) => {
  try {
    const data = await fetchGemini<{ data: unknown[]; pagination: unknown }>(
      "/events/newly-listed"
    );
    res.json(data);
  } catch (err) {
    console.error("[gemini] newly-listed failed:", err);
    res.status(502).json({ error: "Failed to fetch newly listed events" });
  }
});

// GET /api/gemini/events/settled
router.get("/events/settled", async (_req: Request, res: Response) => {
  try {
    const data = await fetchGemini<{ data: unknown[]; pagination: unknown }>(
      "/events/recently-settled"
    );
    res.json(data);
  } catch (err) {
    console.error("[gemini] recently-settled failed:", err);
    res.status(502).json({ error: "Failed to fetch settled events" });
  }
});

// GET /api/gemini/categories
router.get("/categories", async (_req: Request, res: Response) => {
  try {
    const data = await fetchGemini<{ categories: string[] }>(
      "/categories",
      { status: "active" }
    );
    res.json(data);
  } catch (err) {
    console.error("[gemini] categories failed:", err);
    res.status(502).json({ error: "Failed to fetch categories" });
  }
});

export default router;
