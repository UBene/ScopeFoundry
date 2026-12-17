# Application Recommendations

**Status:** Partially implemented

## Decision

Recommendations guide reconciliation between Core, Project, and Application
developers. An engine discovers applicable recommendations and an Application
or Tools UI presents and resolves them.

Each record has an id, title, message, severity, scope, state, reason, blocked
features or operations, and actions. Dismissal state is persisted separately;
resolution is recomputed live.

## Recommendation types

- `blue`: informational and never blocking.
- `orange`: blocks only named features or operations.
- `red`: blocks named critical operations or unsafe features.

Project decisions are stored in `.scopefoundry/recommendations.json`.
Application decisions are stored in the Application `.scopefoundry` file.

ScopeFoundry Tools Open Project includes Anaconda to uv Porting when a Conda
environment is active and a Project marker exists. It opens the dedicated
**Port Conda to uv** page; it does not perform mutation or open Update Project.

## Flow

```mermaid
flowchart LR
    Check[Engine check] --> Record[Active recommendation]
    Record --> UI[Recommendations page]
    UI -->|Dismiss| Hidden[Dismissed state]
    UI -->|Resolve| Action[Mutating action]
    Action --> Recheck[Live recheck]
    Recheck --> Omit[Recommendation omitted]
```

## Implementation

`RecommendationEngine` is the headless core that owns checks, resolution,
registered actions, and persisted dismissal decisions. It has no Qt
dependencies.

`RecommendationApplicationAdapter` translates application services required by
the engine, including configuration, Implementation directories, Application
entry files, and Project Folder association changes.

`RecommendationsUI` is the Qt adapter used by Application Preferences and owns
Project Folder selection, conversion dialogs, severity presentation, dismissed
recommendation filtering, and resolution dialogs. `BaseMicroscopeApp` composes
the adapter and exposes only thin compatibility methods.

The compact recommendation indicator is Qt presentation owned by
`RecommendationsUI`. It is separate from the Preferences button, is shown only
for active non-dismissed recommendations, and opens the Recommendations
Preferences tab.

## Consequences

- Users see unresolved project and Application concerns before unrelated work,
  with enough context to choose the next action.
- Shared recommendation records keep application startup and Tools behavior
  aligned.
- Explicit dismissal avoids repeated interruptions, while live rechecks prevent
  stale recommendations from remaining actionable.
- Severity communicates impact without turning every informational issue into a
  blocking error.
- Applications and Tools share recommendation records and action IDs.
- Resolution never returns a persisted `resolved` state.
- The Tools Recommendations tab is first in Open Project mode.
- Mutating actions remain caller-executed and explicitly confirmed by the UI.
