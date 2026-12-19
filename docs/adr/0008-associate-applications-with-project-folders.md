# Associate Applications with Project Folders

**Status:** Implemented

An **Implementation directory** contains an Application and is marked by
`app.scopefoundry`. A **Project Folder** is marked by a
`.scopefoundry` directory at its root, containing `tools.ini`.

The generated Python entry file is `app_name/app.py`. The Application
configuration marker at `app_name/app.scopefoundry` stores the
`project_folder` association.

An Application is associated with exactly one Project Folder through
`project_folder` in its `.scopefoundry` file. The value is a normalized relative
path from the Implementation directory to the Project Folder.

The Application developer sets this value explicitly when required.

A missing or empty `project_folder` means the association is undefined. Startup silently validates and resolves the value without changing or deleting any folders. It first resolves the stored path relative to the Implementation directory. If unresolved, it walks upward through the directory tree and accepts an ancestor only when `.scopefoundry/tools.ini` marks it as a Project Folder.

A valid Project Folder supplies the project environment definition and the default `ScopeFoundryHW` location. Changing or removing `project_folder` changes only the association and does not modify or delete the Project Folder or its environment.

`tools_defaults.ini` is deprecated and optional. Existing values may be migrated into `.scopefoundry/tools.ini` when such a legacy file is present.

## Considered Options

A central registry was rejected because the association belongs to the Application and may become stale when Applications are moved or deployed independently. Discovering the Project Folder from the process working directory was rejected because it is ambiguous and launch-directory dependent. Relative resolution preserves portability and deterministic startup, while walking upward provides an automatic fallback for relocated or unresolved directories.

## Consequences

Moving the Implementation directory and Project Folder together preserves the association. Moving the Project Folder independently requires updating `project_folder`. Knowing the associated Project Folder enables ScopeFoundry Tools to generate launch commands for the Application.
