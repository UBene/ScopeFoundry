# uv-primary Projects and Consented Anaconda Migration

**Status:** Accepted

ScopeFoundry 2.5.0 uses uv as the primary environment workflow for new
**Project Folders**. Existing Anaconda projects may continue or migrate explicitly;
migration must preserve the existing manifest and unrelated project content.

The platform installer is a thin uv and Python prerequisite workflow. It selects
a Project Folder and hands create or update operations to ScopeFoundry Tools or
the `create-project` and `update-project` commands. It does not duplicate Project
Management in its UI.

Project creation uses Python 3.14 by default. Project updates preserve existing
`.python-version` and `requires-python` constraints. Python 3.15 is not offered
and is known to be incompatible as of 2026-12-15; Python 3.12 and below receive
a compatibility warning. These values are release policy constants that should
be easy to update in a future release.

For a project with no `pyproject.toml`, an active Anaconda environment may offer
automatic dependency export/import, manual export fallback, or continue without
import. For a project that already has `pyproject.toml`, migration adds only
explicitly approved dependencies and never replaces the manifest wholesale.

Before Anaconda migration or an uv update mutation, ScopeFoundry creates an
advisory snapshot under `.scopefoundry`. The snapshot contains the existing
`pyproject.toml` and Conda or requirements text. It is not a full Project Folder
backup and does not restore unrelated project files.

Package-manager and reconciliation failures remain visible. ScopeFoundry does
not maintain a special compatibility database for native or hard-to-port
packages; an uv or package failure is reported as a normal workflow failure.

This ADR complements [0007-project-folder-installer-associations.md](0007-project-folder-installer-associations.md),
which remains the responsibility boundary for installers and Project Management.

