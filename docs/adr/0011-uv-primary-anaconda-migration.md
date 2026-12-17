# uv-primary Projects and Consented Anaconda Migration

**Status:** Implemented

## Decision

New and existing Project Folders use uv. Python 3.14 is the default for new
projects; existing `.python-version` and `requires-python` constraints are
preserved where possible.

Conda migration is a separate concern owned by
`tools/features/conda_porting.py`. Update Project performs normal reconciliation
and upgrades only. Developers use:

- the **Port Conda to uv** Tools page; or
- `python -m ScopeFoundry port-conda`.

The existing `update-project --conda-import` CLI option remains compatibility
routing to the dedicated porting workflow.

## Porting flow

```mermaid
flowchart TD
    Start[Existing Project Folder] --> Detect{Conda detected?}
    Detect -->|No| Stop[Keep uv project unchanged]
    Detect -->|Yes| Extract[Extract environment and requirements]
    Extract --> Review[Review conflict plan]
    Review -->|Keep existing| Select[Approved dependencies]
    Review -->|Replace approved| Select
    Select --> Snapshot[Create advisory snapshot]
    Snapshot --> Add[Add approved dependencies]
    Add --> Update[Run Project update and reconciliation]
    Update --> Result[Report import, skip, conflict, and snapshot status]
```

## Consequences

- Existing development environments can move toward uv without being silently
  replaced or rewritten.
- Developers retain control over dependency conflicts and can inspect migration
  evidence before changing the project environment.
- Normal project updates remain usable even when no Conda migration is wanted.
- Advisory snapshots make package-manager changes reviewable and reduce the risk
  of losing an existing direct dependency or manifest state.
- Porting is additive and consented.
- An existing direct requirement is preserved unless replacement is explicitly
  approved.
- The snapshot is advisory, not a full Project Folder backup.
- Package-manager and reconciliation failures remain visible.
