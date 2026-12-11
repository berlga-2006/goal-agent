from __future__ import annotations

from rich.console import Console
from rich.markdown import Markdown

from goal_agent.cli import response_panel


def test_response_panel_renders_markdown_instead_of_literal_markers() -> None:
    panel = response_panel("What is your **outcome** and **motivation**?")
    assert isinstance(panel.renderable, Markdown)
    console = Console(record=True, width=100)
    console.print(panel)
    rendered = console.export_text()
    assert "**outcome**" not in rendered
    assert "outcome" in rendered

