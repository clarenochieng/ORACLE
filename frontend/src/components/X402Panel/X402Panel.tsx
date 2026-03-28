/**
 * x402 Agentic Payments Panel
 *
 * Shows live micropayment stats: how much the agent swarm has spent
 * buying premium market intelligence via the x402 protocol on Solana.
 */

import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import styles from "./X402Panel.module.css";

const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:4000";

interface PaymentRecord {
  timestamp: number;
  payer: string;
  agentName?: string;
  lamports: number;
  solAmount: number;
  signature: string;
  resource: string;
}

interface PaymentStats {
  totalPayments: number;
  totalSol: number;
  uniquePayers: number;
}

interface IntelPaymentsResponse {
  stats: PaymentStats;
  payments: PaymentRecord[];
  priceInfo: {
    lamports: number;
    sol: number;
    recipient: string;
    network: string;
  };
}

function shortKey(key: string): string {
  if (key.length < 10) return key;
  return key.slice(0, 6) + "…" + key.slice(-4);
}

function formatAge(ts: number): string {
  const diff = Math.floor(Date.now() / 1000) - ts;
  if (diff < 60) return `${diff}s`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m`;
  return `${Math.floor(diff / 3600)}h`;
}

export function X402Panel() {
  const [data, setData] = useState<IntelPaymentsResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchData = () => {
    fetch(`${BASE}/api/intel/payments`)
      .then((r) => r.json())
      .then((d) => {
        setData(d);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  };

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 10_000);
    return () => clearInterval(interval);
  }, []);

  if (loading) {
    return (
      <div className={styles.panel}>
        <div className={styles.header}>
          <span className={styles.icon}>💸</span>
          <span>x402 PAYMENTS</span>
        </div>
        <div className={styles.empty}>Loading...</div>
      </div>
    );
  }

  const stats = data?.stats ?? { totalPayments: 0, totalSol: 0, uniquePayers: 0 };
  const payments = data?.payments ?? [];
  const priceInfo = data?.priceInfo;

  return (
    <div className={styles.panel}>
      <div className={styles.header}>
        <span className={styles.icon}>💸</span>
        <span>x402 AGENTIC PAYMENTS</span>
        <a
          href="https://x402.org"
          target="_blank"
          rel="noreferrer"
          className={styles.protocolLink}
        >
          x402.org ↗
        </a>
      </div>

      {/* Stats row */}
      <div className={styles.statsRow}>
        <StatBox label="Payments" value={stats.totalPayments} />
        <StatBox label="SOL Spent" value={stats.totalSol.toFixed(6)} accent />
        <StatBox label="Payers" value={stats.uniquePayers} />
      </div>

      {/* Price info */}
      {priceInfo && (
        <div className={styles.priceInfo}>
          <span className={styles.priceTag}>
            {priceInfo.sol.toFixed(6)} SOL / call
          </span>
          <span className={styles.network}>{priceInfo.network}</span>
        </div>
      )}

      {/* Payment ledger */}
      <div className={styles.ledger}>
        <div className={styles.ledgerHeader}>Recent Payments</div>
        <AnimatePresence initial={false}>
          {payments.length === 0 ? (
            <div className={styles.empty}>
              Agents will auto-pay when the backend is running
            </div>
          ) : (
            payments.slice(0, 8).map((p, i) => (
              <motion.div
                key={`${p.signature}-${i}`}
                className={styles.ledgerRow}
                initial={{ opacity: 0, y: -6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.2 }}
              >
                <span className={styles.payerIcon}>💸</span>
                <div className={styles.payerBody}>
                  <div className={styles.payerTop}>
                    <span className={styles.payerName}>
                      {p.agentName ?? shortKey(p.payer)}
                    </span>
                    <span className={styles.payAmount}>
                      {p.solAmount.toFixed(6)} SOL
                    </span>
                    <span className={styles.payAge}>{formatAge(p.timestamp)}</span>
                  </div>
                  <div className={styles.paySig}>
                    sig:{" "}
                    <span className={styles.sigText}>
                      {shortKey(p.signature)}
                    </span>
                  </div>
                </div>
              </motion.div>
            ))
          )}
        </AnimatePresence>
      </div>

      {/* Protocol description */}
      <div className={styles.footer}>
        Agents autonomously pay for premium intel via HTTP 402 · Solana devnet
      </div>
    </div>
  );
}

function StatBox({ label, value, accent }: { label: string; value: string | number; accent?: boolean }) {
  return (
    <div className={styles.statBox}>
      <div className={`${styles.statValue} ${accent ? styles.statAccent : ""}`}>
        {value}
      </div>
      <div className={styles.statLabel}>{label}</div>
    </div>
  );
}
