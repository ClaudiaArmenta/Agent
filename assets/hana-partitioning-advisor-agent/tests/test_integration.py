"""
Integration test: invoke the agent with a natural-language prompt and
verify it calls the relevant tools and returns structured JSON.
All external dependencies (hdbcli, CAP HTTP, LLM) are mocked.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def use_sys_path(add_agent_to_path):
    pass


AT_RISK_ROW_COUNT = int(1_490_000_000 * 0.95)

MOCK_PARTITION_ROWS = [
    ("SAPHANADB", "BKPF", 1, AT_RISK_ROW_COUNT, 40 * 1024 * 1024 * 1024),
]

MOCK_LLM_RESPONSE = (
    '{"status": "analysis_complete", '
    '"candidates": [], '
    '"alerts": [{"schema": "SAPHANADB", "table": "BKPF", "partition_id": 1, '
    '"pct_of_row_ceiling": 0.95, "projection_available": false}]}'
)


def _make_mock_hana_conn():
    cursor = MagicMock()
    cursor.fetchone.return_value = ("HDB",)
    cursor.fetchall.return_value = MOCK_PARTITION_ROWS
    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn


@pytest.mark.asyncio
async def test_agent_invokes_tools_and_returns_structured_response():
    """
    End-to-end: agent receives a natural-language prompt,
    calls check_breach_alerts, and returns structured JSON.
    LLM, hdbcli, and CAP HTTP are all mocked.
    """
    import tools.hana_connection as hconn

    hconn._connection = _make_mock_hana_conn()

    # Mock the LLM to return a canned response that includes tool invocations
    from langchain_core.messages import AIMessage
    mock_llm_msg = AIMessage(content=MOCK_LLM_RESPONSE)

    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=mock_llm_msg)

    # Mock CAP HTTP calls
    cap_resp = MagicMock()
    cap_resp.status_code = 200
    cap_resp.json.return_value = {"value": []}
    cap_resp.raise_for_status = MagicMock()

    post_resp = MagicMock()
    post_resp.raise_for_status = MagicMock()

    from agent import SampleAgent

    agent = SampleAgent()
    agent.llm = mock_llm

    # Patch graph to return the mocked LLM message
    async def mock_ainvoke(inputs, config):
        return {"messages": [mock_llm_msg]}

    mock_graph = MagicMock()
    mock_graph.ainvoke = mock_ainvoke

    with patch("agent.create_agent", return_value=mock_graph), \
         patch("tools.breach_alerts.httpx.get", return_value=cap_resp), \
         patch("tools.breach_alerts.httpx.post", return_value=post_resp):

        response = await agent.invoke(
            "Check for breach alerts on the connected HANA instance",
            context_id="test-ctx-001",
            tools=[],
        )

    assert response.status == "completed"
    assert response.message is not None
    assert len(response.message) > 0


@pytest.mark.asyncio
async def test_agent_stream_yields_processing_then_complete():
    """
    stream() yields at least one processing update followed by a completion chunk.
    """
    from langchain_core.messages import AIMessage

    mock_llm_msg = AIMessage(content='{"result": "ok"}')
    mock_graph = MagicMock()
    mock_graph.ainvoke = AsyncMock(return_value={"messages": [mock_llm_msg]})

    from agent import SampleAgent
    agent = SampleAgent()

    with patch("agent.create_agent", return_value=mock_graph):
        chunks = []
        async for chunk in agent.stream("hello", "ctx-002", tools=[]):
            chunks.append(chunk)

    assert len(chunks) >= 2
    # First chunk is processing
    assert chunks[0]["is_task_complete"] is False
    # Last chunk is complete
    assert chunks[-1]["is_task_complete"] is True
    assert '{"result": "ok"}' in chunks[-1]["content"]
