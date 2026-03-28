"""
x402 Agentic Payment Client — full Solana implementation.

Implements the complete x402 payment protocol (https://x402.org):
  1. Agent sends request → receives 402 Payment Required
  2. Agent parses payment requirements (amount, recipient, network)
  3. Agent creates a signed Solana transfer transaction (does NOT submit it)
  4. Agent retries the request with X-PAYMENT header containing the signed tx
  5. Server verifies + (optionally) submits the tx and serves the data

Signing uses `solders` (Rust Solana SDK Python bindings).
Falls back to "simulation mode" when no private key is configured — useful
for local development without a funded devnet wallet.
"""

from __future__ import annotations

import base64
import json
import os
import struct
import time
from pathlib import Path
from typing import Any, Optional

import httpx
import structlog

log = structlog.get_logger()

# ── Optional solders import ───────────────────────────────────────────────────
try:
    from solders.hash import Hash  # type: ignore[import]
    from solders.instruction import AccountMeta, Instruction  # type: ignore[import]
    from solders.keypair import Keypair  # type: ignore[import]
    from solders.message import Message  # type: ignore[import]
    from solders.pubkey import Pubkey  # type: ignore[import]
    from solders.transaction import Transaction  # type: ignore[import]

    SOLDERS_AVAILABLE = True
except ImportError:
    SOLDERS_AVAILABLE = False
    log.warning(
        "solders_not_installed",
        hint="pip install solders  (enables real on-chain x402 payments)",
    )

SYSTEM_PROGRAM_ID = "11111111111111111111111111111111"
LAMPORTS_PER_SOL = 1_000_000_000


class X402PaymentClient:
    """
    Full x402 client for ORACLE agents.

    When an agent needs premium intelligence data:
    1. Agent calls `fetch_with_payment(url)`
    2. If server responds 402, client signs a Solana transfer transaction
    3. Client retries with the signed tx in X-PAYMENT header
    4. Server verifies, optionally settles on-chain, and returns data

    Simulation mode (no private key): logs what would happen, returns mock data.
    """

    def __init__(
        self,
        solana_rpc_url: str,
        agent_name: str = "ORACLE Agent",
        keypair_path: Optional[str] = None,
        private_key_b58: Optional[str] = None,
        backend_url: str = "http://localhost:4000",
    ):
        self._rpc_url = solana_rpc_url
        self._agent_name = agent_name
        self._backend_url = backend_url
        self._http = httpx.AsyncClient(timeout=20.0)
        self._total_spent_lamports: int = 0
        self._payment_count: int = 0

        # Load keypair
        self._keypair: Optional[Any] = None
        if SOLDERS_AVAILABLE:
            self._keypair = self._load_keypair(keypair_path, private_key_b58)

        if self._keypair:
            log.info(
                "x402_client_ready",
                agent=agent_name,
                wallet=str(self._keypair.pubkey())[:12] + "…",
                mode="live",
            )
        else:
            log.warning(
                "x402_client_simulation_mode",
                agent=agent_name,
                hint="Set ADMIN_KEYPAIR_PATH or X402_PRIVATE_KEY for live payments",
            )

    # ── Keypair loading ──────────────────────────────────────────────────────

    def _load_keypair(
        self,
        keypair_path: Optional[str],
        private_key_b58: Optional[str],
    ) -> Optional[Any]:
        """Try multiple sources for the signing keypair."""
        if not SOLDERS_AVAILABLE:
            return None

        # 1. Explicit base58 private key in env
        if private_key_b58:
            try:
                import base58  # type: ignore[import]
                secret = base58.b58decode(private_key_b58)
                return Keypair.from_bytes(secret)
            except Exception as exc:
                log.warning("x402_keypair_b58_failed", error=str(exc))

        # 2. Solana CLI keypair JSON file
        path = keypair_path or os.getenv("ADMIN_KEYPAIR_PATH", "~/.config/solana/id.json")
        path = str(Path(path).expanduser())
        try:
            with open(path) as f:
                secret_bytes = bytes(json.load(f))
            return Keypair.from_bytes(secret_bytes)
        except FileNotFoundError:
            log.warning("x402_keypair_file_not_found", path=path)
        except Exception as exc:
            log.warning("x402_keypair_load_failed", path=path, error=str(exc))

        return None

    # ── Public API ───────────────────────────────────────────────────────────

    async def fetch_with_payment(
        self,
        url: str,
        max_price_sol: float = 0.005,
        extra_headers: Optional[dict] = None,
    ) -> Optional[Any]:
        """
        Fetch a resource that may require x402 payment.
        Automatically handles the 402 → sign → retry flow.
        Returns parsed JSON on success, None on failure.
        """
        headers = {"X-Agent-Name": self._agent_name, **(extra_headers or {})}

        try:
            resp = await self._http.get(url, headers=headers)
        except httpx.HTTPError as exc:
            log.error("x402_initial_request_failed", url=url, error=str(exc))
            return None

        if resp.status_code == 200:
            return resp.json()

        if resp.status_code == 402:
            try:
                payment_required = resp.json()
            except Exception:
                log.error("x402_malformed_402_body", url=url)
                return None
            return await self._handle_payment_required(
                url, payment_required, max_price_sol, headers
            )

        log.warning("x402_unexpected_status", url=url, status=resp.status_code)
        return None

    # ── Payment flow ─────────────────────────────────────────────────────────

    async def _handle_payment_required(
        self,
        url: str,
        payment_required: dict,
        max_price_sol: float,
        base_headers: dict,
    ) -> Optional[Any]:
        """Parse the 402 body and attempt payment."""
        accepts = payment_required.get("accepts", [])
        if not accepts:
            log.warning("x402_no_accepts_in_402", url=url)
            return None

        # Pick the best matching payment option (prefer solana-devnet)
        requirement = self._pick_requirement(accepts)
        if not requirement:
            log.warning("x402_no_supported_requirement", url=url, accepts=accepts)
            return None

        lamports = int(requirement.get("maxAmountRequired", 0))
        price_sol = lamports / LAMPORTS_PER_SOL
        pay_to = requirement.get("payTo", "")

        log.info(
            "x402_payment_required",
            url=url,
            price_sol=price_sol,
            pay_to=pay_to[:12] + "…",
            network=requirement.get("network"),
        )

        if price_sol > max_price_sol:
            log.warning(
                "x402_price_exceeds_limit",
                required_sol=price_sol,
                max_sol=max_price_sol,
            )
            return None

        # Build and sign the payment transaction
        payment_header = await self._build_payment_header(
            pay_to=pay_to,
            lamports=lamports,
            network=requirement.get("network", "solana-devnet"),
        )

        if payment_header is None:
            return None

        # Retry with payment
        try:
            retry_headers = {
                **base_headers,
                "X-PAYMENT": payment_header,
            }
            resp = await self._http.get(url, headers=retry_headers)
        except httpx.HTTPError as exc:
            log.error("x402_retry_request_failed", url=url, error=str(exc))
            return None

        if resp.status_code == 200:
            self._total_spent_lamports += lamports
            self._payment_count += 1

            payment_response = resp.headers.get("X-PAYMENT-RESPONSE", "{}")
            try:
                pr = json.loads(payment_response)
            except Exception:
                pr = {}

            log.info(
                "x402_payment_success",
                url=url,
                paid_sol=price_sol,
                total_spent_sol=self.total_spent_sol,
                payments=self._payment_count,
                on_chain_sig=pr.get("signature", "local")[:16] + "…",
            )
            return resp.json()

        if resp.status_code == 402:
            err = resp.json().get("error", "unknown")
            log.error("x402_payment_rejected", url=url, error=err)
            return None

        log.warning("x402_retry_unexpected_status", url=url, status=resp.status_code)
        return None

    # ── Requirement selection ────────────────────────────────────────────────

    def _pick_requirement(self, accepts: list[dict]) -> Optional[dict]:
        """
        Pick the best payment option from the accepts list.
        Preference: solana-devnet > solana-mainnet > anything.
        """
        for network in ("solana-devnet", "solana-mainnet", "solana"):
            for req in accepts:
                if req.get("network", "").lower() == network:
                    return req
        return accepts[0] if accepts else None

    # ── Transaction construction and signing ─────────────────────────────────

    async def _build_payment_header(
        self,
        pay_to: str,
        lamports: int,
        network: str,
    ) -> Optional[str]:
        """
        Creates a signed Solana transfer transaction (client-side signing).
        The server receives the signed tx and submits it — client never submits.
        Returns the JSON string to put in X-PAYMENT header.
        """
        if not SOLDERS_AVAILABLE or self._keypair is None:
            return self._build_simulation_header(pay_to, lamports, network)

        try:
            # Fetch latest blockhash from Solana RPC
            blockhash_str = await self._fetch_recent_blockhash()
            if not blockhash_str:
                log.error("x402_blockhash_fetch_failed")
                return None

            # Build SystemProgram Transfer instruction manually
            # Instruction data: [type: u32 LE = 2][lamports: u64 LE]
            ix_data = struct.pack("<IQ", 2, lamports)

            from_pubkey = self._keypair.pubkey()
            to_pubkey = Pubkey.from_string(pay_to)

            ix = Instruction(
                program_id=Pubkey.from_string(SYSTEM_PROGRAM_ID),
                accounts=[
                    AccountMeta(pubkey=from_pubkey, is_signer=True, is_writable=True),
                    AccountMeta(pubkey=to_pubkey, is_signer=False, is_writable=True),
                ],
                data=bytes(ix_data),
            )

            blockhash = Hash.from_string(blockhash_str)
            msg = Message.new_with_blockhash([ix], from_pubkey, blockhash)
            tx = Transaction([self._keypair], msg, blockhash)

            tx_bytes = bytes(tx)
            tx_b64 = base64.b64encode(tx_bytes).decode()

            # Build x402 payment payload
            payment_obj = {
                "x402Version": 1,
                "scheme": "exact",
                "network": network,
                "payload": {
                    "transaction": tx_b64,
                    "payer": str(from_pubkey),
                },
            }
            return json.dumps(payment_obj)

        except Exception as exc:
            log.error("x402_sign_failed", error=str(exc), exc_info=True)
            return None

    async def _fetch_recent_blockhash(self) -> Optional[str]:
        """Fetch the latest blockhash from the Solana RPC node."""
        try:
            resp = await self._http.post(
                self._rpc_url,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "getLatestBlockhash",
                    "params": [{"commitment": "finalized"}],
                },
                headers={"Content-Type": "application/json"},
            )
            resp.raise_for_status()
            return resp.json()["result"]["value"]["blockhash"]
        except Exception as exc:
            log.error("x402_rpc_error", error=str(exc))
            return None

    # ── Simulation mode (no wallet) ──────────────────────────────────────────

    def _build_simulation_header(
        self, pay_to: str, lamports: int, network: str
    ) -> str:
        """
        Returns a simulation payment header when no real keypair is available.
        The backend recognises 'simulation' payer and can allow it in dev mode.
        """
        fake_tx_bytes = base64.b64encode(
            b"SIMULATION:" + pay_to.encode() + struct.pack(">Q", lamports)
        ).decode()
        payment_obj = {
            "x402Version": 1,
            "scheme": "exact",
            "network": network,
            "simulation": True,
            "payload": {
                "transaction": fake_tx_bytes,
                "payer": "SIMULATION_MODE",
            },
        }
        log.info(
            "x402_simulation_payment",
            lamports=lamports,
            sol=lamports / LAMPORTS_PER_SOL,
            pay_to=pay_to[:12] + "…",
        )
        return json.dumps(payment_obj)

    # ── Properties & lifecycle ───────────────────────────────────────────────

    @property
    def total_spent_sol(self) -> float:
        return self._total_spent_lamports / LAMPORTS_PER_SOL

    @property
    def payment_count(self) -> int:
        return self._payment_count

    @property
    def wallet_pubkey(self) -> Optional[str]:
        if self._keypair:
            return str(self._keypair.pubkey())
        return None

    async def close(self) -> None:
        await self._http.aclose()
