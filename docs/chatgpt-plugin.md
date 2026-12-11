# Run Goal Agent inside ChatGPT

The ChatGPT version keeps the existing goal files, long-term memory, Word dashboard
sync, and LangSmith project. ChatGPT becomes the one conversational coordinator,
so the Gemini model and the four LangGraph subagents are not invoked for plugin
conversations. The original Gemini CLI remains available.

## What changed

The project now includes a private MCP server with seven focused tools:

| Tool | Purpose | Writes data? |
| --- | --- | --- |
| `list_goals` | Read current goals and their IDs | No |
| `create_goal` | Save a confirmed, measurable SMART goal | Yes |
| `update_goal` | Revise, pause, complete, or archive a goal | Yes |
| `record_progress` | Record a value, delta, milestone, or note | Yes |
| `get_review_context` | Read due, overdue, inactive goals and recent memory | No |
| `save_reflection` | Save a confirmed conversation/accountability summary | Yes |
| `sync_goal_document` | Rebuild the local Word goals dashboard | Local Word file |

Every write tool requires `confirmed=true`. ChatGPT is instructed to show the
proposed change and get an explicit yes before it sends that value. Word dashboard
sync is also explicit; ordinary goal updates remain local and mark the document
as needing a sync.

At the beginning of a goal-management chat, ChatGPT is instructed to load recent
review context. When a conversation is ending, it should offer a short summary
and save it only after confirmation. An MCP server cannot independently detect
that a ChatGPT conversation was closed, so a final summary cannot be guaranteed
if the chat ends abruptly.

## 1. Start the private MCP server

From the project directory:

```powershell
uv sync --dev --python 3.12 --system-certs
uv run goal-agent-mcp
```

The server listens at:

```text
http://127.0.0.1:8787/mcp
```

Keep that terminal open while using the plugin. The host is intentionally limited
to localhost. You can change the port with `GOAL_AGENT_MCP_PORT` in `.env`.

The MCP path does not require `GEMINI_API_KEY`. The key is still required when you
run the original `uv run goal-agent` CLI.

## 2. Connect localhost to ChatGPT

Use OpenAI Secure MCP Tunnel so the goal server is not exposed to the public
internet. This requires:

- Access to custom MCP plugins in your ChatGPT workspace.
- An OpenAI Platform organization with tunnel permissions.
- A `tunnel_id` and a runtime API key for `tunnel-client`.

This runtime key is an OpenAI Platform credential. A ChatGPT subscription and a
Gemini API key do not automatically provide it. If your account cannot create a
tunnel/runtime key, the local plugin cannot yet be connected this way.

Follow the current [Secure MCP Tunnel guide](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels):

1. Create a tunnel in OpenAI Platform tunnel settings and associate it with the
   ChatGPT workspace where the plugin will be used.
2. Install the supported `tunnel-client` release.
3. Run `tunnel-client help quickstart` and create a profile whose local HTTP MCP
   target is `http://127.0.0.1:8787/mcp`.
4. Check it with `tunnel-client doctor --profile <profile> --explain`.
5. Start `tunnel-client` with that profile and keep it running beside the Goal
   Agent MCP server.

Do not paste the runtime API key into ChatGPT, source code, screenshots, or this
repository. Supply it locally using the tunnel client's supported secure input or
environment configuration.

## 3. Add the plugin in ChatGPT

Following OpenAI's [custom MCP server instructions](https://developers.openai.com/api/docs/guides/custom-mcp-server):

1. Open ChatGPT on the web and go to **Plugins**.
2. Select **+**, then **Add custom MCP server**.
3. Name it `Goal Agent`.
4. Under **Connection**, select **Tunnel**, then choose the tunnel or enter its
   `tunnel_id`.
5. Review the risk warning and select **Create as a plugin**.
6. Install the plugin, open a new **Work** chat, type `@`, and select **Goal Agent**.

After changing tool names, descriptions, or schemas, refresh the plugin from its
details page so ChatGPT discovers the new metadata.

## 4. Test it safely

Try these in order:

1. `Show me my current goals.`
2. `Help me create a measurable goal to do 15 pushups every day.`
3. Confirm that ChatGPT previews the full goal and asks before saving it.
4. `Record that I completed 15 pushups today.`
5. `Give me an accountability review.`
6. `Sync my goals document.`
7. End with `Summarize this conversation for memory`, inspect the summary, and
   confirm it.

Also test a request that should not call a tool, such as `Explain what a SMART
goal is`, and reject one proposed write to confirm nothing changes.

## LangSmith and Gemini behavior

When `LANGSMITH_TRACING=true`, the MCP server records its tool executions in the
configured LangSmith project. This lets you inspect which goal tool ran, its
inputs, and its result. Personal goal text may therefore appear in LangSmith.

ChatGPT's own hidden reasoning and model calls do not run through LangChain and
cannot be traced by this project. Gemini is not called by the ChatGPT plugin, so
plugin response speed is no longer tied to the Gemini free tier. Word synchronization
is a local file operation and does not call Google APIs.

## Troubleshooting

- **ChatGPT cannot find the tunnel:** verify that it is associated with the target
  ChatGPT workspace and that your account has Tunnels Read + Use.
- **Tools do not appear:** keep both local processes running, rerun `tunnel-client
  doctor`, then refresh the plugin connection.
- **Port already in use:** set `GOAL_AGENT_MCP_PORT` to another localhost port and
  update the tunnel profile to match.
- **Word sync says the file is in use:** close the dashboard in Word, then sync again.
- **Gemini key error:** run `goal-agent-mcp`, not `goal-agent`; only the CLI needs
  Gemini.
- **LangSmith has no MCP traces:** check `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`,
  `LANGSMITH_PROJECT`, and the optional workspace ID in `.env`, then restart the
  MCP server.

For a public deployment instead of a private tunnel, use a stable HTTPS `/mcp`
endpoint with proper OAuth. Do not expose this localhost-only, single-user server
through an unauthenticated public forwarding URL.
