# Goal Agent Setup

## 1. Install the project

Install Python 3.12 and `uv`, then run:

```powershell
uv sync --dev --python 3.12
Copy-Item .env.example .env
```

Never commit `.env`, generated goal data, or private dashboard documents.

## 2. Configure Gemini

Create a Gemini Developer API key in [Google AI Studio](https://aistudio.google.com/app/apikey)
and set it in `.env`:

```dotenv
GEMINI_API_KEY=your-key
GEMINI_MODEL=gemini-3.5-flash-lite
```

The model ID is configuration because availability and free-tier quotas change. Check your
current limits in [AI Studio](https://aistudio.google.com/usage).

## 3. Connect LangSmith

Create an API key in LangSmith and configure:

```dotenv
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=your-key
LANGSMITH_AGENT_ID=your-agent-id
LANGSMITH_AGENT_ENVIRONMENT=development
LANGSMITH_PROJECT=goal-agent
```

Add `LANGSMITH_WORKSPACE_ID` when the key can access more than one workspace, and set a
region-specific `LANGSMITH_ENDPOINT` when applicable. Runs include session and specialist
metadata. Goal content may appear in enabled traces; secrets are never intentionally added.

If `LANGSMITH_AGENT_ID` is blank, the app uses `LANGSMITH_PROJECT=goal-agent` instead of
agent-addressed tracing. Do not set an agent environment without an agent ID.

See the [LangSmith tracing guide](https://docs.langchain.com/langsmith/trace-with-langchain).

## 4. Configure the Word dashboard

No Google Cloud account or OAuth setup is required. By default, `/sync` writes
`My Goals Dashboard.docx` inside Goal Agent's private operating-system application-data
directory.

To choose a specific folder, add its absolute path to `.env`:

```dotenv
GOAL_AGENT_WORD_DOCUMENT_PATH=C:\Users\you\Documents\Goal Agent
```

An extensionless path is treated as a folder, so this example writes
`C:\Users\you\Documents\Goal Agent\My Goals Dashboard.docx`. To choose the filename too,
provide a path ending in `.docx`. A relative path is resolved inside `GOAL_AGENT_DATA_DIR`.
Close the document in Microsoft Word before synchronizing again because Word may lock an open
file on Windows.

## 5. Run and verify

```powershell
uv run pytest
uv run goal-agent
```

Use `/goals` to verify offline local operation, `/add` to create a confirmed SMART goal,
and `/sync` to create or refresh the local Word dashboard. The command prints the complete
file path after a successful write.

