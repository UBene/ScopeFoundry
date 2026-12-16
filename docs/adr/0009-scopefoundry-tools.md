# ScopeFoundry Tools

**Status:** Implemented

## Decision

ScopeFoundry Tools provides a shared Project Management interface for Qt and
CLI users:

- **Create Project** creates or initializes a Project Folder and Application.
- **Open Project** manages an existing Project Folder.
- **IPYNB** operates independently of Project Folders.
- **Port Conda to uv** owns the separate Conda migration workflow.

Open Project shows **Recommendations** first, then New App, New Hardware,
New Measurement, Publish Hardware, Update Project, and Port Conda to uv.

Create and update operations are implemented in
`tools/features/project_management.py`. Conda discovery, extraction, import
planning, and manifest mutation are implemented in
`tools/features/conda_porting.py`.

`python -m ScopeFoundry tools [--project-folder PATH]` is the Qt entry point.
The resolved Project Folder is shared application state. `--project_folder`
remains accepted for compatibility.

## Flow

```mermaid
flowchart LR
    CLI[CLI command] --> PM[Project Management]
    QT[Qt Tools page] --> PM
    PM --> UV[uv add, remove, sync]
    PM --> Project[Markers, launchers, Skills]
    Port[Port Conda to uv] --> Conda[Conda Porting]
    Conda --> Snapshot[Advisory snapshot]
    Snapshot --> UV
```

## Consequences

- Developers get one predictable place for project creation, existing-project
  maintenance, app management, and Conda migration.
- Qt and CLI workflows expose the same project operations, reducing duplicated
  behavior and making developer actions reproducible.
- Update Project stays understandable as a normal upgrade/reconciliation step;
  migration concerns no longer appear in unrelated project maintenance.
- Existing project content is treated conservatively, while generated markers,
  launchers, and Skills remain managed and consistent.
- Update Project reconciles an existing Project Folder but does not port Conda.
- Porting requires the dedicated Tools page or `port-conda` CLI command.
- A successful project creation switches Open Project to the created folder.
- Existing project, Application, launcher, and settings files remain preserved
  unless the operation explicitly replaces generated managed content.
