# Centralize Dynamic Component Lifecycle

**Status:** Draft - advantage unclear

ScopeFoundry will deepen a `Dynamic Component Lifecycle` module to own add, remove, rename, restore, measurement options, persistence, and rollback behavior. Qt picker and editor code remains outside lifecycle decisions as adapters.

Existing `dynamic_components` configuration and public lifecycle calls remain compatible during migration. Startup restoration tolerates unresolved entries and reports them together, failed additions roll back runtime state when persistence fails, and failed batch removals roll back earlier removals and report combined original and rollback failures.


# Use Ports and Adapters for Dynamic Component Lifecycle

Dynamic Component Lifecycle will use Ports and Adapters (Hexagonal Architecture). Core lifecycle behavior will be headless-testable and responsible for discovery, restore, add, remove, rename, measurement options, persistence, and rollback. Qt picker/editor code will remain a presentation adapter.

`DynamicComponentManager` will own lifecycle decisions and runtime state. `DynamicComponentStore` will persist entries through the existing `ConfigurationHandler` rather than duplicating configuration-file behavior. `DynamicComponentUI` will own Qt dialogs, lists, editors, and presentation.

Adding or restoring a Component uses existing app adapters for loading classes and changing hardware or measurement collections. Existing `dynamic_components` data and public compatibility calls remain supported during extraction.

Failed runtime additions roll back the component and report persistence failures. Startup restore may leave unresolved entries and continue. Batch removal rolls back earlier removals and reports combined rollback failures.
