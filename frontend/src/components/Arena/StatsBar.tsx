import { motion } from "framer-motion";
import { Activity, TrendingUp, Users, Wifi, WifiOff } from "lucide-react";
import { Link } from "react-router-dom";
import styles from "./StatsBar.module.css";

interface Props {
  totalMarkets: number;
  openMarkets: number;
  totalVolume: number;
  activeAgents: number;
  connected: boolean;
}

export function StatsBar({ totalMarkets, openMarkets, totalVolume, activeAgents, connected }: Props) {
  return (
    <div className={styles.bar}>
      <div className={styles.brand}>
        <span className={styles.brandGlyph}>🔮</span>
        <span className={styles.brandName}>ORACLE</span>
        <span className={styles.brandSub}>Agent Trading Arena</span>
      </div>

      <div className={styles.stats}>
        <Stat icon={<Activity size={14} />} label="Markets" value={totalMarkets} />
        <Stat icon={<TrendingUp size={14} />} label="Volume" value={`${(totalVolume).toFixed(0)} SOL`} />
        <Stat icon={<Users size={14} />} label="Agents" value={activeAgents} />
        <Stat icon={<Activity size={14} />} label="Open" value={openMarkets} />
      </div>

      <div className={styles.rightCluster}>
        <Link to="/zen" className={styles.zenLink} title="Open Zen Arena — 3D agent view">
          ✦ Zen
        </Link>
        <motion.div
          className={styles.status}
          animate={{ opacity: connected ? 1 : 0.5 }}
        >
          {connected ? <Wifi size={14} color="#22c55e" /> : <WifiOff size={14} color="#ef4444" />}
          <span style={{ color: connected ? "#22c55e" : "#ef4444" }}>
            {connected ? "LIVE" : "OFFLINE"}
          </span>
        </motion.div>
      </div>
    </div>
  );
}

function Stat({ icon, label, value }: { icon: React.ReactNode; label: string; value: string | number }) {
  return (
    <div className={styles.stat}>
      <div className={styles.statIcon}>{icon}</div>
      <div>
        <div className={styles.statValue}>{value}</div>
        <div className={styles.statLabel}>{label}</div>
      </div>
    </div>
  );
}
