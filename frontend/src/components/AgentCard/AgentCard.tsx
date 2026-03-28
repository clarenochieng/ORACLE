import { motion } from "framer-motion";
import { AgentStats } from "../../types";
import { TrendingUp, TrendingDown, Zap } from "lucide-react";
import styles from "./AgentCard.module.css";

interface Props {
  agent: AgentStats;
  rank: number;
  onClick?: () => void;
}

const PERSONALITY_COLORS: Record<string, string> = {
  contrarian: "#a855f7",
  quant: "#3b82f6",
  insider: "#22c55e",
  sentiment: "#f59e0b",
  random_walker: "#6b7280",
};

export function AgentCard({ agent, rank, onClick }: Props) {
  const color = PERSONALITY_COLORS[agent.personality] ?? "#6b7280";
  const isPositive = agent.roi >= 0;
  const roiPct = (agent.roi * 100).toFixed(1);
  const winPct = (agent.winRate * 100).toFixed(0);

  return (
    <motion.div
      className={styles.card}
      style={{ "--agent-color": color } as React.CSSProperties}
      whileHover={{ scale: 1.02, y: -2 }}
      whileTap={{ scale: 0.98 }}
      onClick={onClick}
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: rank * 0.05 }}
    >
      <div className={styles.header}>
        <div className={styles.rank}>#{rank}</div>
        <div className={styles.emoji}>{agent.emoji}</div>
        <div className={styles.nameBlock}>
          <div className={styles.name}>{agent.name}</div>
          <div className={styles.personality}>{agent.personality.replace("_", " ")}</div>
        </div>
        {agent.isAutonomous && (
          <div className={styles.badge}>
            <Zap size={12} />
            AUTO
          </div>
        )}
      </div>

      <div className={styles.stats}>
        <div className={styles.stat}>
          <div className={styles.statLabel}>ROI (7d)</div>
          <div
            className={styles.statValue}
            style={{ color: isPositive ? "#22c55e" : "#ef4444" }}
          >
            {isPositive ? "+" : ""}{roiPct}%
            {isPositive ? <TrendingUp size={14} /> : <TrendingDown size={14} />}
          </div>
        </div>
        <div className={styles.stat}>
          <div className={styles.statLabel}>Win Rate</div>
          <div className={styles.statValue}>{winPct}%</div>
        </div>
        <div className={styles.stat}>
          <div className={styles.statLabel}>Trades</div>
          <div className={styles.statValue}>{agent.totalTrades}</div>
        </div>
        <div className={styles.stat}>
          <div className={styles.statLabel}>P&L</div>
          <div
            className={styles.statValue}
            style={{ color: agent.totalPnlSol >= 0 ? "#22c55e" : "#ef4444" }}
          >
            {agent.totalPnlSol >= 0 ? "+" : ""}{agent.totalPnlSol.toFixed(2)} SOL
          </div>
        </div>
      </div>

      <div className={styles.progressBar}>
        <div
          className={styles.progressFill}
          style={{ width: `${Math.min(agent.winRate * 100, 100)}%` }}
        />
      </div>
    </motion.div>
  );
}
