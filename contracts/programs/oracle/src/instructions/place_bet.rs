use anchor_lang::prelude::*;
use anchor_lang::system_program;
use crate::state::{Market, MarketStatus, Position};
use crate::errors::OracleError;

pub const MIN_BET: u64 = 1_000_000; // 0.001 SOL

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

pub fn handler(ctx: Context<PlaceBet>, outcome: bool, amount_lamports: u64) -> Result<()> {
    let clock = Clock::get()?;
    let market = &mut ctx.accounts.market;

    require!(
        clock.unix_timestamp < market.closes_at,
        OracleError::MarketNotOpen
    );
    require!(amount_lamports >= MIN_BET, OracleError::InsufficientBetAmount);

    // Transfer lamports from bettor to market account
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

    // Deduct protocol fee
    let fee = (amount_lamports as u128 * market.fee_bps as u128 / 10_000) as u64;
    let net = amount_lamports - fee;

    if outcome {
        market.yes_pool += net;
    } else {
        market.no_pool += net;
    }

    let position = &mut ctx.accounts.position;
    position.market = market.key();
    position.owner = ctx.accounts.bettor.key();
    position.outcome = outcome;
    position.amount = net;
    position.claimed = false;
    position.bump = ctx.bumps.position;

    emit!(BetPlaced {
        market: market.key(),
        bettor: position.owner,
        outcome,
        amount: net,
        yes_pool: market.yes_pool,
        no_pool: market.no_pool,
    });

    Ok(())
}

#[event]
pub struct BetPlaced {
    pub market: Pubkey,
    pub bettor: Pubkey,
    pub outcome: bool,
    pub amount: u64,
    pub yes_pool: u64,
    pub no_pool: u64,
}
