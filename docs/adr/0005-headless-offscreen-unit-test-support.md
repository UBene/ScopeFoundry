# Support Headless and Offscreen Unit Tests

**Status:** Implemented

ScopeFoundry will support clean, reproducible unit testing for `BaseApp` and `BaseMicroscopeApp` by providing a headless mode and separate granular test configuration. The first implementation is recorded by commit `aedc788513fddbccbae346fa6573c8ce37a86010`, added in response to [ScopeFoundry/ScopeFoundry#92](https://github.com/ScopeFoundry/ScopeFoundry/issues/92).

`headless=True` will redirect the application working directory to a caller-provided temporary directory, disable the interactive console and HTML logging handler, disable close confirmation, and allow test teardown to remove application-owned Qt and logging resources. Granular options remain available for applications that need to override only one behavior:

- `working_dir` controls the location of profiles, logs, and documentation without copying application data.
- `enable_console=False` avoids starting `QtInProcessKernelManager`.
- `enable_html_handler=False` avoids attaching a new HTML logging handler to the process-wide root logger.
- `confirm_close=False` avoids modal close confirmation in programmatic tests.

The GitHub Actions unit-test matrix will run Qt code with `QT_QPA_PLATFORM=offscreen` and instantiate test applications with `headless=True` where they represent a full `BaseMicroscopeApp`. Tests must isolate persisted configuration and history state in temporary directories rather than using source-tree or process-global state.

The first implementation did not complete CI validation. Follow-up matrix failures established two additional test-isolation requirements:

- Qt object iteration and teardown must avoid APIs that can trigger native crashes on specific Python/Qt combinations. Profile tests now traverse `QTreeWidget` items directly instead of using `QTreeWidgetItemIterator`.
- Tests must mock and inspect the core state-history manager rather than the presentation/UI wrapper, and must access history entries through public manager methods rather than private test helpers.
- Settings-I/O tests must clear stored setting-path mappings and ignored missing-setting paths in their fixture. The shipped default mappings are valid application configuration, but exact mapping assertions require a clean test configuration.
- Calls that read metadata for a proposed new profile must accept `None` as the absence of a selected profile and return default metadata without constructing a profile directory path.

These rules keep application behavior headless-testable without changing normal interactive behavior. Interactive applications retain close confirmation and console/HTML handlers unless the caller explicitly disables them. The CI suite remains responsible for verifying PyQt6 and PySide6 behavior under offscreen Qt across the configured Python versions.

## Verification

The GitHub Actions unit-test workflow sets `QT_QPA_PLATFORM=offscreen` and `QT_API` for every Python/Qt matrix job. Full-application fixtures in profile, settings-I/O, settings lookup, notebook analysis, and nested-sweep tests use `headless=True` with a temporary `working_dir`. Lightweight `BaseApp` fixtures use `headless=True` and shared Qt cleanup. The data-browser fixture also uses headless mode and shared Qt cleanup. Custom test application classes forward `**kwargs` to `BaseApp` or `BaseMicroscopeApp` instead of dropping the headless options.

A temporary `working_dir` is not by itself sufficient for fixtures whose custom subclass module lives in a directory containing legacy `*.ini` files. Startup profile migration searches the implementation directory and can open a modal dialog for those legacy files, even when the app is marked headless. Headless test fixtures for custom `BaseMicroscopeApp` subclasses must patch `get_child_file()` to an implementation file inside the temporary working directory. This keeps startup migration from discovering repository or test-tree INI files and prevents an offscreen modal stall.
