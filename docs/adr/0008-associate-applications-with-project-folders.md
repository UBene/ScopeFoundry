# Associate Applications with Project Folders

**Status:** Draft

An **Application** is associated with exactly one **Project Folder** through its `.scopefoundry` file. The JSON file stores the association under `project_folder` as a normalized relative path from the Implementation directory to the Project Folder.

The **Application developer** sets the value explicitly for an existing Application or Implementation directory. ScopeFoundry tools set it automatically when creating a new Application. Tools may accept an absolute input path and convert it to the relative stored value.

A missing `project_folder` key or an empty value means that the association is undefined. Startup does not infer or replace an undefined association. Invalid or unresolved Project Folder paths are reported to the developer.

Application startup reads `project_folder` through `ConfigurationHandler`. It resolves the stored path against the Implementation directory, making the association portable when both directories move together. A valid Project Folder supplies the project environment definition and the default `ScopeFoundryHW` location.

Changing or removing `project_folder` explicitly changes or clears the association. It does not delete or modify the Project Folder or its environment.

## Considered Options

A central registry was rejected because the association belongs to the Application and may become stale when Applications are moved or deployed independently. Discovering the Project Folder from the process working directory was rejected because it is ambiguous and launch-directory dependent. Relative resolution against the Implementation directory preserves portability and deterministic startup.

## Consequences

Moving the Implementation directory and Project Folder together preserves the association. Moving the Project Folder independently requires updating `project_folder`. Knowing the associated Project Folder also enables tools to generate launch commands for the Application.
