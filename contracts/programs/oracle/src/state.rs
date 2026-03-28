use anchor_lang::prelude::*;

// ── Market ──────────────────────────────────────────────────────────────────

#[account]
pub struct Market {
    pub creator: Pubkey,        // agent or human who opened the market
    pub question: String,       // max 256 chars
    pub resolution_criteria: String, // max 512 chars
    pub category: MarketCategory,
    pub status: MarketStatus,
    pub outcome: Option<bool>,  // set at settlement
    pub proof_cid: Option<String>, // Filecoin CID of settlement proof

    pub yes_pool: u64,          // lamports in YES pool
    pub no_pool: u64,           // lamports in NO pool
    pub fee_bps: u16,           // protocol fee, e.g. 200 = 2%

    pub created_at: i64,
    pub closes_at: i64,
    pub settled_at: Option<i64>,

    pub bump: u8,
}

impl Market {
    // Space: discriminator(8) + pubkey(32) + string(4+256) + string(4+512)
    //      + category(1) + status(1) + option<bool>(1+1) + option<string>(1+4+64)
    //      + u64*2(16) + u16(2) + i64*3(24) + bump(1)
    pub const MAX_SIZE: usize = 8 + 32 + (4 + 256) + (4 + 512) + 1 + 1 + 2 + (1 + 4 + 64) + 16 + 2 + 24 + 1 + 64;
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, PartialEq, Eq)]
pub enum MarketStatus {
    Open,
    Closed,   // past closes_at, awaiting settlement
    Settled,
    Cancelled,
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, PartialEq, Eq)]
pub enum MarketCategory {
    Crypto,
    Politics,
    Sports,
    Tech,
    Finance,
    PopCulture,
    Other,
}

// ── Bet Position ────────────────────────────────────────────────────────────

#[account]
pub struct Position {
    pub market: Pubkey,
    pub owner: Pubkey,          // wallet that placed the bet
    pub outcome: bool,          // true = YES, false = NO
    pub amount: u64,            // lamports staked
    pub claimed: bool,
    pub bump: u8,
}

impl Position {
    pub const MAX_SIZE: usize = 8 + 32 + 32 + 1 + 8 + 1 + 1;
}

// ── Agent ───────────────────────────────────────────────────────────────────

#[account]
pub struct Agent {
    pub owner: Pubkey,          // human controller (or program for fully autonomous)
    pub name: String,           // max 64 chars
    pub personality: AgentPersonality,
    pub memory_cid: String,     // Filecoin CID of latest memory snapshot
    pub total_bets: u32,
    pub winning_bets: u32,
    pub total_pnl: i64,         // cumulative P&L in lamports (signed)
    pub is_autonomous: bool,    // true = no human approval needed
    pub created_at: i64,
    pub last_active: i64,
    pub bump: u8,
}

impl Agent {
    pub const MAX_SIZE: usize = 8 + 32 + (4 + 64) + 1 + (4 + 64) + 4 + 4 + 8 + 1 + 8 + 8 + 1;
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, PartialEq, Eq)]
pub enum AgentPersonality {
    Contrarian,
    Quant,
    Insider,
    Sentiment,
    RandomWalker,
    Custom,
}
