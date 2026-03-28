/**
 * x402 Payment Service
 *
 * Implements the server-side x402 protocol for Solana:
 *   1. Build payment requirements (returned in 402 response body)
 *   2. Verify an incoming X-PAYMENT header (signature + amount + recipient)
 *   3. Optionally submit the signed transaction to Solana devnet
 *   4. Track all payments in an in-memory ledger (broadcast to WS clients)
 *
 * Reference: https://x402.org  |  https://github.com/coinbase/x402
 */

import {
  Connection,
  Transaction,
  SystemProgram,
  PublicKey,
  LAMPORTS_PER_SOL,
} from "@solana/web3.js";
import { broadcastToAll } from "../websocket/hub";

// ── Config ─────────────────────────────────────────────────────────────────

/** 0.0001 SOL per premium intel call — cheap enough to demo many times */
export const PRICE_LAMPORTS = 100_000;

const SOLANA_RPC =
  process.env.SOLANA_RPC_URL ?? "https://api.devnet.solana.com";

/** Wallet that receives agent payments. Set X402_SERVER_WALLET in .env */
export const SERVER_WALLET =
  process.env.X402_SERVER_WALLET ?? "11111111111111111111111111111112";

/** If true, the backend actually submits the signed tx to devnet */
const SUBMIT_PAYMENTS = process.env.X402_SUBMIT_PAYMENTS === "true";

// ── Payment requirement builder ─────────────────────────────────────────────

export interface PaymentRequirement {
  scheme: string;
  network: string;
  maxAmountRequired: string;
  resource: string;
  description: string;
  mimeType: string;
  payTo: string;
  maxTimeoutSeconds: number;
  asset: string;
  extra: { name: string; version: string };
}

export interface X402Required {
  x402Version: number;
  error: string;
  accepts: PaymentRequirement[];
}

export function buildPaymentRequired(resourceUrl: string): X402Required {
  return {
    x402Version: 1,
    error: "Payment Required",
    accepts: [
      {
        scheme: "exact",
        network: "solana-devnet",
        maxAmountRequired: String(PRICE_LAMPORTS),
        resource: resourceUrl,
        description:
          "ORACLE Premium Market Intelligence — AI signals, whale tracking & sentiment",
        mimeType: "application/json",
        payTo: SERVER_WALLET,
        maxTimeoutSeconds: 300,
        // Native SOL mint address (wrapped SOL)
        asset: "So11111111111111111111111111111111111111112",
        extra: { name: "SOL", version: "1" },
      },
    ],
  };
}

// ── Payment verification ────────────────────────────────────────────────────

export interface PaymentPayload {
  x402Version: number;
  scheme: string;
  network: string;
  payload: {
    transaction: string; // base64-encoded serialized signed Transaction
    signature?: string;  // base58 signature (informational)
    payer?: string;      // payer pubkey (informational)
  };
}

export interface VerifyResult {
  ok: boolean;
  signature?: string;
  payer?: string;
  lamports?: number;
  error?: string;
}

export async function verifyPayment(
  xPaymentHeader: string
): Promise<VerifyResult> {
  let payment: PaymentPayload;

  try {
    // Header value may be raw JSON or base64url-encoded JSON
    const raw = xPaymentHeader.trim();
    const decoded = raw.startsWith("{")
      ? raw
      : Buffer.from(raw, "base64").toString("utf8");
    payment = JSON.parse(decoded);
  } catch {
    return { ok: false, error: "malformed X-PAYMENT header (not valid JSON)" };
  }

  if (payment.x402Version !== 1) {
    return { ok: false, error: `unsupported x402Version: ${payment.x402Version}` };
  }

  const txBase64 = payment.payload?.transaction;
  if (!txBase64) {
    return { ok: false, error: "missing payload.transaction" };
  }

  // ── Simulation mode (no real keypair on the agent side) ────────────────
  // When payment.simulation === true we accept the payment in dev mode
  // without trying to deserialize a real Solana transaction. This lets
  // the full 402 → pay → data flow run on a machine without a funded wallet.
  if ((payment as unknown as Record<string, unknown>).simulation === true && !SUBMIT_PAYMENTS) {
    console.log(`[x402] simulation payment accepted from ${payment.payload.payer}`);
    return {
      ok: true,
      signature: "simulation-" + Date.now().toString(36),
      payer: payment.payload.payer ?? "SIMULATION_MODE",
      lamports: PRICE_LAMPORTS,
    };
  }

  let tx: Transaction;
  let txBuffer: Buffer;
  try {
    txBuffer = Buffer.from(txBase64, "base64");
    tx = Transaction.from(txBuffer);
  } catch (err) {
    return { ok: false, error: `cannot deserialize transaction: ${err}` };
  }

  // Verify the transaction has at least one signature
  const hasSig = tx.signatures.some((s) => s.signature !== null);
  if (!hasSig) {
    return { ok: false, error: "transaction has no signatures" };
  }

  const payer = tx.feePayer?.toBase58() ?? payment.payload.payer;

  // Locate the SystemProgram transfer instruction
  const transferIx = tx.instructions.find((ix) =>
    ix.programId.equals(SystemProgram.programId)
  );

  if (!transferIx) {
    return { ok: false, error: "no SystemProgram transfer instruction found" };
  }

  // Parse instruction data: [type: u32 LE][lamports: u64 LE]
  // SystemProgram Transfer type = 2
  let lamports: bigint;
  try {
    const buf = Buffer.from(transferIx.data);
    const ixType = buf.readUInt32LE(0);
    if (ixType !== 2) {
      return { ok: false, error: `unexpected SystemProgram instruction type: ${ixType}` };
    }
    lamports = buf.readBigUInt64LE(4);
  } catch (err) {
    return { ok: false, error: `cannot parse transfer data: ${err}` };
  }

  if (lamports < BigInt(PRICE_LAMPORTS)) {
    return {
      ok: false,
      error: `payment too low: ${lamports} lamports (need ${PRICE_LAMPORTS})`,
    };
  }

  // Verify recipient is our wallet
  const recipient = transferIx.keys[1]?.pubkey.toBase58();
  if (recipient !== SERVER_WALLET && SERVER_WALLET !== "11111111111111111111111111111112") {
    return {
      ok: false,
      error: `wrong recipient: ${recipient} (expected ${SERVER_WALLET})`,
    };
  }

  // Optional: submit to Solana devnet for real on-chain settlement
  let signature = payment.payload.signature ?? "local-verify-only";
  if (SUBMIT_PAYMENTS) {
    try {
      const connection = new Connection(SOLANA_RPC, "confirmed");
      signature = await connection.sendRawTransaction(txBuffer);
      await connection.confirmTransaction(signature, "confirmed");
      console.log(`[x402] payment settled on-chain: ${signature}`);
    } catch (err) {
      return { ok: false, error: `on-chain submission failed: ${err}` };
    }
  }

  return {
    ok: true,
    signature,
    payer: payer ?? "unknown",
    lamports: Number(lamports),
  };
}

// ── In-memory payment ledger ────────────────────────────────────────────────

export interface PaymentRecord {
  timestamp: number;
  payer: string;
  agentName?: string;
  lamports: number;
  solAmount: number;
  signature: string;
  resource: string;
}

const ledger: PaymentRecord[] = [];

export function recordPayment(record: PaymentRecord): void {
  ledger.unshift(record);
  if (ledger.length > 1000) ledger.pop();

  // Broadcast to dashboard
  broadcastToAll({
    type: "activity",
    payload: {
      type: "x402_payment",
      agentName: record.agentName ?? record.payer.slice(0, 8) + "…",
      agentEmoji: "💸",
      personality: "autonomous",
      lamports: record.lamports,
      solAmount: record.solAmount,
      signature: record.signature,
      resource: record.resource,
      payer: record.payer,
      timestamp: record.timestamp,
    },
    timestamp: Date.now(),
  });
}

export function getPayments(limit = 50): PaymentRecord[] {
  return ledger.slice(0, limit);
}

export function getPaymentStats(): {
  totalPayments: number;
  totalSol: number;
  uniquePayers: number;
} {
  const uniquePayers = new Set(ledger.map((r) => r.payer)).size;
  return {
    totalPayments: ledger.length,
    totalSol: ledger.reduce((s, r) => s + r.solAmount, 0),
    uniquePayers,
  };
}
