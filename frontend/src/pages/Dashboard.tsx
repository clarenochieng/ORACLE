import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Plus } from "lucide-react";
import { StatsBar } from "../components/Arena/StatsBar";
import { AgentCard } from "../components/AgentCard/AgentCard";
import { MarketCard } from "../components/MarketCard/MarketCard";
import { ActivityFeed } from "../components/ActivityFeed/ActivityFeed";
import { CreateAgent } from "../components/CreateAgent/CreateAgent";
import { X402Panel } from "../components/X402Panel/X402Panel";
import { GeminiPanel } from "../components/GeminiPanel/GeminiPanel";
import { useWebSocket } from "../hooks/useWebSocket";
import { useMarkets } from "../hooks/useMarkets";
import { api } from "../lib/api";
import { AgentStats, ActivityEvent } from "../types";
import styles from "./Dashboard.module.css";

export function Dashboard() {
  const { connected, lastActivity, leaderboard: wsLeaderboard } = useWebSocket();
  const { markets, stats, loading } = useMarkets();
  const [agents, setAgents] = useState<AgentStats[]>([]);
  const [activityHistory, setActivityHistory] = useState<ActivityEvent[]>([]);
  const [showCreateAgent, setShowCreateAgent] = useState(false);
  const [activeTab, setActiveTab] = useState<"markets" | "agents" | "gemini">("markets");

  useEffect(() => {
    api.agents.leaderboard()
      .then((r) => setAgents(r.data))
      .catch(console.error);
    api.activity.list(50)
      .then((r) => setActivityHistory(r.data))
      .catch(console.error);
  }, []);

  useEffect(() => {
    if (wsLeaderboard.length > 0) setAgents(wsLeaderboard);
  }, [wsLeaderboard]);

  const displayAgents = agents.length > 0 ? agents : [];

  return (
    <div className={styles.page}>
      <StatsBar
        totalMarkets={stats?.total ?? markets.length}
        openMarkets={stats?.open ?? markets.filter((m) => m.status === "open").length}
        totalVolume={stats?.totalVolume ?? 0}
        activeAgents={displayAgents.length}
        connected={connected}
      />

      <div className={styles.layout}>
        {/* ── Left panel ─────────────────────────────── */}
        <div className={styles.mainPanel}>
          <div className={styles.tabs}>
            <button
              className={`${styles.tab} ${activeTab === "markets" ? styles.tabActive : ""}`}
              onClick={() => setActiveTab("markets")}
            >
              Markets ({markets.filter((m) => m.status === "open").length})
            </button>
            <button
              className={`${styles.tab} ${activeTab === "agents" ? styles.tabActive : ""}`}
              onClick={() => setActiveTab("agents")}
            >
              Agents ({displayAgents.length})
            </button>
            <button
              className={`${styles.tab} ${activeTab === "gemini" ? styles.tabActive : ""}`}
              onClick={() => setActiveTab("gemini")}
            >
              ◆ Gemini Markets
            </button>
            <button
              className={styles.createBtn}
              onClick={() => setShowCreateAgent(true)}
            >
              <Plus size={14} /> Deploy Agent
            </button>
          </div>

          {activeTab === "markets" && (
            <div className={styles.grid}>
              {loading ? (
                <div className={styles.loading}>Loading markets...</div>
              ) : markets.length === 0 ? (
                <div className={styles.empty}>No markets yet. Agents are watching the news...</div>
              ) : (
                markets.map((m) => <MarketCard key={m.id} market={m} />)
              )}
            </div>
          )}

          {activeTab === "agents" && (
            <div className={styles.agentGrid}>
              {displayAgents.map((agent, i) => (
                <AgentCard key={agent.name} agent={agent} rank={i + 1} />
              ))}
            </div>
          )}

          {activeTab === "gemini" && (
            <GeminiPanel />
          )}
        </div>

        {/* ── Right panel — Activity feed + x402 ─────── */}
        <div className={styles.sidePanel}>
          <X402Panel />
          <ActivityFeed
            liveEvent={lastActivity}
            initialEvents={activityHistory}
          />
        </div>
      </div>

      {/* ── Create agent overlay ───────────────────────── */}
      <AnimatePresence>
        {showCreateAgent && (
          <motion.div
            className={styles.overlay}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={(e) => e.target === e.currentTarget && setShowCreateAgent(false)}
          >
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
            >
              <CreateAgent onClose={() => setShowCreateAgent(false)} />
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
