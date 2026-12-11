from __future__ import annotations

import os
from pathlib import Path

from goal_agent.config import Settings
from goal_agent.runtime import configure_environment


def test_word_dashboard_path_defaults_to_private_data_directory(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        GOAL_AGENT_DATA_DIR=tmp_path,
        GOAL_AGENT_DOCUMENT_TITLE='Goals: Fall/2026',
    )
    assert settings.dashboard_path == tmp_path / "Goals_ Fall_2026.docx"


def test_extensionless_word_dashboard_path_is_treated_as_directory(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        GOAL_AGENT_DATA_DIR=tmp_path,
        GOAL_AGENT_WORD_DOCUMENT_PATH="dashboards/goals",
    )
    assert settings.dashboard_path == tmp_path / "dashboards/goals/My Goals Dashboard.docx"


def test_explicit_word_dashboard_filename_is_preserved(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        GOAL_AGENT_DATA_DIR=tmp_path,
        GOAL_AGENT_WORD_DOCUMENT_PATH="dashboards/current-goals.docx",
    )
    assert settings.dashboard_path == tmp_path / "dashboards/current-goals.docx"


def test_langsmith_uses_project_when_agent_id_is_absent(monkeypatch) -> None:
    monkeypatch.delenv("LANGSMITH_AGENT_ID", raising=False)
    monkeypatch.delenv("LANGSMITH_AGENT_ENVIRONMENT", raising=False)
    monkeypatch.delenv("LANGSMITH_PROJECT", raising=False)
    settings = Settings(
        _env_file=None,
        LANGSMITH_TRACING=False,
        LANGSMITH_AGENT_ID=None,
        LANGSMITH_PROJECT="goal-agent-test",
    )
    configure_environment(settings)
    assert os.environ["LANGSMITH_PROJECT"] == "goal-agent-test"
    assert "LANGSMITH_AGENT_ENVIRONMENT" not in os.environ


def test_langsmith_uses_agent_address_when_configured(monkeypatch) -> None:
    monkeypatch.delenv("LANGSMITH_AGENT_ID", raising=False)
    monkeypatch.delenv("LANGSMITH_AGENT_ENVIRONMENT", raising=False)
    monkeypatch.delenv("LANGSMITH_PROJECT", raising=False)
    settings = Settings(
        _env_file=None,
        LANGSMITH_TRACING=False,
        LANGSMITH_AGENT_ID="agent-123",
        LANGSMITH_AGENT_ENVIRONMENT="development",
    )
    configure_environment(settings)
    assert os.environ["LANGSMITH_AGENT_ID"] == "agent-123"
    assert os.environ["LANGSMITH_AGENT_ENVIRONMENT"] == "development"
    assert "LANGSMITH_PROJECT" not in os.environ

