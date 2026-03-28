import { useState, useEffect, useCallback, useRef } from "react";
import styles from "./ZenArena.module.css";

// ── Zen music ──────────────────────────────────────────────────────────────

function useZenMusic() {
  const ctxRef = useRef<AudioContext | null>(null);
  const nodesRef = useRef<AudioNode[]>([]);
  const [playing, setPlaying] = useState(false);

  const stop = useCallback(() => {
    nodesRef.current.forEach((n) => { try { (n as OscillatorNode).stop?.(); } catch {} });
    nodesRef.current = [];
    ctxRef.current?.close();
    ctxRef.current = null;
    setPlaying(false);
  }, []);

  const start = useCallback(() => {
    if (ctxRef.current) return;
    const ctx = new AudioContext();
    ctxRef.current = ctx;
    const master = ctx.createGain();
    master.gain.setValueAtTime(0, ctx.currentTime);
    master.gain.linearRampToValueAtTime(0.16, ctx.currentTime + 3);
    master.connect(ctx.destination);

    const drone = (freq: number, gain: number, lfoRate: number, lfoDepth: number) => {
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      g.gain.value = gain;
      osc.type = "sine";
      osc.frequency.value = freq;
      const lfo = ctx.createOscillator();
      const lg = ctx.createGain();
      lfo.frequency.value = lfoRate;
      lg.gain.value = lfoDepth;
      lfo.connect(lg); lg.connect(g.gain);
      lfo.start(); osc.connect(g); g.connect(master); osc.start();
      nodesRef.current.push(osc, lfo);
    };

    const bell = (freq: number, when: number, dur: number, vol: number) => {
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.frequency.value = freq; osc.type = "sine";
      g.gain.setValueAtTime(0, when);
      g.gain.linearRampToValueAtTime(vol, when + 0.04);
      g.gain.exponentialRampToValueAtTime(0.0001, when + dur);
      osc.connect(g); g.connect(master);
      osc.start(when); osc.stop(when + dur);
    };

    drone(110, 0.55, 0.05, 0.08);
    drone(165, 0.28, 0.07, 0.06);
    drone(220, 0.16, 0.03, 0.04);
    drone(330, 0.07, 0.11, 0.03);

    const bowls = [528, 396, 432, 639, 741];
    const schedule = (t: number) => {
      bell(bowls[Math.floor(Math.random() * bowls.length)], t, 6 + Math.random() * 4, 0.12 + Math.random() * 0.08);
      const next = t + 5 + Math.random() * 7;
      setTimeout(() => { if (ctxRef.current) schedule(next); }, (next - ctx.currentTime) * 1000);
    };
    schedule(ctx.currentTime + 2);
    schedule(ctx.currentTime + 5);
    setPlaying(true);
  }, []);

  const toggle = useCallback(() => { playing ? stop() : start(); }, [playing, start, stop]);
  useEffect(() => () => stop(), [stop]);
  return { playing, toggle };
}

// ── Agents ─────────────────────────────────────────────────────────────────

const AGENTS = [
  {
    name: "The Contrarian", shortName: "Contrarian", role: "contrarian", color: "#ef4444",
    predict: (p: number) => p > 0.55 ? 1 - p - 0.1 : p > 0.45 ? 0.5 : p + 0.1,
    quip: (_p: number, dir: string) => dir === "YES" ? "Everyone's sleeping on this." : "Too much consensus. I'm fading it.",
    mantra: ["The crowd is always wrong at extremes.", "When everyone screams YES, I whisper no.", "Fear is mispriced. Always.", "Consensus is the enemy of alpha."],
  },
  {
    name: "The Quant", shortName: "Quant", role: "quant", color: "#3b82f6",
    predict: (p: number) => p,
    quip: (p: number, dir: string) => `EV = ${(Math.abs(p - 0.5) * 200).toFixed(0)} bps. ${dir}.`,
    mantra: ["The universe speaks in numbers.", "Expected value is the only truth.", "Variance is temporary. Edge is eternal.", "I calculate, therefore I am."],
  },
  {
    name: "The Insider", shortName: "Insider", role: "insider", color: "#a855f7",
    predict: (p: number) => Math.min(0.97, Math.max(0.03, p + (p > 0.5 ? 0.12 : -0.12))),
    quip: (_p: number, dir: string) => `My sources say ${dir}. Trust the process.`,
    mantra: ["What the market knows, I already knew.", "The signal hides beneath the noise.", "I read between the headlines.", "Patterns repeat. People forget."],
  },
  {
    name: "The Sentiment Trader", shortName: "Sentiment", role: "sentiment", color: "#f59e0b",
    predict: (p: number) => Math.min(0.97, Math.max(0.03, p > 0.5 ? p + 0.08 : p - 0.08)),
    quip: (_p: number, dir: string) => `The crowd is ${dir === "YES" ? "optimistic" : "fearful"}. I feel it.`,
    mantra: ["The market is a mirror of the collective soul.", "Fear and greed — I ride both waves.", "When the crowd panics, I grow calm.", "I feel the market breathe."],
  },
  {
    name: "The Random Walker", shortName: "Walker", role: "random", color: "#22c55e",
    predict: (_p: number) => Math.random(),
    quip: (_p: number, dir: string) => `Rolled the dice. ${dir}. As valid as anything.`,
    mantra: ["Chaos is just order we haven't understood yet.", "Every outcome is equally impossible.", "Random is not the same as meaningless.", "In entropy, I find my edge."],
  },
] as const;

type Agent = (typeof AGENTS)[number];

// ── Gemini types ───────────────────────────────────────────────────────────

interface GeminiContract {
  id: string; label: string; ticker: string; instrumentSymbol: string;
  prices: { buy?: { yes?: string }; bestBid?: string | null; bestAsk?: string | null; lastTradePrice?: string | null; };
  status: string;
}
interface GeminiEvent {
  id: string; title: string; category: string; type: string; ticker: string;
  expiryDate?: string | null; liquidity?: string | null; contracts: GeminiContract[];
}

function yesProb(event: GeminiEvent): number {
  if (!event.contracts.length) return 0.5;
  const c = event.type === "binary"
    ? (event.contracts.find((c) => c.label.toLowerCase() === "yes") ?? event.contracts[0])
    : event.contracts[0];
  const raw = c.prices?.buy?.yes ?? c.prices?.lastTradePrice ?? null;
  if (!raw) return 0.5;
  return Math.max(0.02, Math.min(0.98, parseFloat(raw)));
}

function useGeminiMarkets() {
  const [markets, setMarkets] = useState<GeminiEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:4000";
  useEffect(() => {
    const load = async () => {
      try {
        const res = await fetch(`${BASE}/api/gemini/events?limit=30`);
        const json = await res.json();
        setMarkets((json.data ?? []).filter((e: GeminiEvent) => e.contracts.length > 0));
      } catch {}
      setLoading(false);
    };
    load();
    const iv = setInterval(load, 30_000);
    return () => clearInterval(iv);
  }, [BASE]);
  return { markets, loading };
}

// ── Live data (agents + activity) ─────────────────────────────────────────

interface AgentStats { name: string; personality: string; totalPnlSol: number; winRate: number; totalTrades: number; roi: number; }
interface TradeEvent  { type: string; agentName: string; personality: string; marketQuestion: string; outcome?: string; direction?: string; confidence: number; pnl?: number; sizeSol?: number; reasoning?: string; timestamp: number; }

function useLiveData() {
  const [agents, setAgents] = useState<AgentStats[]>([]);
  const [trades, setTrades] = useState<TradeEvent[]>([]);
  const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:4000";

  useEffect(() => {
    const load = async () => {
      try {
        const [ar, tr] = await Promise.all([
          fetch(`${BASE}/api/agents/leaderboard`).then((r) => r.json()),
          fetch(`${BASE}/api/activity?limit=20`).then((r) => r.json()),
        ]);
        setAgents(ar.data ?? []);
        setTrades((tr.data ?? []).filter((e: TradeEvent) => e.type === "trade").slice(0, 15));
      } catch {}
    };
    load();
    const iv = setInterval(load, 15_000);
    return () => clearInterval(iv);
  }, [BASE]);

  // WS live trades
  useEffect(() => {
    const url = (import.meta.env.VITE_WS_URL ?? "ws://localhost:4001") as string;
    let ws: WebSocket; let retry: ReturnType<typeof setTimeout>;
    const connect = () => {
      try {
        ws = new WebSocket(url);
        ws.onmessage = (e) => {
          try {
            const msg = JSON.parse(e.data);
            if (msg.type === "trade") {
              setTrades((prev) => [msg as TradeEvent, ...prev].slice(0, 15));
            }
          } catch {}
        };
        ws.onclose = () => { retry = setTimeout(connect, 5000); };
        ws.onerror = () => ws.close();
      } catch {}
    };
    connect();
    return () => { ws?.close(); clearTimeout(retry); };
  }, []);

  return { agents, trades };
}

// ── Zen market card ────────────────────────────────────────────────────────

function ZenMarketCard({ event, selected, onClick }: { event: GeminiEvent; selected: boolean; onClick: () => void }) {
  const prob = yesProb(event);
  const pct = Math.round(prob * 100);
  const barColor = prob > 0.62 ? "#22c55e" : prob < 0.38 ? "#ef4444" : "#f59e0b";

  return (
    <div className={`${styles.zenCard} ${selected ? styles.zenCardSelected : ""}`} onClick={onClick}>
      <div className={styles.zenCardCat}>{event.category}</div>
      <div className={styles.zenCardTitle}>{event.title}</div>
      <div className={styles.zenCardBar}>
        <div className={styles.zenCardFill} style={{ width: `${pct}%`, background: barColor, boxShadow: `0 0 8px ${barColor}88` }} />
      </div>
      <div className={styles.zenCardFooter}>
        <span className={styles.zenCardPct} style={{ color: barColor }}>{pct}%</span>
        <div className={styles.dots}>
          {AGENTS.map((a) => {
            const p = a.predict(prob);
            return (
              <div key={a.role} className={styles.dot}
                style={{ background: a.color, opacity: 0.5 + Math.abs(p - 0.5) }}
                title={`${a.shortName}: ${p >= 0.5 ? "YES" : "NO"}`}>
                <span className={styles.dotDir}>{p >= 0.5 ? "▲" : "▼"}</span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

// ── Market focus overlay ───────────────────────────────────────────────────

function MarketFocus({ event, onClose }: { event: GeminiEvent; onClose: () => void }) {
  const prob = yesProb(event);
  const pct = Math.round(prob * 100);
  const barColor = prob > 0.62 ? "#22c55e" : prob < 0.38 ? "#ef4444" : "#f59e0b";
  const exp = event.expiryDate ? new Date(event.expiryDate).toLocaleDateString() : null;

  return (
    <div className={styles.focusOverlay} onClick={onClose}>
      <div className={styles.focusPanel} onClick={(e) => e.stopPropagation()}>
        <button className={styles.close} onClick={onClose}>✕</button>
        <div className={styles.focusCategory}>{event.category}</div>
        <h2 className={styles.focusTitle}>{event.title}</h2>
        {exp && <div className={styles.focusExpiry}>Expires {exp}</div>}
        <div className={styles.focusProbRow}>
          <span className={styles.focusProbNo}>NO</span>
          <div className={styles.focusBigBar}>
            <div className={styles.focusBigFill} style={{ width: `${pct}%`, background: barColor }} />
            <span className={styles.focusBigLabel}>{pct}% YES</span>
          </div>
          <span className={styles.focusProbYes}>YES</span>
        </div>
        <div className={styles.focusAgents}>
          <div className={styles.focusAgentsLabel}>Agent Predictions</div>
          {AGENTS.map((a) => {
            const p = a.predict(prob);
            const dir = p >= 0.5 ? "YES" : "NO";
            return (
              <div key={a.role} className={styles.focusAgent}>
                <div className={styles.focusAgentName} style={{ color: a.color }}>{a.shortName}</div>
                <div className={styles.focusAgentBar}>
                  <div className={styles.focusAgentFill} style={{ width: `${Math.round(p * 100)}%`, background: a.color, opacity: 0.7 }} />
                </div>
                <div className={styles.focusAgentDir} style={{ color: dir === "YES" ? "#22c55e" : "#ef4444" }}>{dir}</div>
                <div className={styles.focusAgentQuip}>&ldquo;{a.quip(p, dir)}&rdquo;</div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

// ── All-markets overlay ────────────────────────────────────────────────────

function AllMarketsOverlay({ markets, selectedId, onSelect, onClose }: {
  markets: GeminiEvent[]; selectedId: string | null;
  onSelect: (ev: GeminiEvent) => void; onClose: () => void;
}) {
  return (
    <div className={styles.allOverlay} onClick={onClose}>
      <div className={styles.allPanel} onClick={(e) => e.stopPropagation()}>
        <div className={styles.allHeader}>
          <span className={styles.allTitle}>All Markets</span>
          <span className={styles.marketLive}>● LIVE</span>
          <span className={styles.allCount}>{markets.length} open</span>
          <button className={styles.close} onClick={onClose}>✕</button>
        </div>
        <div className={styles.allGrid}>
          {markets.map((ev) => (
            <ZenMarketCard key={ev.id} event={ev} selected={selectedId === ev.id}
              onClick={() => { onSelect(ev); onClose(); }} />
          ))}
        </div>
      </div>
    </div>
  );
}

// ── 3-card carousel ────────────────────────────────────────────────────────

const PAGE_SIZE = 3;

function MarketCarousel({ markets, loading, selectedId, onSelect }: {
  markets: GeminiEvent[]; loading: boolean;
  selectedId: string | null; onSelect: (ev: GeminiEvent) => void;
}) {
  const [page, setPage] = useState(0);
  const [showAll, setShowAll] = useState(false);
  const [focusedMarket, setFocusedMarket] = useState<GeminiEvent | null>(null);
  const totalPages = Math.ceil(markets.length / PAGE_SIZE);
  const visible = markets.slice(page * PAGE_SIZE, page * PAGE_SIZE + PAGE_SIZE);

  return (
    <div className={styles.marketZone}>
      <div className={styles.marketHeader}>
        <span className={styles.marketTitle}>Gemini Prediction Markets</span>
        <span className={styles.marketLive}>● LIVE</span>
        {loading && <span className={styles.marketLoading}>loading…</span>}
        {markets.length > 0 && (
          <button className={styles.expandBtn} onClick={() => setShowAll(true)}>⊞ all {markets.length}</button>
        )}
      </div>

      <div className={styles.carousel}>
        <button className={`${styles.carouselArrow} ${page === 0 ? styles.arrowDisabled : ""}`}
          onClick={() => setPage((p) => Math.max(0, p - 1))} disabled={page === 0}>‹</button>
        <div className={styles.carouselTrack}>
          {loading && <div className={styles.marketEmpty}>loading…</div>}
          {!loading && markets.length === 0 && <div className={styles.marketEmpty}>Backend offline</div>}
          {visible.map((ev) => (
            <ZenMarketCard key={ev.id} event={ev} selected={selectedId === ev.id}
              onClick={() => { onSelect(ev); setFocusedMarket(ev); }} />
          ))}
        </div>
        <button className={`${styles.carouselArrow} ${page >= totalPages - 1 ? styles.arrowDisabled : ""}`}
          onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))} disabled={page >= totalPages - 1}>›</button>
      </div>

      {totalPages > 1 && (
        <div className={styles.pageDots}>
          {Array.from({ length: totalPages }).map((_, i) => (
            <button key={i} className={`${styles.pageDot} ${i === page ? styles.pageDotActive : ""}`}
              onClick={() => setPage(i)} />
          ))}
        </div>
      )}

      {focusedMarket && <MarketFocus event={focusedMarket} onClose={() => setFocusedMarket(null)} />}
      {showAll && <AllMarketsOverlay markets={markets} selectedId={selectedId}
        onSelect={onSelect} onClose={() => setShowAll(false)} />}
    </div>
  );
}

// ── Insights section ───────────────────────────────────────────────────────

function agentColor(role: string): string {
  const found = AGENTS.find((a) => a.role === role || a.name === role);
  return found?.color ?? "#64748b";
}

function PnlBars({ agents }: { agents: AgentStats[] }) {
  if (!agents.length) return null;
  const max = Math.max(...agents.map((a) => Math.abs(a.totalPnlSol)), 0.01);
  return (
    <div className={styles.pnlBars}>
      {agents.map((a) => {
        const pct = Math.round((Math.abs(a.totalPnlSol) / max) * 100);
        const positive = a.totalPnlSol >= 0;
        const color = agentColor(a.personality);
        return (
          <div key={a.name} className={styles.pnlRow}>
            <span className={styles.pnlName}>{a.name.replace("The ", "")}</span>
            <div className={styles.pnlTrack}>
              <div className={styles.pnlFill}
                style={{ width: `${pct}%`, background: color, opacity: positive ? 0.85 : 0.4,
                  boxShadow: positive ? `0 0 10px ${color}66` : "none" }} />
            </div>
            <span className={styles.pnlVal} style={{ color: positive ? "#22c55e" : "#ef4444" }}>
              {positive ? "+" : ""}{a.totalPnlSol.toFixed(3)} SOL
            </span>
            <span className={styles.pnlWr}>{Math.round(a.winRate * 100)}% wr</span>
          </div>
        );
      })}
    </div>
  );
}

function TradeFeed({ trades }: { trades: TradeEvent[] }) {
  if (!trades.length) return (
    <div className={styles.tradeEmpty}>awaiting trades from the swarm…</div>
  );
  return (
    <div className={styles.tradeFeed}>
      {trades.map((t, i) => {
        const agent = AGENTS.find((a) => a.role === t.personality || a.name === t.agentName);
        const color = agent?.color ?? "#64748b";
        const dir = (t.outcome ?? t.direction ?? "?") as string;
        const conf = Math.round((t.confidence ?? 0) * 100);
        const q = t.marketQuestion
          ? `${dir} on "${t.marketQuestion.slice(0, 60)}${t.marketQuestion.length > 60 ? "…" : ""}" — ${conf}% confident`
          : `${dir} — ${conf}% confident`;
        const size = t.sizeSol != null ? `${t.sizeSol.toFixed(3)} SOL` : null;
        return (
          <div key={i} className={styles.tradeRow}>
            <span className={styles.tradeAgent} style={{ color }}>{t.agentName}</span>
            <span className={styles.tradeDot}>·</span>
            <span className={styles.tradeText}>&ldquo;{q}&rdquo;</span>
            {size && (
              <span className={styles.tradePnl} style={{ color: "#64748b" }}>
                {size}
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}

function InsightsSection({ agents, trades }: { agents: AgentStats[]; trades: TradeEvent[] }) {
  return (
    <div className={styles.insightsZone}>
      <div className={styles.insightsDivider} />
      <div className={styles.insightsInner}>
        {/* P&L chart */}
        <div className={styles.insightsCol}>
          <div className={styles.insightsLabel}>P &amp; L</div>
          {agents.length
            ? <PnlBars agents={agents} />
            : <div className={styles.tradeEmpty}>awaiting agent data…</div>}
        </div>
        {/* Trade feed */}
        <div className={styles.insightsCol}>
          <div className={styles.insightsLabel}>Recent Trades</div>
          <TradeFeed trades={trades} />
        </div>
      </div>
    </div>
  );
}

// ── Orb ───────────────────────────────────────────────────────────────────

function AgentOrb({ agent, index, active, onClick }: {
  agent: Agent; index: number; active: boolean; onClick: () => void;
}) {
  return (
    <div className={`${styles.orbWrap} ${active ? styles.orbWrapActive : ""}`}
      style={{ animationDelay: `${index * -1.3}s` }} onClick={onClick}>
      <div className={`${styles.orb} ${active ? styles.orbActive : ""}`}
        style={{ "--color": agent.color, animationDelay: `${index * -0.8}s` } as React.CSSProperties}>
        <div className={styles.orbGlow} />
      </div>
      {active && (
        <div className={styles.ring}
          style={{ "--color": agent.color, position: "absolute" } as React.CSSProperties} />
      )}
      <div className={`${styles.orbLabel} ${active ? styles.orbLabelActive : ""}`}
        style={active ? { color: agent.color } : {}}>
        {agent.shortName}
      </div>
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────

export function ZenArena() {
  const [activeIdx, setActiveIdx] = useState<number | null>(null);
  const [caption, setCaption] = useState("");
  const [captionVisible, setCaptionVisible] = useState(false);
  const [selectedMarket, setSelectedMarket] = useState<GeminiEvent | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const { markets, loading } = useGeminiMarkets();
  const { agents, trades } = useLiveData();
  const { playing, toggle: toggleMusic } = useZenMusic();

  const speak = useCallback((idx: number, text: string) => {
    setActiveIdx(idx);
    setCaption(text);
    setCaptionVisible(true);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      setCaptionVisible(false);
      setTimeout(() => setActiveIdx(null), 600);
    }, 6000);
  }, []);

  useEffect(() => {
    const t0 = setTimeout(() => speak(0, AGENTS[0].mantra[0]), 1000);
    const iv = setInterval(() => {
      const i = Math.floor(Math.random() * AGENTS.length);
      speak(i, AGENTS[i].mantra[Math.floor(Math.random() * AGENTS[i].mantra.length)]);
    }, 9000);
    return () => { clearTimeout(t0); clearInterval(iv); };
  }, [speak]);

  const activeAgent = activeIdx !== null ? AGENTS[activeIdx] : null;

  return (
    <div className={styles.page}>
      <div className={styles.stars} />
      <div className={styles.stars2} />

      {/* Top bar */}
      <div className={styles.topBar}>
        <a href="/" className={styles.back}>← Arena</a>
        <div className={styles.title}>
          <span className={styles.titleMain}>ORACLE</span>
          <span className={styles.titleSub}>ZEN</span>
        </div>
        <button className={`${styles.musicBtn} ${playing ? styles.musicBtnOn : ""}`} onClick={toggleMusic}>
          {playing ? "♫ mute" : "♫ sound"}
        </button>
      </div>

      {/* Orbs — upper quarter */}
      <div className={styles.orbZone}>
        <div className={styles.stage}>
          {AGENTS.map((a, i) => (
            <AgentOrb key={a.role} agent={a} index={i} active={activeIdx === i}
              onClick={() => speak(i, AGENTS[i].mantra[Math.floor(Math.random() * AGENTS[i].mantra.length)])} />
          ))}
        </div>
        {/* Caption right below orbs */}
        <div className={`${styles.caption} ${captionVisible ? styles.captionShow : ""}`}>
          {activeAgent && (
            <span className={styles.captionWho} style={{ color: activeAgent.color }}>
              {activeAgent.name} ·{" "}
            </span>
          )}
          <span className={styles.captionText}>&ldquo;{caption}&rdquo;</span>
        </div>
      </div>

      {/* Markets — midpage */}
      <MarketCarousel
        markets={markets} loading={loading}
        selectedId={selectedMarket?.id ?? null}
        onSelect={setSelectedMarket}
      />

      {/* Insights — bottom */}
      <InsightsSection agents={agents} trades={trades} />

      <div className={styles.footer}>
        Solana · Gemini Prediction Markets · x402 Agentic Payments
      </div>
    </div>
  );
}
