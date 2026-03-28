import { useState, useEffect, useCallback } from "react";
import { Market } from "../types";
import { api } from "../lib/api";

interface UseMarketsReturn {
  markets: Market[];
  stats: { total: number; open: number; totalVolume: number } | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

export function useMarkets(): UseMarketsReturn {
  const [markets, setMarkets] = useState<Market[]>([]);
  const [stats, setStats] = useState<{ total: number; open: number; totalVolume: number } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.markets.list();
      setMarkets(res.data);
      setStats(res.stats);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 30_000);
    return () => clearInterval(id);
  }, [refresh]);

  return { markets, stats, loading, error, refresh };
}
