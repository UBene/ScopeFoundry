# ScopeFoundry Installer for quick installation

**Status:** Draft

ScopeFoundry installers will establish the minimal environment needed to run a selected ScopeFoundry version. The installer ensures `uv` is available and creates or updates `pyproject.toml` in the target **Project Folder** with the required ScopeFoundry and development dependencies. It may optionally install Visual Studio Code as a development editor.

The installer does not initialize the Project Folder or create Applications. After its environment setup finishes, it invokes `ScopeFoundry.tools` only when the selected path requires ScopeFoundry project or Application initialization. It does not create or update a Project or Application association.

After installation, an executable named **ScopeFoundry Projects** will expose the same installer workflows and use the same environment setup behavior.

## Installation Paths

The installer prompts the user to choose a Project Folder and one of the two supported workflows.

### A. Create a New Project Folder

The installer creates or selects the new Project Folder and initializes `uv` in it. It writes the recommended dependencies to `pyproject.toml`, including the selected ScopeFoundry version.

The installer then invokes `ScopeFoundry.tools` to initialize the Project Folder and create the new Application. ScopeFoundry tools also establish any Application association required by the Application association decision.

### B. Port an Existing Project Folder

The installer first inspects the selected Project Folder.

If `pyproject.toml` already exists, the installer updates it with the recommended ScopeFoundry dependencies while preserving unrelated project configuration. It initializes or synchronizes `uv` when needed.

If `pyproject.toml` is absent but the existing project has an active Conda environment or terminal, the installer asks the developer to activate that environment and export its installed dependencies to a requirements file. The installer imports those dependencies into a new `pyproject.toml`, adds or updates the recommended ScopeFoundry dependencies, and initializes or synchronizes `uv`.

If the installer cannot identify an existing Python environment, it reports that automatic porting is not available. The developer may choose to create a new Project Folder and copy the existing project contents into it manually.

The installer preserves existing source, data, configuration, and Application directories during porting. It does not infer or move an Application-specific `ScopeFoundryHW` location.

## Idempotency

The installer and **ScopeFoundry Projects** are idempotent: identical inputs must produce no additional environment or configuration changes on repeated execution.

The `pyproject.toml` update preserves unrelated dependencies and settings. Adding or synchronizing dependencies may update `uv.lock` or environment files because that is the normal result of resolving the same requested state; the Project Folder and Application files remain unchanged.

## Considered Options

Keeping Project Folder initialization and Application creation inside the installer would duplicate `ScopeFoundry.tools` behavior and make application setup harder to reuse outside the installer. The installer is therefore limited to environment setup and tool invocation.

## Consequences

The installer becomes predictable and reusable across new and existing projects. Existing projects with a manifest remain straightforward to port, while projects without one receive an explicit fallback instead of guessed environment contents.
