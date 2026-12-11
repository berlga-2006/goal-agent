from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID, uuid4

import typer
from langchain_core.messages import HumanMessage
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from goal_agent.config import Settings
from goal_agent.errors import external_error_reference, friendly_external_error
from goal_agent.models import PresentationPreferences, utc_now
from goal_agent.runtime import build_agent_graph, build_components, validate_model


app = typer.Typer(add_completion=False, help="Run the Gemini-powered Goal Agent.")
console = Console()


HELP = """[bold]Conversation[/bold]
  /add       Define a SMART goal
  /update    Record progress
  /review    Reflect on selected goals
  /undo      Reverse the latest eligible current-session change

[bold]Local and integration commands[/bold]
  /goals     Show non-archived goals (works offline)
  /sync      Refresh the Word dashboard
  /memory    List stored conversation summaries
  /theme     Set the Word dashboard accent color
  /export    Export goals and memories
  /import    Preview and import an archive
  /help      Show this help
  /exit      Save a summary and leave
"""


def response_panel(response: str) -> Panel:
    """Render model Markdown while keeping it inside the Goal Agent panel."""

    return Panel(Markdown(response), title="Goal Agent", border_style="blue")


def _show_goals(components: Any) -> None:
    result = components.goals.get_goals()
    table = Table(title=f"Goals • revision {result.revision}")
    table.add_column("Goal")
    table.add_column("Status")
    table.add_column("Progress")
    table.add_column("Target")
    for goal in result.goals:
        ratio = goal.metric.progress_ratio()
        progress = "—" if ratio is None else f"{ratio * 100:.0f}%"
        table.add_row(goal.title, goal.status.value, progress, goal.target_date.isoformat())
    if result.goals:
        console.print(table)
    else:
        console.print("No non-archived goals yet. Use [bold]/add[/bold] to create one.")


def _matching_memory(components: Any, prefix: str):
    matches = [item for item in components.memories.list_all() if str(item.session_id).startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f"Expected one matching memory, found {len(matches)}")
    return matches[0]


def _handle_memory(components: Any, text: str) -> None:
    memories = components.memories.list_all()
    parts = text.split()
    if len(parts) >= 3 and parts[1].lower() in {"show", "delete", "edit"}:
        item = _matching_memory(components, parts[2])
        action = parts[1].lower()
        if action == "show":
            console.print_json(data=item.model_dump(mode="json"))
            return
        if action == "delete":
            if Confirm.ask(f"Delete memory {str(item.session_id)[:8]}?", default=False):
                components.memories.delete(item.session_id)
                console.print("Memory deleted.")
            return
        narrative = Prompt.ask("Corrected summary", default=item.narrative)
        components.memories.save(item.model_copy(update={"narrative": narrative}))
        console.print("Memory updated.")
        return
    if not memories:
        console.print("No conversation summaries have been saved yet.")
        return
    table = Table(title="Conversation memory")
    table.add_column("Session")
    table.add_column("Ended")
    table.add_column("Summary")
    for item in memories[:20]:
        table.add_row(str(item.session_id)[:8], item.ended_at.date().isoformat(), item.narrative)
    console.print(table)


def _contrast_warning(accent: str) -> bool:
    named = {
        "blue": "#3B6EA8", "green": "#397A4A", "purple": "#6B4C9A",
        "teal": "#287D7D", "orange": "#A85D20", "red": "#A43E3E", "gray": "#606770",
    }
    value = named.get(accent.lower(), accent).lstrip("#")
    channels = [int(value[index:index + 2], 16) / 255 for index in (0, 2, 4)]
    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
    luminance = 0.2126 * linear(channels[0]) + 0.7152 * linear(channels[1]) + 0.0722 * linear(channels[2])
    contrast = 1.05 / (luminance + 0.05)
    return contrast < 4.5


def _handle_theme(components: Any, text: str) -> None:
    parts = text.split(maxsplit=1)
    value = parts[1].strip() if len(parts) > 1 else Prompt.ask("Accent color")
    # Reuse Settings validation without replacing other settings.
    validated = Settings(GOAL_AGENT_ACCENT_COLOR=value).accent_color
    if _contrast_warning(validated):
        console.print("[yellow]Warning: this color may have poor contrast on white.[/yellow]")
        if not Confirm.ask("Use it anyway?", default=False):
            return
    preferences = components.preferences.load()
    preferences.accent_color = validated
    components.preferences.save(preferences)
    state = components.projection.load()
    state.stale = True
    components.projection.save(state)
    console.print(f"Accent color set to {validated}. Document sync is pending.")


def _handle_export(components: Any, text: str) -> None:
    parts = text.split(maxsplit=1)
    destination = Path(parts[1]) if len(parts) > 1 else Path.cwd() / "goal-agent-export.json"
    archive = components.portability.export(destination.resolve())
    console.print(
        f"Exported {len(archive.goal_store.goals)} goals and {len(archive.memories)} memories "
        f"to [link={destination.resolve().as_uri()}]{destination.resolve()}[/link]."
    )


def _handle_import(components: Any, text: str) -> None:
    parts = text.split(maxsplit=1)
    source = Path(parts[1]) if len(parts) > 1 else Path(Prompt.ask("Archive path"))
    archive = components.portability.load(source.resolve())
    mode = Prompt.ask("Import mode", choices=["merge", "replace"], default="merge")
    preview = components.portability.preview(archive, mode)
    console.print(
        Panel(
            f"Additions: {len(preview.additions)}\n"
            f"Updates unchanged: {len(preview.updates)}\n"
            f"Conflicts: {len(preview.conflicts)}\n"
            f"Removals: {len(preview.removals)}\n"
            f"Memories: {preview.memory_count}",
            title="Import preview",
        )
    )
    if not Confirm.ask("Apply this import?", default=False):
        console.print("Import cancelled.")
        return
    overwrite = not preview.conflicts or Confirm.ask(
        "Overwrite current goals for all listed conflicts?", default=False
    )
    revision = components.portability.apply(
        archive,
        mode=mode,
        overwrite_conflicts=overwrite,
    )
    components.sync.mark_stale(revision)
    console.print(f"Import saved as revision {revision}. Word dashboard sync is pending.")


def _sync(components: Any) -> None:
    with console.status("Writing Word dashboard…"):
        state = components.sync.sync()
    if not state.document_path:
        raise RuntimeError("Word synchronization completed without a document path")
    path = Path(state.document_path)
    console.print(f"Synchronized [link={path.as_uri()}]{path}[/link]")


def _safe_flush_traces() -> None:
    try:
        from langchain_core.tracers.langchain import wait_for_all_tracers

        wait_for_all_tracers()
    except Exception:
        pass


@app.callback(invoke_without_command=True)
def run(
    ctx: typer.Context,
    data_dir: Annotated[
        Path | None,
        typer.Option(help="Override the private application-data directory."),
    ] = None,
) -> None:
    """Start the interactive goal assistant."""

    if ctx.invoked_subcommand is not None:
        return
    settings = Settings(**({"GOAL_AGENT_DATA_DIR": data_dir} if data_dir else {}))
    components = build_components(settings)
    gemini_key_configured = settings.gemini_api_key is not None
    if components.model is not None:
        try:
            with console.status("Validating Gemini configuration…"):
                validate_model(components.model)
        except Exception as exc:
            console.print(f"[yellow]{friendly_external_error(exc)}[/yellow]")
            console.print(f"[dim]Technical reference: {external_error_reference(exc)}[/dim]")
            console.print("[yellow]Continuing in offline mode.[/yellow]")
            components.model = None
            components.memory_service.model = None
    state = components.projection.load()
    resume = False
    if not state.last_session_clean_exit and state.active_session_id:
        resume = Confirm.ask(
            f"Resume interrupted session {str(state.active_session_id)[:8]}? "
            f"Last committed goal revision: {state.last_committed_revision}",
            default=True,
        )
    session_id = state.active_session_id if resume and state.active_session_id else uuid4()
    started_at = state.active_session_started_at if resume and state.active_session_started_at else utc_now()
    state.active_session_id = session_id
    state.active_session_started_at = started_at
    state.last_session_clean_exit = False
    state.last_committed_revision = components.goals.repository.load().revision
    components.projection.save(state)

    console.print(Panel("[bold]Goal Agent[/bold]\nType /help for commands.", border_style="blue"))
    if components.model is None and not gemini_key_configured:
        console.print(
            "[yellow]GEMINI_API_KEY is not set. Offline commands remain available; "
            "conversation features require Gemini.[/yellow]"
        )

    graph = None
    checkpointer_context = None
    if components.model is not None:
        from langgraph.checkpoint.sqlite import SqliteSaver

        checkpointer_context = SqliteSaver.from_conn_string(str(settings.checkpoint_path))
        checkpointer = checkpointer_context.__enter__()
        graph = build_agent_graph(components, checkpointer)

    all_messages: list[Any] = []
    memory_context = components.memory_service.context_message()
    first_turn = True
    try:
        while True:
            try:
                text = Prompt.ask("[bold cyan]You[/bold cyan]").strip()
            except (EOFError, KeyboardInterrupt):
                text = "/exit"
            if not text:
                continue
            command = text.split(maxsplit=1)[0].lower() if text.startswith("/") else ""
            if command != "/exit":
                all_messages.append(HumanMessage(content=text))
            try:
                if command == "/exit":
                    break
                if command == "/help":
                    console.print(HELP)
                    continue
                if command == "/goals":
                    _show_goals(components)
                    continue
                if command == "/memory":
                    _handle_memory(components, text)
                    continue
                if command == "/theme":
                    _handle_theme(components, text)
                    continue
                if command == "/export":
                    _handle_export(components, text)
                    continue
                if command == "/import":
                    _handle_import(components, text)
                    continue
                if command == "/sync":
                    _sync(components)
                    continue
                if graph is None:
                    console.print(
                        "[yellow]This request needs Gemini. Set GEMINI_API_KEY and restart.[/yellow]"
                    )
                    continue
                incoming: list[Any] = [HumanMessage(content=text)]
                if first_turn and memory_context is not None:
                    incoming.insert(0, memory_context)
                first_turn = False
                result = graph.invoke(
                    {"messages": incoming},
                    {
                        "configurable": {"thread_id": str(session_id)},
                        "tags": ["goal-agent", "cli"],
                        "metadata": {"session_id": str(session_id)},
                        "run_name": "goal-agent-turn",
                    },
                )
                all_messages = list(result.get("messages", all_messages))
                response = result.get("response", "")
                if response:
                    console.print(response_panel(response))
                state = components.projection.load()
                state.last_committed_revision = components.goals.repository.load().revision
                components.projection.save(state)
            except Exception as exc:
                console.print(f"[red]Error:[/red] {friendly_external_error(exc)}")
                console.print(f"[dim]Technical reference: {external_error_reference(exc)}[/dim]")
    finally:
        summary_saved = False
        try:
            if all_messages:
                summary = components.memory_service.summarize(
                    session_id=session_id,
                    started_at=started_at,
                    messages=all_messages,
                )
                components.memories.save(summary)
                summary_saved = True
            state = components.projection.load()
            if state.stale:
                console.print("[yellow]Word dashboard synchronization is still pending.[/yellow]")
            state.last_session_clean_exit = True
            state.active_session_id = None
            state.active_session_started_at = None
            components.projection.save(state)
        finally:
            if checkpointer_context is not None:
                checkpointer_context.__exit__(None, None, None)
            _safe_flush_traces()
    console.print("Session summary saved. Goodbye." if summary_saved else "Goodbye.")

