pub mod claim_winnings;
pub mod create_market;
pub mod place_bet;
pub mod register_agent;
pub mod settle_market;
pub mod update_agent;

// Export context structs, params, and events — but NOT handler fns (avoids name collision)
pub use claim_winnings::{ClaimWinnings, WinningsClaimed};
pub use create_market::{CreateMarket, CreateMarketParams, MarketCreated};
pub use place_bet::{PlaceBet, BetPlaced};
pub use register_agent::{RegisterAgent, RegisterAgentParams, AgentRegistered};
pub use settle_market::{SettleMarket, MarketSettled};
pub use update_agent::UpdateAgent;
