use anchor_lang::prelude::*;
use crate::state::{Market, MarketStatus, MarketCategory};
use crate::errors::OracleError;

#[derive(AnchorSerialize, AnchorDeserialize, Clone)]
pub struct CreateMarketParams {
    pub question: String,
    pub resolution_criteria: String,
    pub category: MarketCategory,
    pub closes_at: i64,
    pub fee_bps: u16,
}

#[derive(Accounts)]
#[instruction(params: CreateMarketParams)]
pub struct CreateMarket<'info> {
    #[account(
        init,
        payer = creator,
        space = Market::MAX_SIZE,
        seeds = [
            b"market",
            creator.key().as_ref(),
            &params.closes_at.to_le_bytes(),
        ],
        bump,
    )]
    pub market: Account<'info, Market>,

    #[account(mut)]
    pub creator: Signer<'info>,

    pub system_program: Program<'info, System>,
}

pub fn handler(ctx: Context<CreateMarket>, params: CreateMarketParams) -> Result<()> {
    let clock = Clock::get()?;

    require!(params.question.len() <= 256, OracleError::QuestionTooLong);
    require!(
        params.resolution_criteria.len() <= 512,
        OracleError::CriteriaTooLong
    );
    require!(
        params.closes_at > clock.unix_timestamp,
        OracleError::InvalidCloseTime
    );

    let market = &mut ctx.accounts.market;
    market.creator = ctx.accounts.creator.key();
    market.question = params.question;
    market.resolution_criteria = params.resolution_criteria;
    market.category = params.category;
    market.status = MarketStatus::Open;
    market.outcome = None;
    market.proof_cid = None;
    market.yes_pool = 0;
    market.no_pool = 0;
    market.fee_bps = params.fee_bps.min(500); // cap at 5%
    market.created_at = clock.unix_timestamp;
    market.closes_at = params.closes_at;
    market.settled_at = None;
    market.bump = ctx.bumps.market;

    emit!(MarketCreated {
        market: market.key(),
        creator: market.creator,
        question: market.question.clone(),
        closes_at: market.closes_at,
    });

    Ok(())
}

#[event]
pub struct MarketCreated {
    pub market: Pubkey,
    pub creator: Pubkey,
    pub question: String,
    pub closes_at: i64,
}
