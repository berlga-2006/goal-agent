# Architecture Decision Records

## ADR-001: Version-one product boundary

- **Status:** Accepted
- **Date:** 2026-12-07

### Context

The goal assistant needs to support goal creation, progress tracking, reflective follow-up, Word document presentation, durable memory, and LangSmith observability. The project is currently greenfield.

### Decision

Version one will be a personal, single-user terminal chat application that runs locally. It will include:

- Python 3.12 and `uv` for dependency management.
- Google Gemini as the language-model provider, accessed through LangChain.
- A LangGraph supervisor that routes one request at a time to one of four specialists: Make Goals, Tracking, Follow-Up, and Format.
- A schema-validated local JSON file as the authoritative goal store.
- Local structured conversation summaries for long-term memory.
- One canonical local Word document, atomically replaced as a presentation of the structured goal data.
- Automatic document synchronization after successful goal mutations and an explicit manual synchronization command.
- User-triggered follow-up sessions; scheduled follow-ups are deferred.
- Goal archival by default instead of destructive deletion.
- LangSmith tracing, automated tests, setup instructions, and sample configuration.

A hosted interface, multi-user identity, and automated scheduling are outside the version-one boundary.

### Consequences

- The core agent behavior can be developed and tested without operating a hosted service.
- Structured goal data remains dependable even if Word document generation fails.
- The model construction boundary must permit a future provider change without rewriting individual agents.
- Local credentials and state require clear backup and secret-handling instructions.

## ADR-002: Explicit orchestration and tool boundaries

- **Status:** Accepted
- **Date:** 2026-12-07

### Context

The user wants four specialist agents coordinated by a main agent, with different storage permissions and only three specialists communicating with the user.

### Decision

Use an explicit LangGraph supervisor and deterministic tool allowlists:

| Specialist | User-facing | `get_goals` | `save_goals` |
| --- | --- | --- | --- |
| Make Goals | Yes | Yes | Yes |
| Tracking | Yes | Yes | Yes |
| Follow-Up | Yes | Yes | No |
| Format | No | Yes | No |

The supervisor routes a turn to one specialist. The Format specialist runs silently after a successful goal mutation or an explicit sync request.

### Consequences

- Authorization is enforced in code rather than left to prompt compliance.
- Formatting cannot mutate the authoritative goal store.
- Follow-up reflection cannot silently change goals; any requested change must be handed to a mutation-capable specialist.

## ADR-003: Durable state and historical integrity

- **Status:** Accepted
- **Date:** 2026-12-07

### Decision

Goals will be strongly typed, schema-validated records rather than free-form text. Creating a goal requires a compact preview and explicit confirmation. Specificity, measurable criteria, and a target date are required; achievability and relevance concerns produce overridable warnings.

Progress and meaningful goal edits append timestamped history instead of erasing earlier state. Recent changes support explicit undo. Saves use validation, atomic replacement, and rotating backups.

Each CLI launch creates a conversation session. On exit, the application stores a structured summary and later retrieves stable preferences, the five most recent summaries, and older summaries related to goals in the current conversation. Users can inspect, correct, and delete summaries.

Timestamps are stored in UTC and displayed in the configured user timezone, initially `America/Denver`.

### Consequences

- The exact goal, revision, progress-event, and memory schemas must be settled before implementation.
- Historical reflection does not depend on mutable prose or the current document rendering.
- Interrupted writes should not corrupt the only copy of the user's data.

## ADR-004: Gemini and LangSmith data handling

- **Status:** Accepted
- **Date:** 2026-12-07

### Decision

The application will use Google Gemini through `langchain-google-genai`. `GEMINI_MODEL` is configuration rather than a model ID embedded in individual agents. Startup validates model availability and reports quota or configuration problems clearly.

The prototype may use Gemini's free tier, accompanied by a warning not to submit highly sensitive information because free-tier data may be used by Google to improve its products.

Development LangSmith traces may contain prompts, goal content, responses, routing decisions, and tool calls. API keys, OAuth tokens, and credential files must never be traced. Tracing remains configuration-controlled.

### Consequences

- Personal goal content can leave the local machine through both Gemini requests and LangSmith traces.
- Secrets require centralized configuration and redaction boundaries.
- Changing Gemini models does not require changes to agent definitions.

## ADR-005: Google Docs is a resilient projection

- **Status:** Superseded by ADR-011
- **Date:** 2026-12-07

### Decision

Use Google's Desktop OAuth flow and the narrow `drive.file` scope. Store refresh credentials locally as secrets. Use the Drive API to create a dedicated `Goal Agent` folder and maintain one canonical document within it.

After a successful goal mutation, save the authoritative JSON state first and then synchronize the document. Synchronization regenerates the document body from the complete goal store. Gemini may create a validated presentation plan, but deterministic Python code performs Docs API index calculations and styling.

If synchronization fails, retain the successful JSON change, mark the projection stale, warn the user, and retry on the next launch or explicit sync request.

### Consequences

- Google availability never controls whether a local goal update is durable.
- The formatter cannot mutate goal data.
- Full regeneration provides predictable styling but requires an explicit policy for user edits made directly in the Google Doc.

## ADR-006: Goal domain and local product behavior

- **Status:** Accepted
- **Date:** 2026-12-07

### Decision

Each goal has a permanent internal ID, title, outcome statement, motivation, one typed primary success metric, target date, lifecycle status, optional tags and milestones, timestamps, append-only progress and revision history, and separate archival metadata. Supported lifecycle statuses are `active`, `paused`, `completed`, and `abandoned`.

Version one supports recurring goals with a recurrence period and target count per period. It supports milestones but excludes arbitrary dependencies and deeply nested subgoals.

Personal application state lives outside the source repository in a private operating-system application-data directory. Five valid rotating backups are retained. Validated import and export operations provide portability; replacement requires confirmation.

The conversational CLI also provides `/goals`, `/add`, `/update`, `/review`, `/sync`, `/undo`, `/memory`, `/help`, and `/exit`. Word synchronization is local and requires no external authorization.

Default automated tests keep Gemini and LangSmith checks separate and explicit. Word generation is tested locally by reopening the generated DOCX.

### Consequences

- Metric and recurrence semantics must be defined precisely enough for deterministic progress calculations.
- Goal selection can expose friendly titles while retaining stable identifiers internally.
- Personal state and credentials cannot be accidentally committed with the source repository.
- The generated document body is application-owned and may overwrite direct edits.

## ADR-007: Progress, recurrence, and dashboard semantics

- **Status:** Accepted
- **Date:** 2026-12-07

### Decision

Success metrics are numeric, binary, or milestone-based. Numeric measurements include a unit and direction. Progress accepts absolute values, relative changes, milestone completion, and note-only observations; all become immutable events.

Passing a deadline marks an unfinished goal overdue without changing its lifecycle status. Reaching a success threshold prompts for completion confirmation. Recurring goals support daily, weekly, monthly, and custom-day periods in the user's timezone. Closed periods remain historical; a successful period does not complete the overall goal. Streak calculations are deferred.

Milestones have stable identity, a title, an optional target date, completion state, and completion timestamp. Tags are optional and normalized. Ambiguous titles require goal selection. Meaningful revisions retain a concise reason. Direct undo is limited to the latest eligible current-session mutation.

The canonical document contains an overview, active goals grouped by tag, detailed goal sections, recurring and paused sections, and recently completed goals. Archived goals are represented only by a count. The default theme uses a restrained blue accent, clear hierarchy, compact tables, status labels, and readable text progress bars; the accent color is configurable.

The Format agent caches a validated layout plan. Routine updates reuse it; substantial structure changes or explicit redesign requests may invoke Gemini again.

Memory retrieval uses goal IDs, tags, dates, and keywords rather than a vector database. Stable preferences require explicit user statement or confirmation.

### Consequences

- Progress calculations can be deterministic and testable across measurement types.
- Recurrence history remains suitable for later streak or trend features.
- Routine document updates use less model quota and retain visual consistency.
- The exact tool contracts and persistence file layout must enforce these invariants.

## ADR-008: Validated tools and runtime boundaries

- **Status:** Accepted
- **Date:** 2026-12-07

### Decision

Persisted data uses versioned Pydantic schemas with explicit migrations. Internal entities use UUIDs, and measured values use decimal arithmetic.

`get_goals` accepts optional status, tag, ID, and archive filters. It returns validated structured goals plus the current store revision; its default view is all non-archived goals in predictable order.

`save_goals` accepts the complete proposed collection, the store revision on which it was based, and a mutation reason. It validates all invariants, rejects stale revisions, writes and validates a temporary file, atomically replaces `goals.json`, and returns the new revision. Word synchronization occurs after this local commit, outside the tool.

Tool permissions are enforced in node construction. Model-generated text cannot directly change goals, memories, or documents. All side effects pass through validated application services.

Personal state is separated into `goals.json`, `preferences.json`, `app-state.json`, `sessions/`, `backups/`, and the generated `.docx`. A local SQLite LangGraph checkpointer supports active-session recovery without becoming the authoritative goal store.

The CLI uses Typer and Rich. Slash commands route deterministically; natural language uses a Gemini structured-output router with confidence and clarification behavior. Invalid structured output receives one validation-informed retry and then a recoverable error.

Prompts are version-controlled and tested. LangSmith traces are grouped by configurable environment and tagged with session, specialist, route, and relevant goal IDs.

### Consequences

- Stale conversations cannot silently overwrite newer goal state.
- A crash during persistence should leave either the old complete file or the new complete file, never a partial document.
- Word file errors occur after a durable local mutation and can be retried safely.
- Tests can replace model and integration services while exercising the same validation boundaries.

## ADR-009: Recovery, deletion, and degraded operation

- **Status:** Accepted
- **Date:** 2026-12-07

### Decision

New-goal creation detects likely duplicates and offers an update path without forbidding intentional similarity. Completion and archival remain separate. Completed goals stay on the dashboard for a configurable period, initially 30 days.

An explicit purge permanently removes a goal and its associated progress and revision records only after title confirmation. Related conversation summaries are identified separately so the user can choose whether their references are also removed.

Progress may exceed its target; the actual value is preserved while visual bars cap at 100 percent. Older mistakes are corrected with append-only reversal or superseding events.

Import supports validated replacement and merge previews. Additions, updates, conflicts, and removals require explicit resolution or confirmation.

When external services are unavailable, deterministic local commands continue when they do not require model reasoning. Quota errors receive clear guidance rather than blind retries. A crash offers checkpoint recovery and reports whether the last mutation committed. A stale document projection warns but never blocks exit.

Gemini and LangSmith keys come from environment variables or an uncommitted `.env` file. Local diagnostic logs exclude goal content, reflection content, prompts, and secrets by default.

The package is named `goal-agent` and launches with `uv run goal-agent`.

### Acceptance criteria

A fresh installation must be able to:

1. Configure Gemini and LangSmith.
2. Create and confirm a measurable SMART goal.
3. Record and correct progress.
4. Conduct a reflective review.
5. Restart and recall a prior session summary.
6. Create and update the styled Word dashboard.
7. Recover cleanly from simulated Gemini and Word file failures.
8. Expose the routed interaction in LangSmith.

## ADR-010: ChatGPT uses a private MCP tool boundary

- **Status:** Accepted
- **Date:** 2026-12-09

### Decision

Add a second interface that exposes goal operations through a localhost-only MCP
server. In this interface, ChatGPT is the single conversational coordinator. The
MCP server provides focused tools for listing goals, creating goals, updating
goals, recording progress, reading review context, saving confirmed reflection
summaries, and synchronizing the Word dashboard.

The MCP path does not invoke Gemini or the LangGraph supervisor and specialists.
It reuses the same validated repositories and application services as the CLI.
Every mutation requires an explicit `confirmed` input, and document synchronization
remains a separate user-confirmed action. MCP tool executions are traceable in
LangSmith when tracing is enabled, but ChatGPT's internal model execution is not.

The server binds only to a loopback address. Personal use from ChatGPT should use
OpenAI Secure MCP Tunnel. A public deployment would require HTTPS and proper OAuth
and is outside the local prototype.

### Consequences

- ChatGPT conversations avoid Gemini free-tier latency and quota limits.
- The original Gemini CLI remains available and continues to use the specialist
  graph.
- ChatGPT can reuse the same goals, memory, and Word dashboard without becoming
  the authoritative data store.
- Abruptly closing a chat cannot trigger a guaranteed final memory write; the user
  must confirm a summary while the conversation is active.
- Secure MCP Tunnel requires separate OpenAI Platform tunnel credentials even when
  the user already has a ChatGPT subscription.

## ADR-011: The dashboard is a local Word document

- **Status:** Accepted
- **Date:** 2026-12-11

### Decision

Replace Google Docs and Drive synchronization with one local `.docx` dashboard. The
default file is `My Goals Dashboard.docx` inside the private application-data
directory; `GOAL_AGENT_WORD_DOCUMENT_PATH` may override that location.

Synchronization renders the complete validated goal store into native Word headings,
paragraphs, lists, an overview table, restrained accent styling, and a page-numbered
footer. The application writes a same-directory temporary DOCX, reopens it to validate
the package, and atomically replaces the canonical dashboard only after validation.
Existing Google projection identifiers remain readable for migration and are cleared
after the first successful Word sync. No Google Cloud project, OAuth client, Drive API,
or Docs API is used.

### Consequences

- Goal and dashboard data can remain entirely local except when Gemini or LangSmith is
  enabled for their separate purposes.
- A user can open the dashboard directly in Microsoft Word or another DOCX-compatible
  application.
- If Word holds the file open on Windows, synchronization may fail until the document is
  closed; the goal mutation remains durable and the projection stays marked stale.
- Direct edits to the generated dashboard can be overwritten by the next full sync.



