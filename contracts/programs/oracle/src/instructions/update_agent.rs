use anchor_lang::prelude::*;
use crate::state::Agent;
use crate::errors::OracleError;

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

pub fn handler(ctx: Context<UpdateAgent>, memory_cid: String, total_pnl: i64) -> Result<()> {
    let clock = Clock::get()?;
    let agent = &mut ctx.accounts.agent;

    agent.memory_cid = memory_cid;
    agent.total_pnl = total_pnl;
    agent.last_active = clock.unix_timestamp;

    Ok(())
}
