# uv-primary Projects and Consented Anaconda Migration

**Status:** Implemented

ScopeFoundry 2.5.0 uses uv as the primary environment workflow for new
**Project Folders**. Existing Anaconda projects may continue or migrate explicitly;
migration must preserve the existing manifest and unrelated project content.

The platform installer is a thin uv and Python prerequisite workflow. It selects
a Project Folder and hands create or update operations to ScopeFoundry Tools or
the `create-project` and `update-project` commands. It does not duplicate Project
Management in its UI.

Project creation uses Python 3.14 by default. Project updates preserve existing
`.python-version` and `requires-python` constraints. Python 3.12 and below receive
a compatibility warning. These values are release policy constants that should
be easy to update in a future release.

Anaconda migration is offered only for existing-project updates while an active
Anaconda environment is detected. It may offer automatic dependency
export/import, manual export fallback, or continue without import. New-project
creation has no Conda migration choice. Existing-manifest migration adds only
explicitly approved dependencies and never replaces the manifest wholesale.

ScopeFoundry Tools Open Project exposes this migration as an informational
Anaconda to uv Porting recommendation. The recommendation is project-scoped and
dismissible. It opens Update Project, where `conda env list --json` lists
available environments without requiring `CONDA_PREFIX` to identify the source.
Selecting an environment exports `environment.yml` and `requirements.txt` under
`.scopefoundry/migration/<timestamp>/`. Extraction is separate from mutation:
the user reviews the files and confirms Update Project before dependencies are
added or conflicts are resolved.

Before Anaconda migration or an uv update mutation, ScopeFoundry creates an
advisory snapshot under `.scopefoundry`. The snapshot contains the existing
`pyproject.toml` and Conda or requirements text. It is not a full Project Folder
backup and does not restore unrelated project files.

Package-manager and reconciliation failures remain visible. ScopeFoundry does
not maintain a special compatibility database for native or hard-to-port
packages; an uv or package failure is reported as a normal workflow failure.

## Anaconda to uv flow

```mermaid
flowchart TD
    Start[Existing Project Folder] --> Detect{Anaconda environment and uv state detected?}
    Detect -->|No| ExistingUv[Continue with existing uv workflow]
    Detect -->|Yes| Consent{User chooses migration action}
    Consent -->|Continue| ExistingUv
    Consent -->|Manual export| Manual[Export Conda environment manually]
    Consent -->|Import| Export[Export compatible Conda dependencies]
    ExistingUv --> Snapshot{Manifest mutation required?}
    Manual --> Snapshot
    Export --> Plan[Preserve existing manifest and identify conflicts]
    Plan --> Review{User approves or replaces conflicts?}
    Review -->|Keep existing| Resolve[Skip conflicting exported requirement]
    Review -->|Replace selected| Resolve
    Resolve --> Snapshot
    Snapshot -->|Yes| Backup[Create advisory migration snapshot]
    Snapshot -->|No| Reconcile
    Backup --> Mutate[Mutate uv environment and approved dependencies]
    Mutate --> Reconcile[Reconcile Project Folder, launcher, and Skills]
    Reconcile --> Result[Report package, migration, snapshot, and reconciliation status]
```

Automatic import remains consented and additive. An existing direct requirement
is preserved unless the user explicitly replaces that requirement. The snapshot
is advisory and does not replace a complete Project Folder backup.

This ADR complements [0007-project-folder-installer-associations.md](0007-project-folder-installer-associations.md),
which remains the responsibility boundary for installers and Project Management.

