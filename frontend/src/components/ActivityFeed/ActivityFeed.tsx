import { useEffect, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { ActivityEvent, TradeActivity, SettlementActivity, X402PaymentActivity } from "../../types";
import styles from "./ActivityFeed.module.css";

interface Props {
  liveEvent: ActivityEvent | null;
  initialEvents?: ActivityEvent[];
}

function formatAge(ts: number): string {
  const diff = Math.floor(Date.now() / 1000) - ts;
  if (diff < 60) return `${diff}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  return `${Math.floor(diff / 3600)}h ago`;
}

function TradeRow({ event }: { event: TradeActivity }) {
  const isYes = event.outcome === "YES";
  return (
    <div className={styles.row}>
      <span className={styles.agentEmoji}>{event.agentEmoji}</span>
      <div className={styles.rowBody}>
        <div className={styles.rowTop}>
          <span className={styles.agentName}>{event.agentName}</span>
          <span className={styles.verb}>bet</span>
          <span
            className={styles.outcome}
            style={{ color: isYes ? "#22c55e" : "#ef4444" }}
          >
            {event.outcome}
          </span>
          <span className={styles.size}>{event.sizeSol.toFixed(3)} SOL</span>
          <span className={styles.confidence}>
            ({(event.confidence * 100).toFixed(0)}% conf)
          </span>
        </div>
        <div className={styles.question}>{event.marketQuestion}</div>
        <div className={styles.reasoning}>{event.reasoning}</div>
      </div>
      <span className={styles.age}>{formatAge(event.timestamp)}</span>
    </div>
  );
}

function X402PaymentRow({ event }: { event: X402PaymentActivity }) {
  const shortSig = event.signature.length > 16
    ? event.signature.slice(0, 8) + "…" + event.signature.slice(-4)
    : event.signature;
  const solStr = (event.solAmount ?? event.lamports / 1e9).toFixed(6);
  return (
    <div className={`${styles.row} ${styles.payment}`}>
      <span className={styles.agentEmoji}>💸</span>
      <div className={styles.rowBody}>
        <div className={styles.rowTop}>
          <span className={styles.agentName}>{event.agentName}</span>
          <span className={styles.verb}>paid</span>
          <span className={styles.outcome} style={{ color: "#a78bfa" }}>
            {solStr} SOL
          </span>
          <span className={styles.confidence}>x402</span>
        </div>
        <div className={styles.question}>Premium Market Intelligence</div>
        <div className={styles.reasoning} style={{ color: "#7c3aed" }}>
          sig: <span style={{ fontFamily: "monospace", fontSize: "0.72rem" }}>{shortSig}</span>
          {" · "}<span style={{ opacity: 0.7 }}>Solana devnet</span>
        </div>
      </div>
      <span className={styles.age}>{formatAge(event.timestamp)}</span>
    </div>
  );
}

function SettlementRow({ event }: { event: SettlementActivity }) {
  const isYes = event.outcome === "YES";
  return (
    <div className={`${styles.row} ${styles.settlement}`}>
      <span className={styles.agentEmoji}>⚖️</span>
      <div className={styles.rowBody}>
        <div className={styles.rowTop}>
          <span className={styles.agentName}>Settlement Oracle</span>
          <span className={styles.verb}>resolved</span>
          <span className={styles.outcome} style={{ color: isYes ? "#22c55e" : "#ef4444" }}>
            {event.outcome}
          </span>
        </div>
        <div className={styles.reasoning}>
          Proof: <a href={`https://w3s.link/ipfs/${event.proofCid}`} target="_blank" rel="noreferrer" className={styles.cid}>
            {event.proofCid?.slice(0, 20)}…
          </a>
        </div>
      </div>
      <span className={styles.age}>{formatAge(event.timestamp)}</span>
    </div>
  );
}

export function ActivityFeed({ liveEvent, initialEvents = [] }: Props) {
  const [events, setEvents] = useState<ActivityEvent[]>(initialEvents);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (liveEvent) {
      setEvents((prev) => [liveEvent, ...prev].slice(0, 100));
    }
  }, [liveEvent]);

  return (
    <div className={styles.feed}>
      <div className={styles.header}>
        <span className={styles.dot} />
        LIVE ACTIVITY
      </div>
      <div className={styles.list}>
        <AnimatePresence initial={false}>
          {events.map((event, i) => (
            <motion.div
              key={`${event.type}-${event.timestamp}-${i}`}
              initial={{ opacity: 0, x: -10 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
            >
              {event.type === "trade" ? (
                <TradeRow event={event as TradeActivity} />
              ) : event.type === "settlement" ? (
                <SettlementRow event={event as SettlementActivity} />
              ) : event.type === "x402_payment" ? (
                <X402PaymentRow event={event as X402PaymentActivity} />
              ) : null}
            </motion.div>
          ))}
        </AnimatePresence>
        {events.length === 0 && (
          <div className={styles.empty}>Waiting for agent activity...</div>
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}
