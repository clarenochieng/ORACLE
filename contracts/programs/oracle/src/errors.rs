use anchor_lang::prelude::*;

#[error_code]
pub enum OracleError {
    #[msg("Market is not open for betting")]
    MarketNotOpen,
    #[msg("Market has not closed yet")]
    MarketStillOpen,
    #[msg("Market is already settled")]
    MarketAlreadySettled,
    #[msg("Insufficient funds in bet")]
    InsufficientBetAmount,
    #[msg("Position already claimed")]
    AlreadyClaimed,
    #[msg("No winnings to claim")]
    NoWinnings,
    #[msg("Question text too long (max 256 chars)")]
    QuestionTooLong,
    #[msg("Resolution criteria too long (max 512 chars)")]
    CriteriaTooLong,
    #[msg("Close time must be in the future")]
    InvalidCloseTime,
    #[msg("Only the market creator or oracle can settle")]
    Unauthorized,
    #[msg("Only the agent owner can update this agent")]
    NotAgentOwner,
    #[msg("Proof CID too long (max 64 chars)")]
    ProofCidTooLong,
}
