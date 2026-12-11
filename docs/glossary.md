# Domain Glossary

This glossary is provisional and will be refined as the design interview settles the domain model.

| Term | Working definition |
| --- | --- |
| Goal | A durable, user-owned desired outcome with measurable success criteria and sufficient SMART detail. |
| SMART | A goal-quality framework: specific, measurable, achievable, relevant, and time-bound. |
| Goal store | The schema-validated local JSON file that is authoritative for goal state. |
| Goal status | A controlled lifecycle value; the exact values remain an open design decision. |
| Progress update | An append-only, timestamped record describing movement toward a goal. Its exact schema remains open. |
| Goal revision | A historical record of a meaningful edit to a goal's definition. |
| Undo | An explicit request that reverses the most recent eligible mutation without silently deleting its audit history. |
| Correction | An append-only event that reverses or supersedes an older erroneous progress event while preserving the audit trail. |
| Archive | A reversible lifecycle transition that removes a goal from the active view while preserving its history. |
| Purge | A confirmed destructive operation that permanently removes a goal and its associated progress and revision records. |
| Follow-up | A user-facing reflective review that asks about outcomes, obstacles, learning, and next steps. |
| Conversation summary | A concise, structured memory record saved after a completed session and reviewed when a later session begins. |
| Stable preference | A user-approved setting or communication preference intended to apply across sessions. |
| Supervisor | The main LangGraph component that interprets intent and routes a turn to one specialist. |
| Specialist | One of the Make Goals, Tracking, Follow-Up, or Format agents. |
| Make Goals agent | The user-facing specialist that turns an intention into a measurable SMART goal and can read and save goals. |
| Tracking agent | The user-facing specialist optimized for fast progress updates and able to read and save goals. |
| Follow-Up agent | The user-facing, read-only specialist that conducts accountability and reflection conversations. |
| Format agent | The non-user-facing, read-only specialist that renders authoritative goal data into the canonical Word dashboard. |
| Canonical Word dashboard | The single local `.docx` file atomically replaced as the human-friendly projection of the goal store. |
| Document sync | Rendering the latest goal-store state into the canonical Word dashboard. |
| Stale projection | A Word dashboard that has not yet incorporated the latest authoritative local goal state. |
| Store revision | A monotonically advancing value used to detect and reject stale attempts to overwrite newer goal data. |
| Presentation plan | Validated structured output from the Format agent describing document organization and emphasis; deterministic code converts it into native Word structure and styles. |
| LangSmith trace | An observability record for agent runs, model calls, tool calls, routing, latency, and failures. |
| MCP server | The localhost-only tool interface that lets ChatGPT read and update Goal Agent data through validated operations. |
| ChatGPT coordinator | ChatGPT acting as the single user-facing goal assistant instead of routing turns through the Gemini specialist graph. |
| Secure MCP Tunnel | OpenAI's outbound connection for making a private local MCP server available to an authorized ChatGPT workspace without opening a public inbound port. |

