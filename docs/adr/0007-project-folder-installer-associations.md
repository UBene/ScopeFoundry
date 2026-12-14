# ScopeFoundry Installer and Project Management

**Status:** Accepted

The platform installer creates or selects a **Project Folder**, prepares uv and
Python prerequisites, and optionally offers Visual Studio Code or Git. It then
hands Project Management to ScopeFoundry Tools. The installer does not execute uv
project mutations or reconcile project files.

## Workflows

Creating a Project Folder initializes a bare uv project, adds the latest
ScopeFoundry release, reconciles the Project Folder, and creates the requested
Application.

Updating an existing Project Folder replaces the direct ScopeFoundry requirement
with the latest stable compatible release, preserves unrelated dependencies and
Python constraints, and synchronizes the uv environment.

If `pyproject.toml` is absent and Conda is active, the workflow offers dependency
import before uv initialization.

Git is optional. Without Git, project setup continues without a VCS repository.

## Idempotency

Repeated create/update operations must preserve unrelated files and configuration.

## Installer and Project Management Responsibilities

```mermaid
flowchart TD
    Installer[Platform installer] --> Prereq[Install uv and Python support]
    Prereq --> Optional[Optional Git and VS Code setup]
    Optional --> Folder[Create or select Project Folder]
    Folder --> Launch{Launch Project Management}
    Launch -->|Create| Create[Create Project command]
    Launch -->|Update| Update[Update Project command or Tools UI]
    Create --> Tools[ScopeFoundry Tools project operations]
    Update --> Tools
    Tools --> UV[uv init/add/remove/sync]
    Tools --> Conda[Conda migration with consent]
    Tools --> App[Create or reconcile Application]
    Tools --> Recon[Update marker and launcher]
    Tools --> Skills[Synchronize framework Skills]
    UV --> Result[Package/environment status]
    Conda --> Result
    App --> Result
    Recon --> Result
    Skills --> Warning[Separate Skill warning/status]
```
