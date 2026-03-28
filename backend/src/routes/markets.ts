import { Router, Request, Response } from "express";
import { z } from "zod";
import {
  getAllMarkets,
  getMarket,
  upsertMarket,
  getOpenMarkets,
  getStats,
} from "../services/marketService";
import { Market } from "../types";

const router = Router();

router.get("/", async (_req: Request, res: Response) => {
  const markets = await getAllMarkets();
  res.json({ data: markets, stats: getStats() });
});

router.get("/open", async (_req: Request, res: Response) => {
  const markets = await getOpenMarkets();
  res.json({ data: markets });
});

router.get("/:id", async (req: Request, res: Response) => {
  const market = await getMarket(req.params.id);
  if (!market) {
    res.status(404).json({ error: "Market not found" });
    return;
  }
  res.json({ data: market });
});

const CreateMarketSchema = z.object({
  question: z.string().min(10).max(256),
  resolutionCriteria: z.string().min(10).max(512),
  category: z.enum(["crypto", "politics", "sports", "tech", "finance", "pop_culture", "other"]),
  closesAt: z.number().int().positive(),
  feeBps: z.number().int().min(0).max(500).default(200),
});

router.post("/", async (req: Request, res: Response) => {
  const parse = CreateMarketSchema.safeParse(req.body);
  if (!parse.success) {
    res.status(400).json({ error: parse.error.flatten() });
    return;
  }
  const d = parse.data;
  const now = Math.floor(Date.now() / 1000);
  const market: Market = {
    id: `manual-${Date.now()}`,
    question: d.question,
    resolutionCriteria: d.resolutionCriteria,
    category: d.category,
    status: "open",
    yesPrice: 0.5,
    noPrice: 0.5,
    yesPool: 0,
    noPool: 0,
    feeBps: d.feeBps,
    volume24h: 0,
    createdAt: now,
    closesAt: d.closesAt,
  };
  await upsertMarket(market);
  res.status(201).json({ data: market });
});

export default router;
