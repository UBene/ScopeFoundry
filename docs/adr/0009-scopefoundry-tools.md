# ScopeFoundry Tools

**Status:** Implemented

ScopeFoundry.tools is the developer interface for creating and maintaining
**Project Folders**, **Applications**, and **Components**.

It provides shared, reusable operations for:

- command-line entry points;
- the Qt application launched with `python -m ScopeFoundry tools`; and
- platform launchers created inside a Project Folder.

The Qt and command-line interfaces use the same feature operations. Existing
analysis and publishing utilities remain available, and hardware publishing
remains part of ScopeFoundry.tools.

## Purpose of `init`

`init` defines and prepares a Project Folder:

```text
python -m ScopeFoundry init [--project-folder PATH] [--app-name NAME]
```

Named arguments make the Project Folder and Application name explicit:

- `--project-folder` selects the Project Folder; if omitted, it is the current
  working directory;
- `--app-name` names an Application to create; if omitted, `init` launches
  ScopeFoundry.tools interactively.

The positional form may be retained as a convenience, but new documentation
uses named arguments.

`init` always prepares the Project Folder. It:

1. creates or updates `tools_defaults.ini` at the Project Folder root;
2. creates or updates `ScopeFoundryTools.bat` on Windows and an equivalent
   launcher on other platforms;
3. preserves existing Project Folder source, data, configuration, environment,
   and Application directories;
4. synchronizes framework-managed Skills; and
5. either creates the named Application or opens ScopeFoundry.tools.

The launcher starts ScopeFoundry.tools with the Project Folder environment and
working directory. It does not initialize or replace the Project Folder.

## Application Creation

If `--app-name` is supplied, `init` silently creates the Application in the
Project Folder. It reports the generated launch command after completion.

If no Application name is supplied, `init` launches ScopeFoundry.tools and lets
the Application developer create or select an Application.

New Applications are created through `new_app(project_folder=None,
app_name=None)`.

- `project_folder` defaults to the current working directory;
- `app_name` defaults to `fancy_app`;
- a supplied `project_folder` is the Project Folder;
- a supplied `app_name` is the Application name;
- existing Applications are not replaced or overwritten.

The implementation directory used for the generated Application is
`project_folder/app_name` for the initial `new_app()` workflow. The
Implementation directory is therefore a subfolder of the Project Folder named
after the Application.

`project_folder` may be an absolute or relative path. Absolute input is
accepted and stored as a normalized relative association by ADR 0008.

Tools discover existing Applications for this selection workflow and for future
Component injection. Discovery is not persistent state and must not infer or
replace Application associations.

When creating a new Application, tools:

- call `new_app()` with the resolved Project Folder and Application name;
- create the Application in `ProjectFolder/app_name`;
- store the normalized relative Project Folder association in the Application
  `.scopefoundry` file, as defined by ADR 0008; and
- synchronize framework-managed Skills, as defined by ADR 0006.

New Application creation must not silently overwrite an existing Application
with the same name. The exact behavior for unrelated generated files is
preserved until an implementation-specific overwrite policy is defined.

## General Tool Behavior

GUI pages and CLI commands are presentations of shared feature operations.
Feature operations accept explicit paths and options so they remain testable
and usable without Qt.

Tools operate on explicit Project Folder and Implementation directory concepts.
They do not infer Project Folder or `ScopeFoundryHW` locations from the process
working directory when an association is missing or invalid.

Hardware Components are created in the associated or explicitly selected
`ScopeFoundryHW` location. Measurement Components are created in the explicitly
selected or default Implementation directory location.

## Environment Boundary

ScopeFoundry.tools may use `uv` and manipulate Project Folder configuration
while initializing a project, but it does not replace the installer or
duplicate general dependency installation.

ScopeFoundry installers create or update `pyproject.toml` and the project
environment according to ADR 0007, then invoke tools for Project Folder or
Application initialization.

Existing source, data, configuration, environment, launcher, and Application
files are preserved unless an operation explicitly says that it modifies them.

## Idempotency

Repeated `init` calls with identical inputs must not create duplicate
configuration or launcher files.

Existing tools configuration is preserved and updated only for values managed
by the operation. Existing launchers are replaced only with their generated
content. Application creation does not create a duplicate Application name or
silently rewrite an existing Application.
