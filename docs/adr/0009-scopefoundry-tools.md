# ScopeFoundry Tools

**Status:** Implemented

ScopeFoundry.tools is the developer interface for creating and maintaining
**Project Folders**, **Applications**, and **Components**.

It provides shared, reusable operations for:

- command-line entry points;
- the Qt application launched with `python -m ScopeFoundry tools`; and
- platform launchers created inside a Project Folder.

The Qt and command-line interfaces use the same feature operations. 

The Qt entry uses three top-level **Tools Modes**:

- **Create Project** owns destination-first creation and is not a tab of an
  existing Project Folder.
- **Open Project** owns Project-dependent operations. It requires a selected
  Project Folder and disables project tabs until an existing uv project is valid
  or the marker is explicitly reconciled.
- **IPYNB** owns H5/IPYNB operations independently and does not require a
  Project Folder.

Open Project contains New App, New Hardware, New Measurement, Publish Hardware,
Update Project, and Recommendations. IPYNB is not a Project tab. A successful
Create Project operation switches to Open Project and selects the created folder.

The Qt Tools application operates on one explicit Project Folder. It starts
with:

```text
python -m ScopeFoundry tools [--project-folder PATH]
```

If `--project-folder` is omitted, the current working directory is the Project
Folder. The resolved Project Folder is application state shared by every Tools
tab; tabs must not maintain separate Project Folder values.
The Project Folder is the app-level `project folder` setting in the Tools
application's `LQCollection`; changing it updates the Tools application paths
and the visible Project Folder widget. The app has no separate
`project_folder` attribute.

The underscore form `--project_folder` is accepted for compatibility.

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

1. creates or updates `.scopefoundry/tools.ini` at the Project Folder root;
   if `tools_defaults.ini` already exists, migrates its recognized settings
   into `.scopefoundry/tools.ini`;
2. creates or updates `ScopeFoundryTools.bat` on Windows and an equivalent
   launcher on other platforms;
3. preserves existing Project Folder source, data, configuration, environment,
   and Application directories;
4. synchronizes framework-managed Skills; and
5. either creates the named Application or opens ScopeFoundry.tools.

Skill synchronization operates on the Project Folder, never on an Application
implementation directory.

The launcher starts ScopeFoundry.tools with the Project Folder. It does not initialize or replace the Project Folder.

## Application Creation

If `--app-name` is supplied, `init` silently creates the Application in the
Project Folder. It reports the generated launch command after completion.

If no Application name is supplied, `init` launches ScopeFoundry.tools and lets
the Application developer create or select an Application.

The `new_app` CLI command is analogous:

```text
python -m ScopeFoundry new_app [--project-folder PATH] [--app-name NAME]
```

It uses the same named arguments and defaults as `init`: omitted
`--project-folder` means the current working directory, and omitted
`--app-name` means `fancy_app`.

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
after the Application. Its Python entry file is `app_name/app.py`, and its
Application configuration marker is `app_name/app.scopefoundry`.

`project_folder` may be an absolute or relative path. Absolute input is
accepted and stored as a normalized relative association by ADR 0008.

Tools discover existing Applications for this selection workflow and for future
Component injection. Discovery is not persistent state and must not infer or
replace Application associations.

When creating a new Application, tools:

- call `new_app()` with the resolved Project Folder and Application name;
- create the Application in `ProjectFolder/app_name`;
- write the Python entry file to `ProjectFolder/app_name/app.py`;
- write the Application configuration marker to
  `ProjectFolder/app_name/app.scopefoundry`;
- store the normalized relative Project Folder association in the Application
  `app.scopefoundry` file, as defined by ADR 0008; and
- do not synchronize framework-managed Skills from application creation.

New Measurement and Hardware operations expose separate selectable destination
settings:

- **Measurement folder** defaults to `ProjectFolder/measurements`;
- **ScopeFoundryHW_dir** defaults to `ProjectFolder/ScopeFoundryHW`, or to
  the value stored in `.scopefoundry/tools.ini`.

These destination settings belong to their Tools pages. The Tools application
has no Implementation directory attribute.

When a Project Folder is initially selected or changed, the Tools application
reads `.scopefoundry/tools.ini` and applies every recognized page setting. The
New Hardware and Publish Hardware pages each own a `ScopeFoundryHW_dir`
setting, and changes to either are synchronized with the other. The former
`new hardware/ScopeFoundryHW folder` setting is migrated.

If `.scopefoundry/tools.ini` is missing, the application asks the developer
whether to create the marker directory and settings file or select another
Project Folder. It does not silently create or choose a settings file.

These settings are not duplicated in app-level settings.

New Application creation must not silently overwrite an existing Application
with the same name. The exact behavior for unrelated generated files is
preserved until an implementation-specific overwrite policy is defined.

## General Tool Behavior

GUI pages and CLI commands are presentations of shared feature operations.
Feature operations accept explicit paths and options so they remain testable
and usable without Qt.

The Tools application stores one Project Folder outside individual page
implementations. Each page reads and uses the application-level Project Folder
for Project Folder-relative operations. Starting or changing it from one page
must update the value visible to every tab.

Tools operate on explicit Project Folder and Implementation directory concepts.
They do not infer Project Folder or `ScopeFoundryHW` locations from the process
working directory when an association is missing or invalid.

Hardware Components are created in the associated or explicitly selected
`ScopeFoundryHW` location. Standalone Measurement Components, that are not created in conjuction with a Hardware component, are created in the explicitly selected or default Implementation directory location 

## Environment Boundary

Platform installers may create or select a Project Folder and launch Project
Management through ScopeFoundry Tools or explicit project commands. Project initialization and uv environment
operations belong to ScopeFoundry Tools; the boundary is defined in ADR 0007.

Existing source, data, configuration, environment, launcher, and Application
files are preserved unless an operation explicitly says that it modifies them.

## Idempotency

Repeated `init` calls with identical inputs must not create duplicate
configuration or launcher files.

Existing tools configuration is preserved and updated only for values managed
by the operation. Existing launchers are replaced only with their generated
content. Application creation does not create a duplicate Application name or
silently rewrite an existing Application.
