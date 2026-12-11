# Goal Agent

A local, single-user goal assistant built with LangChain/LangGraph, Google Gemini,
LangSmith, and `python-docx`. A supervisor coordinates four specialists:

- **Make Goals** turns intentions into confirmed SMART goals.
- **Tracking** records concise, auditable progress updates.
- **Follow-Up** conducts read-only accountability reviews.
- **Format** maintains a styled `My Goals Dashboard.docx` Word document.

The authoritative goal store is local JSON. The Word dashboard is a rebuildable local
projection, so document-generation problems never lose a goal update.

## Quick start

1. Install Python 3.12 and [`uv`](https://docs.astral.sh/uv/).
2. Copy `.env.example` to `.env` and add a Gemini API key.
3. Install the project:

   ```powershell
   uv sync --dev
   ```

4. Run it:

   ```powershell
   uv run goal-agent
   ```

5. Run deterministic tests:

   ```powershell
   uv run pytest
   ```

`/sync` writes the Word dashboard to the private application-data directory. No Google
Cloud project, OAuth consent, or Drive API is required.

Set `GOAL_AGENT_WORD_DOCUMENT_PATH` to either a destination folder or an explicit `.docx`
filename. An extensionless value is treated as a folder.

Detailed account and API configuration is in [docs/setup.md](docs/setup.md).

## Run inside ChatGPT

The project also includes a localhost-only MCP server that lets ChatGPT act as the
single conversational coordinator. This path avoids Gemini calls while preserving
the local goal store, long-term memory, Word dashboard sync, write confirmations, and
LangSmith tool traces.

```powershell
uv run goal-agent-mcp
```

Connect `http://127.0.0.1:8787/mcp` through OpenAI Secure MCP Tunnel. See the
[ChatGPT plugin guide](docs/chatgpt-plugin.md) for tunnel requirements, setup,
testing, and limitations.

## Commands

`/goals`, `/add`, `/update`, `/review`, `/sync`, `/undo`, `/memory`, `/export`,
`/import`, `/theme`, `/help`, and `/exit` are supported alongside normal conversation.

## Privacy

Gemini free-tier requests and enabled LangSmith traces may contain personal goal text.
Do not enter highly sensitive information unless your selected service tiers and trace
settings meet your privacy needs. Keys and generated local documents are excluded from
logs and traces by the application.

See [architecture decisions](docs/architecture-decisions.md), the
[domain model](docs/domain-model.md), and the [glossary](docs/glossary.md) for the full
design.

