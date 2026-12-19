# ScopeFoundry Tools and Manual Setup

**Status:** Rejected

ScopeFoundry does not currently curate platform installers. Users install uv
and Python directly, then run ScopeFoundry Tools or project commands. Existing
platform setup scripts are not published or promoted as ScopeFoundry installers.
ScopeFoundry Tools owns Project Management, including folder selection and
Create and Update operations. CLI project commands present the same operations
without requiring the Qt interface.

## Workflows

Creating a Project Folder initializes a bare uv project, adds the latest
ScopeFoundry release, reconciles the Project Folder, and creates the requested
Application.

Updating an existing Project Folder reconciles the direct ScopeFoundry
requirement, preserves unrelated dependencies and Python constraints, and
synchronizes the uv environment.

Conda migration is not part of normal project update or setup. Users migrate
existing environments manually and then use ScopeFoundry project management for
uv reconciliation.

Git is optional. Without Git, project setup continues without a VCS repository.

## Idempotency

Repeated create/update operations must preserve unrelated files and configuration.

## Setup and Tools Responsibilities

```mermaid
flowchart TD
    Setup[Install uv and Python manually] --> Optional[Optional Git and VS Code setup]
    Optional --> Tools[Launch ScopeFoundry Tools]
    Tools --> Folder[Create or select Project Folder]
    Folder --> Operation{Developer operation}
    Operation -->|Create| Create[Create Project]
    Operation -->|Update| Update[Update Project]
    Create --> UV[uv init/add/remove/sync]
    Update --> UV
    UV --> Recon[Markers, launchers, and Skills]
    Recon --> Result[Operation status]
```
