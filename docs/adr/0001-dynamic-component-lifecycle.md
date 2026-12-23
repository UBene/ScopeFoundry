# Keep Dynamic Component Removal in Existing APIs

**Status:** Accepted

No new dynamic-component lifecycle module is introduced. The existing component picker owns user selection and confirmation, while `DynamicComponents.remove_saved` continues to update the existing `dynamic_components` configuration. Runtime removal remains in `BaseMicroscopeApp.remove_hardware()` and `BaseMicroscopeApp.remove_measurement()`.

Existing `dynamic_components` configuration and public lifecycle calls remain compatible.

## One-by-one removal

User-facing removal from the Edit tab or component picker updates `.scopefoundry` one component at a time. Direct calls to `app.remove_hardware()` and `app.remove_measurement()` remain low-level runtime operations and do not modify `dynamic_components`.

For each selected entry:

1. Verify that the editor entry is still consistent with the current `.scopefoundry` file.
2. Remove that entry from `dynamic_components` and save the file immediately.
3. If saving fails, leave the entry and live component unchanged and continue with the next entry.
4. If saving succeeds, call the existing hardware or measurement removal API once.
5. If live removal fails, leave the live component present and warn that it will not return after the next application start.

When linked components are removed together, linked measurements are processed before linked hardware. There is no general dependency resolver or runtime rollback.

```mermaid
sequenceDiagram
    actor User
    participant Picker as Component Picker
    participant Manager as DynamicComponents
    participant Config as ConfigurationHandler
    participant App as BaseMicroscopeApp

    User->>Picker: Select and remove components
    Picker->>Picker: Ask for confirmation

    loop Each selected entry
        Picker->>Manager: remove_saved(original, [entry])
        Manager->>Manager: Verify entry against current config
        Manager->>Config: save_config(revised dynamic_components)
        alt Save fails
            Config-->>Manager: file error
            Manager-->>Picker: keep entry and live component
            Picker->>Picker: collect persistence warning
        else Save succeeds
            Manager->>App: remove_hardware(name) or remove_measurement(name)
            alt Live removal succeeds
                App-->>Manager: component removed
            else Live removal fails
                App-->>Manager: teardown error
                Manager-->>Picker: live component remains
                Picker->>Picker: collect restart-effect warning
            end
        end
    end

    Picker-->>User: Show follow-up warnings, if any
```

The `.scopefoundry` file is authoritative for the next startup. The live application may temporarily contain components whose saved entries were already removed.

## Scope

The implementation remains in the existing component picker, `DynamicComponents`, `ConfigurationHandler`, and `BaseMicroscopeApp` APIs. No new lifecycle module or architecture is introduced.
