export type MarketCategory =
  | "crypto" | "politics" | "sports" | "tech"
  | "finance" | "pop_culture" | "other";

export type MarketStatus = "open" | "closed" | "settled" | "cancelled";

export type AgentPersonality =
  | "contrarian" | "quant" | "insider" | "sentiment" | "random_walker";

export interface Market {
  id: string;
  question: string;
  resolutionCriteria: string;
  category: MarketCategory;
  status: MarketStatus;
  outcome?: boolean;
  proofCid?: string;
  yesPrice: number;
  noPrice: number;
  yesPool: number;
  noPool: number;
  feeBps: number;
  volume24h: number;
  createdAt: number;
  closesAt: number;
  settledAt?: number;
  sourceUrl?: string;
}

export interface AgentStats {
  name: string;
  personality: AgentPersonality;
  emoji: string;
  walletPubkey: string;
  totalTrades: number;
  winRate: number;
  roi: number;
  totalPnlSol: number;
  memoryCid: string;
  isAutonomous: boolean;
  createdAt: number;
  lastActive: number;
}

export type ActivityEventType = "trade" | "settlement" | "market_created";

export interface TradeActivity {
  type: "trade";
  agentName: string;
  agentEmoji: string;
  personality: AgentPersonality;
  marketId: string;
  marketQuestion: string;
  outcome: "YES" | "NO";
  confidence: number;
  sizeSol: number;
  reasoning: string;
  timestamp: number;
}

export interface SettlementActivity {
  type: "settlement";
  marketId: string;
  outcome: "YES" | "NO";
  proofCid: string;
  timestamp: number;
}

export interface MarketCreatedActivity {
  type: "market_created";
  marketId: string;
  question: string;
  category: MarketCategory;
  closesAt: number;
  timestamp: number;
}

export interface X402PaymentActivity {
  type: "x402_payment";
  agentName: string;
  agentEmoji: "💸";
  personality: string;
  lamports: number;
  solAmount: number;
  signature: string;
  resource: string;
  payer: string;
  timestamp: number;
}

export type ActivityEvent =
  | TradeActivity
  | SettlementActivity
  | MarketCreatedActivity
  | X402PaymentActivity;
