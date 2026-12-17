# Package and Release ScopeFoundry from `pyproject.toml`

**Status:** Implemented

## Purpose

ScopeFoundry will use `pyproject.toml` and setuptools as the sole package-build configuration, replacing `setup.py` and `MANIFEST.in`. Package metadata, dependencies, extras, discovery, and runtime package data will preserve the current distribution.

The unified tagged-release workflow will use `project.version` as the only version source. A tag must match it exactly after removing `v`, for example `v2.5.0.dev1` for `2.5.0.dev1`. Every matching tag runs tests, builds the wheel/sdist and Windows installer, checksums the installer, and verifies package resources.

## How to release

| PEP 440 tag | Test and build | GitHub | PyPI |
|---|---|---|---|
| `.devN` | Yes | Prerelease installer and checksum | No |
| `.aN`, `.bN`, `.rcN` | Yes | Prerelease with wheel/sdist and installer | Yes |
| stable or `.postN` | Yes | Latest release with wheel/sdist and installer | Yes |

Prepare a release with:

```bash
# Set project.version in pyproject.toml to the exact PEP 440 version.
git add pyproject.toml
git commit -m "Prepare release 2.5.0"
git tag -a v2.5.0 -m "ScopeFoundry 2.5.0"
git push origin main
git push origin v2.5.0
```

Contributors may create `.devN` tags; they receive GitHub-only prereleases without PyPI credentials. Maintainers create `.aN`, `.bN`, `.rcN`, stable, or `.postN` tags and configure the PyPI Trusted Publisher.

## GitHub Actions workflows

```mermaid
flowchart LR
    Tag[v* tag] --> Release[Tagged release workflow]
    Release --> Test[Reusable unit-test workflow]
    Test --> Build[Build wheel, sdist, and installer]
    Build --> Dev{.devN tag?}
    Dev -->|Yes| GH[GitHub prerelease]
    Dev -->|No| PyPI[PyPI]
    PyPI --> GHStable[GitHub prerelease or latest release]
    Manual[Manual unit-test dispatch] -.-> TestOnly[Tests only]
```

- **Tagged release** (`release.yml`) is the only publishing workflow. It triggers on `v*` tags, validates the tag against `pyproject.toml`, calls the reusable unit-test workflow, builds both package distributions and the Windows installer, and then publishes according to the tag type.
- **Unit tests** (`test-unittests.yml`) supports both `workflow_dispatch` for manual test-only runs and `workflow_call` from the tagged release workflow. A manual dispatch never builds a release or publishes artifacts.
- **Python distribution build** (`publish-to-pypi.yml`) is a manual build-only workflow. It does not publish to PyPI.
- **Windows installer build** (`build-windows-installer.yml`) is a manual build-only workflow. It does not create a GitHub Release.