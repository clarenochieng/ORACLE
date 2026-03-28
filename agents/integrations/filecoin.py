"""
Filecoin / web3.storage client for decentralised agent memory + settlement proofs.
Agent memory is snapshotted as JSON and stored on Filecoin via web3.storage.
"""

from __future__ import annotations

import json
from typing import Any, Optional

import httpx
import structlog

log = structlog.get_logger()

W3S_UPLOAD_URL = "https://up.web3.storage"
W3S_GATEWAY = "https://w3s.link"


class FilecoinStorage:
    def __init__(self, token: str):
        self._token = token
        self._http = httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token}"},
            timeout=30.0,
        )

    # ── Agent memory ────────────────────────────────────────────────────────

    async def save_agent_memory(self, agent_name: str, memory: dict[str, Any]) -> Optional[str]:
        """
        Persist agent memory dict to Filecoin. Returns the CID.
        Memory includes: trade history, learned parameters, performance stats.
        """
        payload = json.dumps(
            {
                "agent": agent_name,
                "memory": memory,
                "version": 1,
            }
        ).encode()

        try:
            resp = await self._http.post(
                f"{W3S_UPLOAD_URL}/upload",
                content=payload,
                headers={
                    "Authorization": f"Bearer {self._token}",
                    "Content-Type": "application/json",
                    "X-Name": f"oracle-agent-{agent_name}-memory",
                },
            )
            resp.raise_for_status()
            cid = resp.json().get("cid")
            log.info("agent_memory_saved", agent=agent_name, cid=cid)
            return cid
        except httpx.HTTPError as exc:
            log.error("filecoin_save_memory_failed", agent=agent_name, error=str(exc))
            return None

    async def load_agent_memory(self, cid: str) -> Optional[dict[str, Any]]:
        """Load agent memory from Filecoin by CID."""
        if not cid:
            return None
        try:
            resp = await self._http.get(f"{W3S_GATEWAY}/ipfs/{cid}")
            resp.raise_for_status()
            return resp.json().get("memory")
        except httpx.HTTPError as exc:
            log.error("filecoin_load_memory_failed", cid=cid, error=str(exc))
            return None

    # ── Settlement proofs ───────────────────────────────────────────────────

    async def save_settlement_proof(
        self,
        market_id: str,
        proof: dict[str, Any],
    ) -> Optional[str]:
        """
        Store settlement evidence on Filecoin.
        Proof includes: data source, raw value, timestamp, signature.
        """
        payload = json.dumps(
            {
                "market_id": market_id,
                "proof": proof,
                "oracle": "ORACLE-autonomous-settlement-v1",
            }
        ).encode()

        try:
            resp = await self._http.post(
                f"{W3S_UPLOAD_URL}/upload",
                content=payload,
                headers={
                    "Authorization": f"Bearer {self._token}",
                    "Content-Type": "application/json",
                    "X-Name": f"oracle-proof-{market_id}",
                },
            )
            resp.raise_for_status()
            cid = resp.json().get("cid")
            log.info("settlement_proof_saved", market_id=market_id, cid=cid)
            return cid
        except httpx.HTTPError as exc:
            log.error("filecoin_save_proof_failed", market_id=market_id, error=str(exc))
            return None

    def gateway_url(self, cid: str) -> str:
        return f"{W3S_GATEWAY}/ipfs/{cid}"

    async def close(self) -> None:
        await self._http.aclose()
