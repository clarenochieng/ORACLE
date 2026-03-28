import { useEffect, useState, useCallback } from "react";
import { api, GeminiEvent, GeminiContract } from "../../lib/api";
import styles from "./GeminiPanel.module.css";

const POLL_INTERVAL = 30_000; // refresh every 30 s

function contractYesPrice(c: GeminiContract): number {
  const raw =
    c.prices?.buy?.yes ??
    c.prices?.lastTradePrice ??
    null;
  if (raw == null) return 0.5;
  const n = parseFloat(raw as string);
  return isNaN(n) ? 0.5 : Math.max(0.01, Math.min(0.99, n));
}

function ProbBar({ prob }: { prob: number }) {
  const pct = Math.round(prob * 100);
  const color =
    pct >= 70 ? "#22c55e" : pct >= 40 ? "#f59e0b" : "#ef4444";
  return (
    <div className={styles.probBar}>
      <div
        className={styles.probFill}
        style={{ width: `${pct}%`, background: color }}
      />
      <span className={styles.probLabel}>{pct}%</span>
    </div>
  );
}

function CategoryBadge({ cat }: { cat: string }) {
  const colors: Record<string, string> = {
    Crypto: "#6366f1",
    Sports: "#22c55e",
    Live: "#ef4444",
    Politics: "#f97316",
    Economics: "#f59e0b",
    Commodities: "#84cc16",
    Business: "#06b6d4",
    Tech: "#0ea5e9",
    Culture: "#ec4899",
    Entertainment: "#ec4899",
  };
  const bg = colors[cat] ?? "#64748b";
  return (
    <span className={styles.catBadge} style={{ background: bg + "22", color: bg, borderColor: bg + "44" }}>
      {cat}
    </span>
  );
}

function BinaryEventRow({ event }: { event: GeminiEvent }) {
  const yesContract = event.contracts.find(
    (c) => c.label.toLowerCase() === "yes"
  ) ?? event.contracts[0];
  const noContract = event.contracts.find(
    (c) => c.label.toLowerCase() === "no"
  );
  if (!yesContract) return null;

  const yesProb = contractYesPrice(yesContract);
  const noProb = noContract ? contractYesPrice(noContract) : 1 - yesProb;
  const spread =
    yesContract.prices.bestAsk && yesContract.prices.bestBid
      ? (
          parseFloat(yesContract.prices.bestAsk) -
          parseFloat(yesContract.prices.bestBid)
        ).toFixed(3)
      : null;

  return (
    <div className={styles.eventRow}>
      <div className={styles.eventHeader}>
        <CategoryBadge cat={event.category} />
        {event.expiryDate && (
          <span className={styles.expiry}>
            exp {new Date(event.expiryDate).toLocaleDateString()}
          </span>
        )}
      </div>
      <div className={styles.eventTitle}>{event.title}</div>
      <div className={styles.contractRow}>
        <span className={styles.contractLabel}>YES</span>
        <ProbBar prob={yesProb} />
      </div>
      <div className={styles.contractRow}>
        <span className={styles.contractLabel}>NO</span>
        <ProbBar prob={noProb} />
      </div>
      {spread && (
        <div className={styles.meta}>
          spread {spread} · {yesContract.instrumentSymbol}
        </div>
      )}
    </div>
  );
}

function CategoricalEventRow({ event }: { event: GeminiEvent }) {
  const active = event.contracts.filter((c) => c.status === "active");
  if (!active.length) return null;

  return (
    <div className={styles.eventRow}>
      <div className={styles.eventHeader}>
        <CategoryBadge cat={event.category} />
        {event.expiryDate && (
          <span className={styles.expiry}>
            exp {new Date(event.expiryDate).toLocaleDateString()}
          </span>
        )}
      </div>
      <div className={styles.eventTitle}>{event.title}</div>
      {active.map((c) => (
        <div key={c.id} className={styles.contractRow}>
          <span className={styles.contractLabel} title={c.instrumentSymbol}>
            {c.abbreviatedName ?? c.label}
          </span>
          <ProbBar prob={contractYesPrice(c)} />
        </div>
      ))}
    </div>
  );
}

function EventRow({ event }: { event: GeminiEvent }) {
  if (event.type === "binary") return <BinaryEventRow event={event} />;
  return <CategoricalEventRow event={event} />;
}

export function GeminiPanel() {
  const [events, setEvents] = useState<GeminiEvent[]>([]);
  const [total, setTotal] = useState(0);
  const [categories, setCategories] = useState<string[]>([]);
  const [activeCat, setActiveCat] = useState<string>("All");
  const [loading, setLoading] = useState(true);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [evRes, catRes] = await Promise.all([
        api.gemini.events(50),
        api.gemini.categories(),
      ]);
      setEvents(evRes.data ?? []);
      setTotal(evRes.pagination?.total ?? evRes.data?.length ?? 0);
      setCategories(catRes.categories ?? []);
      setLastRefresh(new Date());
      setError(null);
    } catch (e) {
      setError("Failed to load Gemini markets");
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const id = setInterval(load, POLL_INTERVAL);
    return () => clearInterval(id);
  }, [load]);

  const filtered =
    activeCat === "All"
      ? events
      : events.filter((e) => e.category === activeCat);

  return (
    <div className={styles.panel}>
      <div className={styles.header}>
        <div className={styles.titleRow}>
          <span className={styles.logo}>◆</span>
          <h3 className={styles.title}>Gemini Prediction Markets</h3>
          <span className={styles.liveTag}>LIVE</span>
        </div>
        <div className={styles.statsRow}>
          <span className={styles.stat}>{total} markets</span>
          {lastRefresh && (
            <span className={styles.refresh} title={lastRefresh.toISOString()}>
              ↻ {lastRefresh.toLocaleTimeString()}
            </span>
          )}
        </div>
      </div>

      {/* Category filter pills */}
      <div className={styles.filters}>
        {["All", ...categories].map((cat) => (
          <button
            key={cat}
            className={`${styles.filterBtn} ${activeCat === cat ? styles.filterActive : ""}`}
            onClick={() => setActiveCat(cat)}
          >
            {cat}
          </button>
        ))}
      </div>

      {/* Events list */}
      <div className={styles.list}>
        {loading && <div className={styles.empty}>Loading Gemini markets…</div>}
        {error && <div className={styles.errorMsg}>{error}</div>}
        {!loading && !error && filtered.length === 0 && (
          <div className={styles.empty}>No {activeCat} markets found.</div>
        )}
        {filtered.map((ev) => (
          <EventRow key={ev.id} event={ev} />
        ))}
      </div>
    </div>
  );
}
