"""
Tool: persist_snapshot
Persists partition row-count snapshot to the CAP OData service.
"""
from __future__ import annotations

import logging
import os

import httpx
from langchain_core.tools import tool

logger = logging.getLogger(__name__)

CAP_SERVICE_URL = os.environ.get("CAP_SERVICE_URL", "http://localhost:4004")


@tool
def persist_snapshot(snapshot_payload: dict) -> dict:
    """
    Persist a partition row-count snapshot to the CAP OData service.

    Expected payload keys:
        instanceSid, tableSchema, tableName, partitionId, rowCount, sizeMb, capturedAt

    Returns:
        {"status": "persisted", "snapshot_id": "..."} on success
        {"status": "persistence_failed", "reason": "..."} when CAP is unreachable
    """
    url = f"{CAP_SERVICE_URL}/PartitioningService/Snapshots"
    try:
        resp = httpx.post(url, json=snapshot_payload, timeout=5.0)
        resp.raise_for_status()
        data = resp.json()
        snapshot_id = data.get("ID", "unknown")
        logger.info("Snapshot persisted to CAP — id=%s", snapshot_id)
        return {"status": "persisted", "snapshot_id": snapshot_id}

    except httpx.ConnectError as exc:
        logger.warning("persist_snapshot failed — CAP service unreachable, url=%s", url)
        return {"status": "persistence_failed", "reason": f"CAP service unreachable: {exc}"}
    except httpx.HTTPStatusError as exc:
        logger.warning("persist_snapshot HTTP error — status=%s url=%s", exc.response.status_code, url)
        return {"status": "persistence_failed", "reason": f"HTTP {exc.response.status_code}: {exc.response.text}"}
    except Exception as exc:
        logger.warning("persist_snapshot failed — url=%s error=%s", url, exc)
        return {"status": "persistence_failed", "reason": str(exc)}
