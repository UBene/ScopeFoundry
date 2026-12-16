# Application Recommendations

**Status:** Partially implemented

This ADR gives Applications and ScopeFoundry Tools a consistent way to guide
agreement between Core and Application developers through soft reconciliation:
it discovers, presents, dismisses, and helps resolve Core developer
recommendations and thereby makes feature blocking explicit.

## Context

ScopeFoundry operations need to report conditions that affect developer or user
action. Checks must be shareable by Application startup and ScopeFoundry Tools.

## Decision

Recommendations are structured records with `id`, `title`, `message`,
`severity`, `scope`, `state`, blocked feature IDs, blocked operation IDs,
actions, and `reason`. `RecommendationEngine.register_check()` and
`RecommendationEngine.register_action()` provide a lower-level public Python API
for custom checks and actions. This API is not yet exposed as a completed
Application developer integration or setup hook.

### Lifecycle

- `active`: a live check found an applicable issue.
- `dismissed`: the user chose to hide an active issue.
- `stale`: verification could not be completed.

Resolution means a successful live re-check no longer finds the issue. The
recommendation is omitted; there is no persisted or returned `resolved` state.
Applicability is recomputed, while persisted state contains dismissal decisions
only.

### Severity

- `blue`: informational and never blocking.
- `orange`: blocks only explicitly named features or operations.
- `red`: blocks only explicitly named critical operations or unsafe features.

### State storage

- Project-wide decisions: `.scopefoundry/recommendations.json`
- Application association and application decisions:
  the Application `.scopefoundry` file

Recommendation definitions remain code, not configuration.

### Built-in checks

| Check | Severity | Scope | Resolution actions |
|---|---|---|---|
| Project Folder association unresolved | orange | application | select Project Folder |
| Legacy `tools_defaults.ini` | blue | project or application | migrate or delete |
| Git unavailable | orange | project | installation guidance |
| Application launcher missing | blue | application | create launcher |
| Windows desktop shortcut missing | blue | application | create desktop shortcut |
| ScopeFoundry update available | orange | project | open ScopeFoundry update tools |
| ScopeFoundry update check failed | blue | project | dismiss |
| Anaconda to uv Porting in ScopeFoundry Tools | blue | project | open porting flow or dismiss |

Git is optional for normal Project Folder operations. GitHub publish and
Component subtree workflows require Git; publishing also requires GitHub CLI
authentication.

The Windows desktop shortcut is named after the Application's `name` (falling
back to the entry file name) and uses the ScopeFoundry logo icon.

The action inventory is `open-project-folder`, `create-project-marker`,
`select-project-folder`, `migrate-tools-config`, `delete-legacy-tools-config`,
`install-git-guidance`, `dismiss`, `restore-dismissed`, `create-app-launcher`,
`create-desktop-shortcut`, `update-scopefoundry`, and
`open-anaconda-to-uv-porting`. Automatic Git installation is outside the engine.
The `update-scopefoundry` action opens ScopeFoundry Tools on the update-project
page; it does not perform the upgrade itself.

The Anaconda to uv Porting recommendation is registered locally by ScopeFoundry
Tools Open Project, not by the global builtin recommendation engine. It is
informational and project-scoped. Its action opens the Update Project page; it
does not perform extraction or uv mutation. Dismissal hides it for the Project
Folder. There is no automatic resolved state.

### Public results

Feature availability:

```json
{"feature_id": "github-publish", "available": false,
 "reasons": ["git-availability"], "actions": []}
```

Resolution:

```json
{"changed": true, "recommendations": [], "capabilities": []}
```

Resolution rechecks applicability and returns affected feature capability
updates. Mutating actions are caller-executed and confirmed by the UI.

### Presentation

Application startup and ScopeFoundry Tools use the same recommendation records
and action IDs. Each UI owns presentation.

The Application shows a compact severity-colored indicator beside Preferences
only for active, non-dismissed recommendations. It opens the Recommendations
tab and uses priority red, orange, blue. It does not modify the Preferences
button.
