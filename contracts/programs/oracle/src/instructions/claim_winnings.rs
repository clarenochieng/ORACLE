use anchor_lang::prelude::*;
use crate::state::{Market, MarketStatus, Position};
use crate::errors::OracleError;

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

pub fn handler(ctx: Context<ClaimWinnings>) -> Result<()> {
    let market = &ctx.accounts.market;
    let position = &mut ctx.accounts.position;

    let winning_outcome = market.outcome.unwrap();

    require!(
        position.outcome == winning_outcome,
        OracleError::NoWinnings
    );

    // Payout = stake * total_pool / winning_pool
    let total_pool = market.yes_pool + market.no_pool;
    let winning_pool = if winning_outcome { market.yes_pool } else { market.no_pool };

    let payout = (position.amount as u128 * total_pool as u128 / winning_pool as u128) as u64;

    position.claimed = true;

    // Transfer payout from market PDA to winner
    **ctx
        .accounts
        .market
        .to_account_info()
        .try_borrow_mut_lamports()? -= payout;
    **ctx
        .accounts
        .winner
        .to_account_info()
        .try_borrow_mut_lamports()? += payout;

    emit!(WinningsClaimed {
        market: market.key(),
        winner: position.owner,
        payout,
    });

    Ok(())
}

#[event]
pub struct WinningsClaimed {
    pub market: Pubkey,
    pub winner: Pubkey,
    pub payout: u64,
}
