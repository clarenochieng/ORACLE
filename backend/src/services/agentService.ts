import { AgentStats, AgentPersonality } from "../types";

const AGENT_EMOJIS: Record<AgentPersonality, string> = {
  contrarian: "🎯",
  quant: "📊",
  insider: "🧠",
  sentiment: "🎭",
  random_walker: "🎲",
};

// In-memory agent registry — populated in real time by the Python swarm
// via POST /api/agents/stats. Falls back to zero-state placeholders so the
// UI always has something to render while the swarm is warming up.
const agents = new Map<string, AgentStats>();

function initPlaceholders(): void {
  const now = Math.floor(Date.now() / 1000);
  const personalities: AgentPersonality[] = ["contrarian", "quant", "insider", "sentiment", "random_walker"];
  const names = ["The Contrarian", "The Quant", "The Insider", "The Sentiment Trader", "The Random Walker"];

  for (let i = 0; i < 5; i++) {
    const p = personalities[i];
    const a: AgentStats = {
      name: names[i],
      personality: p,
      emoji: AGENT_EMOJIS[p],
      walletPubkey: "",
      totalTrades: 0,
      winRate: 0,
      roi: 0,
      totalPnlSol: 0,
      memoryCid: "",
      isAutonomous: true,
      createdAt: now,
      lastActive: now,
    };
    agents.set(a.name, a);
  }
}

initPlaceholders();

export function getAllAgents(): AgentStats[] {
  return Array.from(agents.values()).sort((a, b) => b.roi - a.roi);
}

export function getAgent(name: string): AgentStats | null {
  return agents.get(name) ?? null;
}

export function upsertAgent(agent: AgentStats): void {
  agents.set(agent.name, agent);
}

export function getLeaderboard(): AgentStats[] {
  return getAllAgents();
}
