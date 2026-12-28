# Separate Application Presentations through adapters

**Status:** Implemented

An Application exposes its measurement, log, and console views through a
`QMdiArea` and relies on direct access to `QMdiSubWindow` state throughout
`BaseMicroscopeApp`, profile persistence, and specialized measurement views. This
coupling makes the presentation difficult to evolve and leaves native Qt teardown
dependent on Python-owned MDI styles, event filters, and wrapper windows.

We use a `PresentationHost` interface and three `presentation` strategies:

- `mdi`: legacy embedded tabs/subwindows through `MdiPresentation`
- `detached`: separate top-level Measurement windows through `DetachedPresentation`
- `docked`: reserved minimal presentation through `DockedPresentation`

Applications address Panels by stable logical identifiers and use the Presentation to
add, remove, show, inspect, save, and restore Panels. They do not access MDI,
docking, or top-level widgets directly.

The Application owns a **Menu Registry** for the persistent File, Advanced, Help,
Profiles, History, and Window menus. UI files contain layout and widgets only.
Presentation implementations install and remove Presentation-specific actions
through the registry. Profile and History UI modules register feature actions through
the same registry instead of owning a menu-bar implementation.

The selected Presentation owns the **Presentation Shell**: the application-wide
main UI outside individual Panels. This shell provides presentation-neutral
operations for setup, visibility, activation, title/icon, status-bar content,
named UI widgets, dialog parenting, and tree-column content.
`BaseMicroscopeApp` does not retain presentation-owned Qt state; direct application
main-window access is limited to a deprecated compatibility property. Framework
modules use Presentation APIs instead of reaching through the Application to Qt
widgets.

The implementation composes a concrete `PresentationHost` with a matching
`PresentationShell`. The Host owns stable Panel identifiers, backend Panel
placement, active Panel state, and Presentation State. The Shell owns
application-wide Qt chrome outside Panels. Host and Shell have separate
interfaces and concrete implementations; they do not inherit from one another.
Component UI construction remains in the Component/Application layer, while
Presentation implementations receive widgets and decide how to display them.
UI-less startup creates neither a Host nor a Shell.

The initial Docked implementation is intentionally minimal and is composition-only:
it wraps MDI behavior without inheriting MDI Host or Shell classes. It remains
temporary scaffolding until a dedicated docking implementation is ready. `mdi`
remains the default and the reference presentation. Native dock layout,
Navigation docking, and fixed/right-tab behavior are deferred rather than partially
implemented.

The Presentation is selected by one `presentation` value with `mdi`,
`detached`, and `docked` as its choices. Preference order is the
`--presentation` command-line argument, then the Application class setting, then
the framework default. We will not use separate feature flags or external
variables for behavior provided by the same strategy.

The deprecated `mdi` class attribute remains for compatibility and defaults to
`None`. Explicit `True` selects MDI Presentation and `False` selects Detached
Presentation, taking precedence over class and CLI selection. Constructor options
and removed aliases are not retained.

Presentation State persistence will be versioned and record the selected
Presentation with backend-specific state. Existing Window Position files remain
readable.
The MDI adapter preserves their current geometry, window state, stacking order, and
view mode; the docking adapter stores native Qt dock state plus stable Panel order
and the active Panel identifier. A layout that cannot be restored exactly remains
available through the MDI adapter rather than being silently flattened into a
different layout.

## Considered Options

- **Replace MDI directly with Qt docks.** This would remove the most native-state
  coupling quickly, but it would mix migration and backend replacement, increasing
  the risk of changing existing UI behavior or invalidating saved layouts.
- **Replace MDI with a tab-only workspace.** This is simpler, but conflicts with the
  requirement to inspect measurement views side by side.
- **Adopt a third-party docking framework.** This could provide more desktop-IDE
  features, but adds dependency and ownership complexity before current requirements
  justify it.
- **Remove legacy MDI after docking is added.** This would simplify maintenance, but
  prevents users with exact legacy profiles or custom subwindow-oriented UI code
  from migrating gradually.

## Consequences

- Direct `QMdiArea` and `QMdiSubWindow` access will be removed from
  `BaseMicroscopeApp`, profile handling, measurement removal, and specialized views.
- Custom MDI snap, scaling, close-filter, and title-bar behavior will remain localized
  inside `MdiPresentation`.
- Presentation behavior will be testable through the PresentationHost interface with
  either a fake or a real adapter.
- ScopeFoundry must maintain the Presentation adapters and version Presentation State
  explicitly.
- MDI remains a compatibility mode; the new dock adapter is the path used to reduce
  the native MDI teardown risk.
