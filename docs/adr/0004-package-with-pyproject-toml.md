# Package ScopeFoundry with `pyproject.toml`

**Status:** Draft

ScopeFoundry will define its package build, metadata, dependencies, extras, and package resources in `pyproject.toml`, using setuptools as the build backend, and will remove `setup.py` and `MANIFEST.in`. The existing package name, version, layout, dependencies, extras, and runtime resources remain unchanged during migration.

The existing package layout is unusual because the repository root implements the `ScopeFoundry` package. The `pyproject.toml` configuration will preserve that layout explicitly or through equivalently scoped setuptools discovery rather than moving files or changing import paths. `pyproject.toml` package-data rules will replace `MANIFEST.in` and include the UI, Qt asset, JSON, Markdown, links, documentation-placeholder, and versioned shipped-Skill resources needed by installed wheels and source distributions.

The migration must remain compatible with the existing GitHub Actions: `python -m build` must produce both a wheel and source distribution, `pip install -e .` must support the unit-test matrix, and the Windows installer staging workflow must continue to stage an editable source checkout without depending on generated build artifacts.
