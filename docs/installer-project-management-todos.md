# Installer and Project Management TODOs

This file records implementation work deferred by the accepted installer and
Project Management responsibility boundary. It is not a description of current behavior.
Use [2.5.0 installer field tests](2.5.0-installer-field-tests.md) for mutable
platform results and findings.

## 2.5.0 release checklist

Complete every unchecked item before releasing 2.5.0.

### Installer and workflow

- [ ] Finish the thin Windows Inno Setup installer.
- [ ] Prepare uv and Python prerequisites without performing Project
  Management mutations in the installer.
- [ ] Hand create operations to `create-project`.
- [ ] Hand update operations to `update-project`.
- [ ] Use exact ScopeFoundry 2.5.0 package selection for installer-created projects.
- [ ] Keep later package upgrades explicit through `update-project` or
  `update-scopefoundry`.
- [ ] Document the Windows installer prompt and Project Folder handoff.
- [ ] Keep ScopeFoundry Tools available for interactive follow-up without
  duplicating its UI inside the installer.

### uv and Python

- [ ] Make 3.14 the default for new projects.
- [ ] Display a compatibility warning for Python 3.12 and below.
- [ ] Do not offer Python 3.15; display the known-incompatibility message.
- [ ] Preserve `.python-version` and `requires-python` on updates.
- [ ] Reject unsupported or conflicting Python constraints with an actionable
  error.
- [ ] Centralize supported/default Python policy values for the next release.
- [ ] Preserve unrelated dependencies and project files during uv updates.

### Anaconda migration and snapshots

- [ ] Offer automatic Conda export/import only with explicit consent.
- [ ] Offer manual export fallback when automatic import is unavailable.
- [ ] Offer explicit continue-without-import.
- [ ] Preserve an existing `pyproject.toml`; add only approved dependencies.
- [ ] Report skipped or incompatible dependency entries.
- [ ] Before migration mutation, snapshot the existing manifest and
  Conda/requirements text under `.scopefoundry`.
- [ ] Before uv update mutation, create the same advisory snapshot.
- [ ] Do not describe snapshots as full-project backups.
- [ ] Keep package-manager and uv failures visible and actionable.

### Reconciliation and reporting

- [ ] Make create ordering explicit: uv setup, reconciliation, Application
  prompt/creation, then Skill synchronization.
- [ ] Reconcile `.scopefoundry/tools.ini` and project launchers consistently.
- [ ] Separate normal Skill synchronization from exceptional Skill warnings.
- [ ] Return package/environment status and reconciliation status without
  losing warnings.
- [ ] Keep repeated create/update operations idempotent for unrelated files.

### Focused automated tests

- [ ] Cover create and update handoff command construction.
- [ ] Cover existing-manifest preservation and explicit dependency import.
- [ ] Cover Conda import, manual fallback, and continue-without-import choices.
- [ ] Cover snapshot creation at mutation boundaries.
- [ ] Cover supported/default/warning Python policy decisions.
- [ ] Cover unsupported Python constraints and visible workflow failures.

### Windows field gate

- [ ] Complete the Windows 10 Anaconda migration field test.
- [ ] Complete the Windows 11 uv update/reconciliation field test.
- [ ] Launch and run one existing measurement on both platforms.
- [ ] Re-run create/update flows and verify unrelated project files are preserved.
- [ ] Record every pass, fail, and finding in
  [2.5.0 installer field tests](2.5.0-installer-field-tests.md).

### Documentation

- [ ] Replace low-level uv upgrade examples with supported ScopeFoundry create,
  update, and ScopeFoundry update entry points.
- [ ] Link the new uv-primary/Anaconda-migration ADR from installer documentation.
- [ ] Keep ADR 0007 as the responsibility-boundary history.
