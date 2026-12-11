from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from mcp.server import MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations
import uvicorn

from goal_agent.config import Settings
from goal_agent.models import (
    GoalStatus,
    MetricDirection,
    MetricType,
    ProgressEventKind,
    RecurrenceKind,
)
from goal_agent.runtime import Components, build_components
from goal_agent.services.mcp_goals import (
    GoalMutationOutput,
    ListGoalsOutput,
    McpGoalFacade,
    MilestoneDraft,
    ProgressOutput,
    ReflectionOutput,
    ReviewContextOutput,
    SyncOutput,
)


SERVER_INSTRUCTIONS = """You are the conversational coordinator for the user's goals. At the beginning of a new goal-management chat, call get_review_context so you can review recent memory; use list_goals before any goal write and never invent IDs. Goal creation must be SMART: specific, measurable, relevant, achievable, and time-bound. Before every write, show the exact proposed change and obtain explicit user confirmation; pass confirmed=true only after that confirmation. Do not synchronize the Word dashboard automatically after writes—tell the user sync is pending. Use get_review_context for accountability conversations. When the user indicates the conversation is ending, offer a concise conversation summary and save it with save_reflection only after the user confirms it."""


class _CompleteHttpResponseMiddleware:
    """Close a response if an upstream SSE task exits before its final body frame.

    MCP Python SDK issue #3494 can otherwise leave Uvicorn with a started but
    incomplete response. The wrapper is intentionally narrow: it only supplies
    the missing empty terminal frame after the wrapped HTTP app has returned.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False
        response_complete = False

        async def tracking_send(message) -> None:
            nonlocal response_started, response_complete
            if message["type"] == "http.response.start":
                response_started = True
            elif message["type"] == "http.response.body" and not message.get(
                "more_body", False
            ):
                response_complete = True
            await send(message)

        await self.app(scope, receive, tracking_send)
        if response_started and not response_complete:
            await send({"type": "http.response.body", "body": b"", "more_body": False})


def _result(output, text: str) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structuredContent=output.model_dump(mode="json"),
    )


def create_server(
    settings: Settings | None = None,
    components: Components | None = None,
) -> MCPServer:
    settings = settings or Settings()
    components = components or build_components(settings, enable_model=False)
    facade = McpGoalFacade(
        goals=components.goals,
        memories=components.memories,
        sync_service=components.sync,
        timezone=settings.timezone,
    )
    server = MCPServer(
        "goal-agent",
        instructions=SERVER_INSTRUCTIONS,
    )

    @server.tool(
        title="List goals",
        description=(
            "Read the user's validated goals. Call before creating, updating, or recording "
            "progress so you use current IDs and avoid duplicates."
        ),
        annotations=ToolAnnotations(
            readOnlyHint=True,
            openWorldHint=False,
            destructiveHint=False,
            idempotentHint=True,
        ),
        structured_output=True,
    )
    def list_goals(
        statuses: list[GoalStatus] | None = None,
        tags: list[str] | None = None,
        include_archived: bool = False,
    ) -> Annotated[CallToolResult, ListGoalsOutput]:
        output = facade.list_goals(
            statuses=statuses,
            tags=tags,
            include_archived=include_archived,
        )
        return _result(output, f"Found {len(output.goals)} goals at revision {output.revision}.")

    @server.tool(
        title="Create a SMART goal",
        description=(
            "Create one validated SMART goal after showing the complete proposed goal and "
            "receiving explicit user confirmation. Call list_goals first."
        ),
        annotations=ToolAnnotations(
            readOnlyHint=False,
            openWorldHint=False,
            destructiveHint=False,
            idempotentHint=False,
        ),
        structured_output=True,
    )
    def create_goal(
        title: str,
        outcome: str,
        motivation: str,
        metric_type: MetricType,
        target_date: date,
        confirmed: bool,
        baseline: Decimal | None = None,
        current: Decimal | None = None,
        target: Decimal | None = None,
        unit: str | None = None,
        direction: MetricDirection | None = None,
        milestones: list[MilestoneDraft] | None = None,
        recurrence_kind: RecurrenceKind | None = None,
        recurrence_target_count: int | None = None,
        recurrence_custom_days: int | None = None,
        tags: list[str] | None = None,
        allow_similar: bool = False,
    ) -> Annotated[CallToolResult, GoalMutationOutput]:
        output = facade.create_goal(
            title=title,
            outcome=outcome,
            motivation=motivation,
            metric_type=metric_type,
            target_date=target_date,
            confirmed=confirmed,
            baseline=baseline,
            current=current,
            target=target,
            unit=unit,
            direction=direction,
            milestones=milestones,
            recurrence_kind=recurrence_kind,
            recurrence_target_count=recurrence_target_count,
            recurrence_custom_days=recurrence_custom_days,
            tags=tags,
            allow_similar=allow_similar,
        )
        return _result(output, output.message)

    @server.tool(
        title="Update a goal",
        description=(
            "Revise an existing goal definition, lifecycle, tags, target, recurrence count, "
            "or archive state after explicit confirmation. Call list_goals first."
        ),
        annotations=ToolAnnotations(
            readOnlyHint=False,
            openWorldHint=False,
            destructiveHint=False,
            idempotentHint=False,
        ),
        structured_output=True,
    )
    def update_goal(
        goal_id: UUID,
        reason: str,
        confirmed: bool,
        title: str | None = None,
        outcome: str | None = None,
        motivation: str | None = None,
        target_date: date | None = None,
        status: GoalStatus | None = None,
        tags: list[str] | None = None,
        metric_target: Decimal | None = None,
        recurrence_target_count: int | None = None,
        archived: bool | None = None,
    ) -> Annotated[CallToolResult, GoalMutationOutput]:
        output = facade.update_goal(
            goal_id=goal_id,
            reason=reason,
            confirmed=confirmed,
            title=title,
            outcome=outcome,
            motivation=motivation,
            target_date=target_date,
            status=status,
            tags=tags,
            metric_target=metric_target,
            recurrence_target_count=recurrence_target_count,
            archived=archived,
        )
        return _result(output, output.message)

    @server.tool(
        title="Record goal progress",
        description=(
            "Append an absolute value, relative delta, milestone completion, or note to one "
            "goal after the user explicitly requests or confirms the update."
        ),
        annotations=ToolAnnotations(
            readOnlyHint=False,
            openWorldHint=False,
            destructiveHint=False,
            idempotentHint=False,
        ),
        structured_output=True,
    )
    def record_progress(
        goal_id: UUID,
        kind: ProgressEventKind,
        confirmed: bool,
        value: Decimal | None = None,
        note: str | None = None,
        milestone_id: UUID | None = None,
    ) -> Annotated[CallToolResult, ProgressOutput]:
        output = facade.record_progress(
            goal_id=goal_id,
            kind=kind,
            confirmed=confirmed,
            value=value,
            note=note,
            milestone_id=milestone_id,
        )
        return _result(output, output.message)

    @server.tool(
        title="Get accountability review context",
        description=(
            "Read overdue, due-soon, paused, and inactive goals plus recent reflection memory "
            "before conducting an accountability conversation."
        ),
        annotations=ToolAnnotations(
            readOnlyHint=True,
            openWorldHint=False,
            destructiveHint=False,
            idempotentHint=True,
        ),
        structured_output=True,
    )
    def get_review_context(
        due_within_days: int = 14,
        inactive_days: int = 14,
    ) -> Annotated[CallToolResult, ReviewContextOutput]:
        output = facade.review_context(
            due_within_days=due_within_days,
            inactive_days=inactive_days,
        )
        return _result(output, f"Found {len(output.candidates)} goals that may benefit from review.")

    @server.tool(
        title="Save a reflection summary",
        description=(
            "Save a concise confirmed accountability or conversation summary to the user's "
            "long-term memory. Never save guessed preferences or an unconfirmed reflection."
        ),
        annotations=ToolAnnotations(
            readOnlyHint=False,
            openWorldHint=False,
            destructiveHint=False,
            idempotentHint=False,
        ),
        structured_output=True,
    )
    def save_reflection(
        narrative: str,
        confirmed: bool,
        goal_ids: list[UUID] | None = None,
        decisions: list[str] | None = None,
        commitments: list[str] | None = None,
        progress_reported: list[str] | None = None,
        obstacles: list[str] | None = None,
        lessons: list[str] | None = None,
        requested_follow_ups: list[str] | None = None,
        stable_preferences: list[str] | None = None,
    ) -> Annotated[CallToolResult, ReflectionOutput]:
        output = facade.save_reflection(
            narrative=narrative,
            confirmed=confirmed,
            goal_ids=goal_ids,
            decisions=decisions,
            commitments=commitments,
            progress_reported=progress_reported,
            obstacles=obstacles,
            lessons=lessons,
            requested_follow_ups=requested_follow_ups,
            stable_preferences=stable_preferences,
        )
        return _result(output, output.message)

    @server.tool(
        title="Synchronize the Word goals dashboard",
        description=(
            "Write the current validated goals to the user's local Word document only after "
            "the user explicitly asks to synchronize it."
        ),
        annotations=ToolAnnotations(
            readOnlyHint=False,
            openWorldHint=False,
            destructiveHint=False,
            idempotentHint=True,
        ),
        structured_output=True,
    )
    def sync_goal_document(confirmed: bool) -> Annotated[CallToolResult, SyncOutput]:
        output = facade.sync_document(confirmed=confirmed)
        return _result(output, f"Synchronized the goals document: {output.document_path}")

    return server


def main() -> None:
    settings = Settings()
    server = create_server(settings=settings)
    print(f"Goal Agent MCP server listening on http://{settings.mcp_host}:{settings.mcp_port}/mcp")
    print("This server is localhost-only. Connect it with ChatGPT Secure MCP Tunnel.")
    app = server.streamable_http_app(
        stateless_http=True,
    )
    uvicorn.run(
        _CompleteHttpResponseMiddleware(app),
        host=settings.mcp_host,
        port=settings.mcp_port,
        log_level="info",
    )


if __name__ == "__main__":
    main()

