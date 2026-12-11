from __future__ import annotations

from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from platformdirs import user_data_path
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed application settings.

    Field aliases intentionally match the documented environment variables so secrets
    never need to be copied into application state.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    gemini_api_key: SecretStr | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_MODEL")

    langsmith_tracing: bool = Field(default=True, alias="LANGSMITH_TRACING")
    langsmith_api_key: SecretStr | None = Field(default=None, alias="LANGSMITH_API_KEY")
    langsmith_agent_id: str | None = Field(default=None, alias="LANGSMITH_AGENT_ID")
    langsmith_agent_environment: str = Field(
        default="development", alias="LANGSMITH_AGENT_ENVIRONMENT"
    )
    langsmith_project: str = Field(default="goal-agent", alias="LANGSMITH_PROJECT")
    langsmith_workspace_id: str | None = Field(default=None, alias="LANGSMITH_WORKSPACE_ID")
    langsmith_endpoint: str | None = Field(default=None, alias="LANGSMITH_ENDPOINT")

    timezone: str = Field(default="America/Denver", alias="GOAL_AGENT_TIMEZONE")
    data_dir: Path = Field(
        default_factory=lambda: user_data_path("goal-agent", "goal-agent"),
        alias="GOAL_AGENT_DATA_DIR",
    )
    document_title: str = Field(
        default="My Goals Dashboard", alias="GOAL_AGENT_DOCUMENT_TITLE"
    )
    word_document_path: Path | None = Field(
        default=None, alias="GOAL_AGENT_WORD_DOCUMENT_PATH"
    )
    accent_color: str = Field(default="#3B6EA8", alias="GOAL_AGENT_ACCENT_COLOR")
    recent_completed_days: int = Field(default=30, alias="GOAL_AGENT_RECENT_COMPLETED_DAYS")
    backup_count: int = 5
    mcp_host: str = Field(default="127.0.0.1", alias="GOAL_AGENT_MCP_HOST")
    mcp_port: int = Field(default=8787, alias="GOAL_AGENT_MCP_PORT", ge=1024, le=65535)

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {value}") from exc
        return value

    @field_validator("accent_color")
    @classmethod
    def valid_accent(cls, value: str) -> str:
        named = {"blue", "green", "purple", "teal", "orange", "red", "gray"}
        lowered = value.lower()
        if lowered in named:
            return lowered
        if len(value) == 7 and value.startswith("#"):
            try:
                int(value[1:], 16)
            except ValueError as exc:
                raise ValueError("Accent must be a named color or #RRGGBB") from exc
            return value.upper()
        raise ValueError("Accent must be a named color or #RRGGBB")

    @field_validator("mcp_host")
    @classmethod
    def localhost_mcp_only(cls, value: str) -> str:
        if value not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError(
                "The personal MCP server must bind to localhost. Use Secure MCP Tunnel; "
                "public deployment requires OAuth and a separate hardened configuration."
            )
        return value

    @property
    def goals_path(self) -> Path:
        return self.data_dir / "goals.json"

    @property
    def sessions_dir(self) -> Path:
        return self.data_dir / "sessions"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def app_state_path(self) -> Path:
        return self.data_dir / "app-state.json"

    @property
    def preferences_path(self) -> Path:
        return self.data_dir / "preferences.json"

    @property
    def checkpoint_path(self) -> Path:
        return self.data_dir / "checkpoints.sqlite"

    @property
    def dashboard_path(self) -> Path:
        filename = self._dashboard_filename()
        if self.word_document_path is not None:
            path = self.word_document_path
            if not path.is_absolute():
                path = self.data_dir / path
            if path.suffix == "" or (path.exists() and path.is_dir()):
                return path / filename
            return path if path.suffix.lower() == ".docx" else path.with_suffix(".docx")

        return self.data_dir / filename

    def _dashboard_filename(self) -> str:
        invalid = '<>:"/\\|?*'
        filename = "".join(
            "_" if character in invalid else character for character in self.document_title
        ).strip(" .")
        return f"{filename or 'My Goals Dashboard'}.docx"

    def ensure_directories(self) -> None:
        for path in (
            self.data_dir,
            self.sessions_dir,
            self.backups_dir,
            self.dashboard_path.parent,
        ):
            path.mkdir(parents=True, exist_ok=True)

