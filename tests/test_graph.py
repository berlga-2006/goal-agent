from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from goal_agent.agents.graph import build_graph
from goal_agent.agents.router import build_router


class FakeStructured:
    def __init__(self, schema):
        self.schema = schema

    def invoke(self, messages):
        if "route" in self.schema.get("properties", {}):
            return {"route": "follow_up", "confidence": 0.99, "clarification": None}
        return {}

    def with_config(self, **kwargs):
        return self


class FakeModel:
    def with_structured_output(self, schema, method="json_schema"):
        return FakeStructured(schema)

    def bind_tools(self, tools):
        return self

    def with_config(self, **kwargs):
        return self

    def invoke(self, messages):
        return AIMessage(content="What happened with your selected goal?")


class ContentBlockModel(FakeModel):
    def invoke(self, messages):
        return AIMessage(
            content=[
                {
                    "type": "text",
                    "text": "What is the title and desired outcome of your new goal?",
                    "extras": {"signature": "internal-signature-must-not-render"},
                }
            ]
        )


class NamedTool:
    def __init__(self, name):
        self.name = name


class RecordingStructured(FakeStructured):
    def __init__(self, schema):
        super().__init__(schema)
        self.calls = []

    def invoke(self, messages):
        self.calls.append(messages)
        return super().invoke(messages)


class RecordingModel:
    def __init__(self):
        self.structured = None

    def with_structured_output(self, schema, method="json_schema"):
        self.structured = RecordingStructured(schema)
        return self.structured


def test_supervisor_routes_to_follow_up_specialist() -> None:
    graph = build_graph(
        model=FakeModel(),
        get_goals_tool=NamedTool("get_goals"),
        save_goals_tool=NamedTool("save_goals"),
        format_node=lambda state: {"response": "synced"},
    )
    result = graph.invoke({"messages": [HumanMessage(content="Review my goals")]})
    assert result["route"] == "follow_up"
    assert "What happened" in result["response"]


def test_specialist_renders_only_text_from_gemini_content_blocks() -> None:
    graph = build_graph(
        model=ContentBlockModel(),
        get_goals_tool=NamedTool("get_goals"),
        save_goals_tool=NamedTool("save_goals"),
        format_node=lambda state: {"response": "synced"},
    )
    result = graph.invoke({"messages": [HumanMessage(content="Review my goals")]})
    assert result["response"] == "What is the title and desired outcome of your new goal?"
    assert "signature" not in result["response"]


def test_router_sends_only_the_latest_user_message_to_gemini() -> None:
    model = RecordingModel()
    router = build_router(model)
    latest = HumanMessage(content="Review how I did this week")
    state = {
        "messages": [
            HumanMessage(content="Show my goals"),
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "get_goals", "args": {}, "id": "call-1", "type": "tool_call"}
                ],
            ),
            ToolMessage(content="[]", tool_call_id="call-1"),
            AIMessage(content="You do not have any goals yet."),
            latest,
        ]
    }

    result = router(state)

    assert result["route"] == "follow_up"
    assert model.structured is not None
    sent_messages = model.structured.calls[0]
    assert len(sent_messages) == 2
    assert isinstance(sent_messages[0], SystemMessage)
    assert sent_messages[1] is latest

