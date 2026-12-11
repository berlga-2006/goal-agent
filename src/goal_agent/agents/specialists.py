from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

from goal_agent.agents.state import AgentState
from goal_agent.messages import message_text


PROMPTS_DIR = Path(__file__).parent / "prompts"


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.txt").read_text(encoding="utf-8")


def build_specialist_node(
    *,
    model: Any,
    prompt_name: str,
    tools: list[Any],
    max_tool_rounds: int = 4,
) -> Callable[[AgentState], dict[str, object]]:
    tool_map = {item.name: item for item in tools}
    bound = model.bind_tools(tools) if tools else model
    bound = bound.with_config(tags=[prompt_name], metadata={"specialist": prompt_name})
    prompt = load_prompt(prompt_name)

    def node(state: AgentState) -> dict[str, object]:
        working = [SystemMessage(content=prompt), *state.get("messages", [])]
        generated: list[Any] = []
        saved_revision: int | None = None
        for _ in range(max_tool_rounds + 1):
            response = bound.invoke(working)
            generated.append(response)
            working.append(response)  # Preserve Gemini thought signatures on the original message.
            tool_calls = getattr(response, "tool_calls", [])
            if not tool_calls:
                content = message_text(response)
                return {
                    "messages": generated,
                    "response": content,
                    "sync_required": saved_revision is not None,
                    "saved_revision": saved_revision,
                }
            for call in tool_calls:
                selected = tool_map.get(call["name"])
                if selected is None:
                    result: object = {"error": f"Tool {call['name']} is not allowed"}
                else:
                    try:
                        result = selected.invoke(call.get("args", {}))
                        if call["name"] == "save_goals" and isinstance(result, dict):
                            saved_revision = int(result["revision"])
                    except Exception as exc:
                        result = {"error": f"{type(exc).__name__}: {exc}"}
                message = ToolMessage(
                    content=json.dumps(result, default=str),
                    tool_call_id=call["id"],
                    name=call["name"],
                )
                generated.append(message)
                working.append(message)
        failure = AIMessage(content="I could not complete that safely within the tool-call limit.")
        generated.append(failure)
        return {"messages": generated, "response": failure.content, "error": "tool_call_limit"}

    return node


def clarify_node(state: AgentState) -> dict[str, object]:
    response = state.get("response") or "Do you want to create, update, review, or sync a goal?"
    return {"messages": [AIMessage(content=response)], "response": response}

