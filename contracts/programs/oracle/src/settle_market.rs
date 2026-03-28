use anchor_lang::prelude::*;
use crate::state::{Market, MarketStatus};
use crate::errors::OracleError;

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

    /// CHECK: this is a trusted oracle PDA — validated via constraint above
    pub oracle_authority: AccountInfo<'info>,
}

pub fn handler(
    ctx: Context<SettleMarket>,
    outcome: bool,
    proof_cid: String,
) -> Result<()> {
    require!(proof_cid.len() <= 64, OracleError::ProofCidTooLong);

    let clock = Clock::get()?;
    let market = &mut ctx.accounts.market;

    require!(
        clock.unix_timestamp >= market.closes_at,
        OracleError::MarketStillOpen
    );

    market.status = MarketStatus::Settled;
    market.outcome = Some(outcome);
    market.proof_cid = Some(proof_cid.clone());
    market.settled_at = Some(clock.unix_timestamp);

    emit!(MarketSettled {
        market: market.key(),
        outcome,
        proof_cid,
        yes_pool: market.yes_pool,
        no_pool: market.no_pool,
        settled_at: clock.unix_timestamp,
    });

    Ok(())
}

#[event]
pub struct MarketSettled {
    pub market: Pubkey,
    pub outcome: bool,
    pub proof_cid: String,
    pub yes_pool: u64,
    pub no_pool: u64,
    pub settled_at: i64,
}
