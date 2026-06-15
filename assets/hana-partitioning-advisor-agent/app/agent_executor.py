import logging

from a2a.server.agent_execution import AgentExecutor as A2AAgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import (
    InternalError,
    Part,
    TaskState,
    TextPart,
    UnsupportedOperationError,
)
from a2a.utils import new_agent_text_message, new_task
from a2a.utils.errors import ServerError

from agent import SampleAgent
from mcp_tools import get_mcp_tools
from tools.hana_connection import connect_to_hana
from tools.candidate_scan import scan_partition_candidates
from tools.strategy_recommendation import recommend_partition_strategy
from tools.skew_detection import detect_skew
from tools.breach_alerts import check_breach_alerts
from tools.snapshot_persistence import persist_snapshot

HANA_TOOLS = [
    connect_to_hana,
    scan_partition_candidates,
    recommend_partition_strategy,
    detect_skew,
    check_breach_alerts,
    persist_snapshot,
]

logger = logging.getLogger(__name__)


class AgentExecutor(A2AAgentExecutor):
    def __init__(self):
        self.agent = SampleAgent()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        """Execute the agent and stream results back via A2A protocol.

        Discovers and loads MCP tools from Agent Gateway before each execution.
        Uses cached tools if available and not expired (default 60s TTL).
        Falls back to running without tools if tool loading fails.

        Args:
            context: Request context containing user input and task info
            event_queue: Queue for publishing task status updates

        Raises:
            ServerError: On unrecoverable agent execution errors
        """
        query = context.get_user_input()
        task = context.current_task
        if not task:
            task = new_task(context.message)
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue, task.id, task.context_id)
        try:
            # Load MCP tools with graceful fallback, then add local HANA tools
            try:
                mcp_tools = await get_mcp_tools(use_cache=True)
                if mcp_tools:
                    logger.info(f"Loaded {len(mcp_tools)} MCP tool(s) for agent execution")
                else:
                    logger.info("No MCP tools available")
                    mcp_tools = []
            except Exception:
                logger.exception("Failed to load MCP tools - continuing without tools", exc_info=True)
                mcp_tools = []

            tools = mcp_tools + HANA_TOOLS
            logger.info("Total tools available: %d (MCP: %d, HANA: %d)",
                        len(tools), len(mcp_tools), len(HANA_TOOLS))

            async for item in self.agent.stream(query, task.context_id, tools=tools):
                is_task_complete = item["is_task_complete"]
                require_user_input = item["require_user_input"]
                content = item["content"]

                if require_user_input:
                    # Agent requests more input
                    await updater.update_status(
                        TaskState.input_required,
                        new_agent_text_message(content, task.context_id, task.id),
                        final=True,
                    )
                    break
                elif is_task_complete:
                    # Completed: add artifact and complete task
                    await updater.add_artifact(
                        [Part(root=TextPart(text=content))], name="agent_result"
                    )
                    await updater.complete()
                    break
                else:
                    # Working status update
                    await updater.update_status(
                        TaskState.working,
                        new_agent_text_message(content, task.context_id, task.id),
                    )
        except Exception as e:
            logger.exception("Agent execution error")
            raise ServerError(error=InternalError()) from e

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise ServerError(error=UnsupportedOperationError())
