import { motion } from "framer-motion";
import { Clock, TrendingUp } from "lucide-react";
import { Market } from "../../types";
import styles from "./MarketCard.module.css";

interface Props {
  market: Market;
  onClick?: () => void;
}

const CATEGORY_COLORS: Record<string, string> = {
  crypto: "#f59e0b",
  politics: "#ef4444",
  sports: "#22c55e",
  tech: "#3b82f6",
  finance: "#8b5cf6",
  pop_culture: "#ec4899",
  other: "#6b7280",
};

function formatTimeLeft(closesAt: number): string {
  const diff = closesAt - Math.floor(Date.now() / 1000);
  if (diff <= 0) return "Closed";
  const d = Math.floor(diff / 86400);
  const h = Math.floor((diff % 86400) / 3600);
  const m = Math.floor((diff % 3600) / 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

function formatSol(n: number): string {
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return n.toFixed(0);
}

export function MarketCard({ market, onClick }: Props) {
  const color = CATEGORY_COLORS[market.category] ?? "#6b7280";
  const totalPool = market.yesPool + market.noPool;
  const yesWidth = totalPool > 0 ? (market.yesPool / totalPool) * 100 : 50;

  return (
    <motion.div
      className={styles.card}
      whileHover={{ scale: 1.01, y: -1 }}
      whileTap={{ scale: 0.99 }}
      onClick={onClick}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
    >
      <div className={styles.categoryBadge} style={{ background: `${color}20`, color }}>
        {market.category.replace("_", " ")}
      </div>

      <h3 className={styles.question}>{market.question}</h3>

      <div className={styles.prices}>
        <div className={styles.priceYes}>
          <span className={styles.priceLabel}>YES</span>
          <span className={styles.priceValue} style={{ color: "#22c55e" }}>
            {(market.yesPrice * 100).toFixed(0)}¢
          </span>
          <span className={styles.poolSize}>${formatSol(market.yesPool)}</span>
        </div>
        <div className={styles.priceNo}>
          <span className={styles.priceLabel}>NO</span>
          <span className={styles.priceValue} style={{ color: "#ef4444" }}>
            {(market.noPrice * 100).toFixed(0)}¢
          </span>
          <span className={styles.poolSize}>${formatSol(market.noPool)}</span>
        </div>
      </div>

      <div className={styles.poolBar}>
        <div className={styles.poolBarYes} style={{ width: `${yesWidth}%` }} />
        <div className={styles.poolBarNo} style={{ width: `${100 - yesWidth}%` }} />
      </div>

      <div className={styles.footer}>
        <div className={styles.meta}>
          <Clock size={12} />
          <span>{formatTimeLeft(market.closesAt)}</span>
        </div>
        <div className={styles.meta}>
          <TrendingUp size={12} />
          <span>{formatSol(market.volume24h)} SOL vol</span>
        </div>
      </div>
    </motion.div>
  );
}
