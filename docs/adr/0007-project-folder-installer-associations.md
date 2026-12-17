# ScopeFoundry Installer and Tools

**Status:** Implemented

The platform installer prepares uv and Python prerequisites and optionally
offers Visual Studio Code or Git. It launches ScopeFoundry Tools and does not
create or select a **Project Folder** or execute project operations.

ScopeFoundry Tools owns Project Management, including folder selection and
Create, Update, and Port operations. CLI project commands present the same
operations without requiring the Qt interface.

## Workflows

Creating a Project Folder initializes a bare uv project, adds the latest
ScopeFoundry release, reconciles the Project Folder, and creates the requested
Application.

Updating an existing Project Folder reconciles the direct ScopeFoundry
requirement, preserves unrelated dependencies and Python constraints, and
synchronizes the uv environment.

Anaconda migration is a separate Port Conda workflow. It is not part of normal
project update or installer acceptance.

Git is optional. Without Git, project setup continues without a VCS repository.

## Idempotency

Repeated create/update operations must preserve unrelated files and configuration.

## Installer and Tools Responsibilities

```mermaid
flowchart TD
    Installer[Platform installer] --> Prereq[Install uv and Python support]
    Prereq --> Optional[Optional Git and VS Code setup]
    Optional --> Tools[Launch ScopeFoundry Tools]
    Tools --> Folder[Create or select Project Folder]
    Folder --> Operation{Developer operation}
    Operation -->|Create| Create[Create Project]
    Operation -->|Update| Update[Update Project]
    Operation -->|Port| Port[Port Conda to uv]
    Create --> UV[uv init/add/remove/sync]
    Update --> UV
    Port --> Conda[Conda migration with consent]
    Conda --> UV
    UV --> Recon[Markers, launchers, and Skills]
    Recon --> Result[Operation status]
```
