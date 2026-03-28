use anchor_lang::prelude::*;
use crate::state::{Agent, AgentPersonality};

#[derive(AnchorSerialize, AnchorDeserialize, Clone)]
pub struct RegisterAgentParams {
    pub name: String,
    pub personality: AgentPersonality,
    pub is_autonomous: bool,
    pub initial_memory_cid: String,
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

pub fn handler(ctx: Context<RegisterAgent>, params: RegisterAgentParams) -> Result<()> {
    let clock = Clock::get()?;
    let agent = &mut ctx.accounts.agent;

    agent.owner = ctx.accounts.owner.key();
    agent.name = params.name;
    agent.personality = params.personality;
    agent.memory_cid = params.initial_memory_cid;
    agent.total_bets = 0;
    agent.winning_bets = 0;
    agent.total_pnl = 0;
    agent.is_autonomous = params.is_autonomous;
    agent.created_at = clock.unix_timestamp;
    agent.last_active = clock.unix_timestamp;
    agent.bump = ctx.bumps.agent;

    emit!(AgentRegistered {
        agent: agent.key(),
        owner: agent.owner,
        name: agent.name.clone(),
        personality: agent.personality.clone(),
    });

    Ok(())
}

#[event]
pub struct AgentRegistered {
    pub agent: Pubkey,
    pub owner: Pubkey,
    pub name: String,
    pub personality: AgentPersonality,
}
