# Use Ports and Adapters for Profiles and State History

**Status:** Implemented

Profiles and State History use Ports and Adapters (Hexagonal Architecture). Core managers own decisions and behavior; stores own persistence; Qt UI classes own presentation. `BaseApp` and `BaseMicroscopeApp` remain the source of truth for INI, HDF5, and window-position operations.

`ProfileManager` owns Profile selection, startup selection, metadata, migration, create/update/load/delete behavior, and atomic persistence. `ProfileStore` stages Profile files, while `ProfileUI` owns Qt menus, dialogs, editors, and presentation. Duplicate names are rejected. Deleting the startup Profile selects the next Profile or creates `start_up`. Window-layout failures do not alter or warn after settings load successfully.

`StateHistoryManager` owns snapshots, undo, redo, cursor, pruning, and restoration. `StateHistoryStore` owns snapshot persistence, while `StateHistoryUI` owns Qt history actions and menus.

Core managers remain headless-testable and import no Qt. `ProfileModule` is not used.
