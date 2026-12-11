# Goal Agent Domain Model

This document records accepted domain concepts. Fields marked **open** require a later interview decision.

## Aggregate: Goal

A Goal is the authoritative unit of planning, tracking, reflection, and document presentation.

| Field group | Accepted contents |
| --- | --- |
| Identity | Permanent internal ID and short title |
| Definition | Detailed outcome statement and user motivation |
| Measurement | One typed primary metric with starting value, target, unit, and direction |
| Time | Target date; optional recurrence period and target count |
| Lifecycle | `active`, `paused`, `completed`, or `abandoned`; archival is separate |
| Organization | Optional tags and milestones; no arbitrary dependency graph |
| Audit | Created/modified timestamps, progress history, and revision history |
| Archive | Separate archival metadata so archival does not erase completion or abandonment semantics |

## Entities and value objects

### SuccessMetric

Defines how success is measured. Supported categories are:

- Numeric: a starting value, target value, unit, and increase/decrease direction.
- Binary: incomplete or complete.
- Milestone-based: completion across the goal's defined milestones.

Durations, percentages, currency, distance, and counts are numeric values with different units.

### Milestone

A lightweight checkpoint with a stable ID, title, optional target date, completion state, and completion timestamp.

### ProgressEvent

An immutable, timestamped observation or update. Event variants are absolute numeric values, relative numeric changes, milestone completion, and note-only observations. Undo creates an auditable reversal rather than silently deleting history and is directly available only for the latest eligible current-session mutation.

### GoalRevision

An immutable record of a meaningful change to the goal definition, including when it changed, the before/after values, and a concise user-correctable reason.

### Recurrence

Defines a daily, weekly, monthly, or custom-day measurement period and target count. Period boundaries use the user's timezone. Closed periods are immutable history, and a new period begins without erasing them. Period success does not complete the overall goal. Streaks are outside version one.

### ConversationSummary

Contains a session ID and date, goals discussed, decisions, commitments, reported progress, obstacles, lessons, requested follow-ups, stable preferences, and a concise narrative. Raw transcripts are not retained by default.

### DocumentProjectionState

Stores the canonical Word document path, last successful synchronization metadata, and whether the projection is stale. Legacy Google identifiers remain readable only so an existing app-state file can migrate safely.

### PresentationPreferences

Stores document presentation settings. The default accent is restrained blue; the user may configure a named or hexadecimal color. Input is validated and poor contrast produces a readability warning.

## Lifecycle clarifications

- Reaching a target suggests completion but never silently changes lifecycle state.
- Passing a deadline marks a goal overdue without changing its `active` status.
- Completion and archival are independent concepts.
- Completed goals remain in the recent dashboard section for 30 days by default; this display window is configurable and does not automatically archive them.
- Purge is destructive, requires title confirmation, and removes the goal with its progress and revision records. Memory references require a separate user choice.
- Numeric progress retains actual values beyond the target even though visual progress bars cap at 100 percent.
- Corrections append reversal or superseding events instead of rewriting history.

## Import model

Validated import supports replacement and merge. A preview classifies additions, updates, conflicts, and removals. Conflicts are never resolved silently, and no replacement occurs before confirmation.

## Ownership and permissions

| Operation | Owner |
| --- | --- |
| Define and save a goal | Make Goals agent through validated tools |
| Append progress | Tracking agent through validated tools |
| Conduct reflection | Follow-Up agent, read-only |
| Plan document presentation | Format agent, read-only |
| Build and atomically replace the Word dashboard | Deterministic application service |
| Route intent and handoffs | Supervisor |

## Storage boundaries

- Personal goals, summaries, backups, sync state, and the generated Word dashboard live in a private OS application-data directory.
- Source code contains schemas, prompts, examples, and tests but no personal state or credentials.
- The Word file titled `My Goals Dashboard.docx` by default is a rebuildable projection, not an authoritative database.
- Import validates data and requires confirmation before replacement; export provides user-owned portability.

## Goal-store envelope

The authoritative `goals.json` is a versioned envelope containing:

- A schema version used by explicit migrations.
- A monotonically advancing store revision used for optimistic concurrency.
- The complete validated goal collection.
- Store-level creation and modification timestamps.

Internal identifiers are UUIDs. Numeric measurements use decimal values.

## Agent tool contracts

### `get_goals`

Read-only access to validated goal data. Optional filters select statuses, tags, goal IDs, and whether archived goals are included. With no filters it returns all non-archived goals in predictable order together with the current store revision.

The Make Goals and Tracking agents can call it before proposing a mutation. The Follow-Up and Format agents use it without receiving write authority.

### `save_goals`

Accepts the complete proposed goal collection, the revision returned by `get_goals`, and a concise mutation reason. It validates domain invariants and rejects a stale base revision. A successful operation writes and validates a temporary file, atomically replaces `goals.json`, and returns the new revision.

Only the Make Goals and Tracking agents receive this tool. Document synchronization is an application transition after a successful save, not a hidden side effect inside the tool.

## Interaction contracts

- Make Goals asks at most three focused questions per turn and requests confirmation on a final SMART goal card.
- Tracking normally returns one compact confirmation with the goal, recorded change, resulting progress, and next target.
- Follow-Up prioritizes overdue, due-soon, and inactive goals, then asks what happened, what helped or blocked progress, what was learned, and the next concrete action.
- One user-facing specialist handles a turn; the silent Format agent may follow a successful mutation.
