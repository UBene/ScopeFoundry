# uv-primary Projects

**Status:** Rejected

## Decision

New Project Folders use uv. Python 3.14 is the default for new projects;
existing `.python-version` and `requires-python` constraints are preserved
where possible.

An automated Conda-to-uv migration workflow is rejected. Existing project
owners should migrate manually and verify the result for their application.

## Consequences

- uv project creation and updates remain independent of Conda environment
  discovery and mutation.
- Manual migration avoids encoding assumptions about environment exports,
  channels, build dependencies, and application-specific runtime requirements.
- Existing direct requirements and unrelated project files remain under normal
  uv update and reconciliation behavior.
- The scope of automated migration is not sufficiently established, and the
  proposed final-state guarantees were not defined well enough to justify
  maintaining a dedicated implementation.
