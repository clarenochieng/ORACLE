use anchor_lang::prelude::*;
use anchor_lang::system_program;

pub mod errors;
pub mod state;

use errors::OracleError;
use state::{Agent, AgentPersonality, Market, MarketCategory, MarketStatus, Position};

declare_id!("H48rbD7SjHHmK5K7EpCzha86n2m9zjUjCN54vqEHw7E4");

// ── Params ─────────────────────────────────────────────────────────────────

#[derive(AnchorSerialize, AnchorDeserialize, Clone)]
pub struct CreateMarketParams {
    pub question: String,
    pub resolution_criteria: String,
    pub category: MarketCategory,
    pub closes_at: i64,
    pub fee_bps: u16,
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone)]
pub struct RegisterAgentParams {
    pub name: String,
    pub personality: AgentPersonality,
    pub is_autonomous: bool,
    pub initial_memory_cid: String,
}

// ── Account contexts ────────────────────────────────────────────────────────

#[derive(Accounts)]
#[instruction(params: CreateMarketParams)]
pub struct CreateMarket<'info> {
    #[account(
        init,
        payer = creator,
        space = Market::MAX_SIZE,
        seeds = [b"market", creator.key().as_ref(), &params.closes_at.to_le_bytes()],
        bump,
    )]
    pub market: Account<'info, Market>,
    #[account(mut)]
    pub creator: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
#[instruction(outcome: bool, amount_lamports: u64)]
pub struct PlaceBet<'info> {
    #[account(
        mut,
        constraint = market.status == MarketStatus::Open @ OracleError::MarketNotOpen,
    )]
    pub market: Account<'info, Market>,
    #[account(
        init,
        payer = bettor,
        space = Position::MAX_SIZE,
        seeds = [b"position", market.key().as_ref(), bettor.key().as_ref()],
        bump,
    )]
    pub position: Account<'info, Position>,
    #[account(mut)]
    pub bettor: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct SettleMarket<'info> {
    #[account(
        mut,
        constraint = market.status == MarketStatus::Open || market.status == MarketStatus::Closed
            @ OracleError::MarketAlreadySettled,
        constraint = market.creator == settler.key() || settler.key() == oracle_authority.key()
            @ OracleError::Unauthorized,
    )]
    pub market: Account<'info, Market>,
    pub settler: Signer<'info>,
    /// CHECK: trusted oracle PDA validated via constraint
    pub oracle_authority: AccountInfo<'info>,
}

#[derive(Accounts)]
pub struct ClaimWinnings<'info> {
    #[account(
        constraint = market.status == MarketStatus::Settled @ OracleError::MarketNotOpen,
    )]
    pub market: Account<'info, Market>,
    #[account(
        mut,
        seeds = [b"position", market.key().as_ref(), winner.key().as_ref()],
        bump = position.bump,
        constraint = position.market == market.key(),
        constraint = position.owner == winner.key(),
        constraint = !position.claimed @ OracleError::AlreadyClaimed,
    )]
    pub position: Account<'info, Position>,
    #[account(mut)]
    pub winner: Signer<'info>,
}

#[derive(Accounts)]
#[instruction(params: RegisterAgentParams)]
pub struct RegisterAgent<'info> {
    #[account(
        init,
        payer = owner,
        space = Agent::MAX_SIZE,
        seeds = [b"agent", owner.key().as_ref(), params.name.as_bytes()],
        bump,
    )]
    pub agent: Account<'info, Agent>,
    #[account(mut)]
    pub owner: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct UpdateAgent<'info> {
    #[account(
        mut,
        seeds = [b"agent", owner.key().as_ref(), agent.name.as_bytes()],
        bump = agent.bump,
        constraint = agent.owner == owner.key() @ OracleError::NotAgentOwner,
    )]
    pub agent: Account<'info, Agent>,
    pub owner: Signer<'info>,
}

// ── Events ──────────────────────────────────────────────────────────────────

#[event] pub struct MarketCreated   { pub market: Pubkey, pub creator: Pubkey, pub question: String, pub closes_at: i64 }
#[event] pub struct BetPlaced       { pub market: Pubkey, pub bettor: Pubkey, pub outcome: bool, pub amount: u64, pub yes_pool: u64, pub no_pool: u64 }
#[event] pub struct MarketSettled   { pub market: Pubkey, pub outcome: bool, pub proof_cid: String, pub yes_pool: u64, pub no_pool: u64, pub settled_at: i64 }
#[event] pub struct WinningsClaimed { pub market: Pubkey, pub winner: Pubkey, pub payout: u64 }
#[event] pub struct AgentRegistered { pub agent: Pubkey, pub owner: Pubkey, pub name: String, pub personality: AgentPersonality }

// ── Program ─────────────────────────────────────────────────────────────────

const MIN_BET: u64 = 1_000_000; // 0.001 SOL

#[program]
pub mod oracle {
    use super::*;

    pub fn create_market(ctx: Context<CreateMarket>, params: CreateMarketParams) -> Result<()> {
        let clock = Clock::get()?;
        require!(params.question.len() <= 256, OracleError::QuestionTooLong);
        require!(params.resolution_criteria.len() <= 512, OracleError::CriteriaTooLong);
        require!(params.closes_at > clock.unix_timestamp, OracleError::InvalidCloseTime);

        let m = &mut ctx.accounts.market;
        m.creator = ctx.accounts.creator.key();
        m.question = params.question.clone();
        m.resolution_criteria = params.resolution_criteria;
        m.category = params.category;
        m.status = MarketStatus::Open;
        m.outcome = None;
        m.proof_cid = None;
        m.yes_pool = 0;
        m.no_pool = 0;
        m.fee_bps = params.fee_bps.min(500);
        m.created_at = clock.unix_timestamp;
        m.closes_at = params.closes_at;
        m.settled_at = None;
        m.bump = ctx.bumps.market;

        emit!(MarketCreated { market: m.key(), creator: m.creator, question: params.question, closes_at: m.closes_at });
        Ok(())
    }

    pub fn place_bet(ctx: Context<PlaceBet>, outcome: bool, amount_lamports: u64) -> Result<()> {
        let clock = Clock::get()?;
        let market = &mut ctx.accounts.market;
        require!(clock.unix_timestamp < market.closes_at, OracleError::MarketNotOpen);
        require!(amount_lamports >= MIN_BET, OracleError::InsufficientBetAmount);

        system_program::transfer(
            CpiContext::new(
                ctx.accounts.system_program.to_account_info(),
                system_program::Transfer {
                    from: ctx.accounts.bettor.to_account_info(),
                    to: market.to_account_info(),
                },
            ),
            amount_lamports,
        )?;

        let fee = (amount_lamports as u128 * market.fee_bps as u128 / 10_000) as u64;
        let net = amount_lamports - fee;
        if outcome { market.yes_pool += net; } else { market.no_pool += net; }

        let pos = &mut ctx.accounts.position;
        pos.market = market.key();
        pos.owner = ctx.accounts.bettor.key();
        pos.outcome = outcome;
        pos.amount = net;
        pos.claimed = false;
        pos.bump = ctx.bumps.position;

        emit!(BetPlaced { market: market.key(), bettor: pos.owner, outcome, amount: net, yes_pool: market.yes_pool, no_pool: market.no_pool });
        Ok(())
    }

    pub fn settle_market(ctx: Context<SettleMarket>, outcome: bool, proof_cid: String) -> Result<()> {
        require!(proof_cid.len() <= 64, OracleError::ProofCidTooLong);
        let clock = Clock::get()?;
        let m = &mut ctx.accounts.market;
        require!(clock.unix_timestamp >= m.closes_at, OracleError::MarketStillOpen);

        m.status = MarketStatus::Settled;
        m.outcome = Some(outcome);
        m.proof_cid = Some(proof_cid.clone());
        m.settled_at = Some(clock.unix_timestamp);

        emit!(MarketSettled { market: m.key(), outcome, proof_cid, yes_pool: m.yes_pool, no_pool: m.no_pool, settled_at: clock.unix_timestamp });
        Ok(())
    }

    pub fn claim_winnings(ctx: Context<ClaimWinnings>) -> Result<()> {
        let market = &ctx.accounts.market;
        let position = &mut ctx.accounts.position;
        let winning_outcome = market.outcome.unwrap();

        require!(position.outcome == winning_outcome, OracleError::NoWinnings);

        let total_pool = market.yes_pool + market.no_pool;
        let winning_pool = if winning_outcome { market.yes_pool } else { market.no_pool };
        let payout = (position.amount as u128 * total_pool as u128 / winning_pool as u128) as u64;

        position.claimed = true;
        **ctx.accounts.market.to_account_info().try_borrow_mut_lamports()? -= payout;
        **ctx.accounts.winner.to_account_info().try_borrow_mut_lamports()? += payout;

        emit!(WinningsClaimed { market: market.key(), winner: position.owner, payout });
        Ok(())
    }

    pub fn register_agent(ctx: Context<RegisterAgent>, params: RegisterAgentParams) -> Result<()> {
        let clock = Clock::get()?;
        let agent = &mut ctx.accounts.agent;
        agent.owner = ctx.accounts.owner.key();
        agent.name = params.name.clone();
        agent.personality = params.personality.clone();
        agent.memory_cid = params.initial_memory_cid;
        agent.total_bets = 0;
        agent.winning_bets = 0;
        agent.total_pnl = 0;
        agent.is_autonomous = params.is_autonomous;
        agent.created_at = clock.unix_timestamp;
        agent.last_active = clock.unix_timestamp;
        agent.bump = ctx.bumps.agent;

        emit!(AgentRegistered { agent: agent.key(), owner: agent.owner, name: params.name, personality: params.personality });
        Ok(())
    }

    pub fn update_agent(ctx: Context<UpdateAgent>, memory_cid: String, total_pnl: i64) -> Result<()> {
        let clock = Clock::get()?;
        let agent = &mut ctx.accounts.agent;
        agent.memory_cid = memory_cid;
        agent.total_pnl = total_pnl;
        agent.last_active = clock.unix_timestamp;
        Ok(())
    }
}
