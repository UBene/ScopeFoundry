# Installer and Project Management TODOs

This file records implementation work deferred by the accepted installer and
Project Management responsibility boundary. It is not a description of current behavior.

## Responsibility-boundary follow-up

- [ ] Confirm and document staged-package versus latest-package behavior for
  `uv run --with ScopeFoundry`.
- [ ] Decide whether the installer should launch ScopeFoundry Tools UI or only
  explicit `create-project`/`update-project` commands.
- [ ] Add installer smoke tests for create and update handoff.
- [ ] 

## Project workflow

- [ ] Complete the Create Project Tools UI workflow.
- [ ] Make create ordering explicit: uv setup, project reconciliation,
  Application prompt/creation, then Skill synchronization.
- [ ] Add a Tools UI update/Conda migration choice.
- [ ] Implement consistent Conda choices: automatic import, manual export
  fallback, or explicit continue without import.
- [ ] Validate existing `.python-version` and `requires-python` constraints
  before update synchronization.
- [ ] Define handling for unsupported or incompatible Python constraints.

## Status and reporting

- [ ] Return one structured workflow result containing package/environment
  status and reconciliation status.
- [ ] Separate normal and exceptional Skill synchronization status.
- [x] Implement application recommendation presentation.
- [x] Implement the ADR 0010 Git recommendation.
- [x] Implement the ADR 0010 Application launcher recommendation.
- [x] Implement the ADR 0010 ScopeFoundry update recommendation and
  `update-scopefoundry` Tools command.

## Platform parity

- [ ] Offer VS Code setup consistently on macOS and Windows.
- [ ] Offer Git setup/recommendation consistently on macOS and Windows.
- [ ] Replace hard-coded Windows Python selection with the shared installer
  Python choice.
- [ ] Add macOS and Windows installer smoke tests.

## Documentation

- [ ] Replace low-level uv upgrade examples in the README with supported
  ScopeFoundry Tools/create/update entry points.
- [ ] Document the Windows installer prompt and Project Folder handoff UX.
- [x] Add ADR 0010 recommendation implementation details after the recommendation
  system is built.
