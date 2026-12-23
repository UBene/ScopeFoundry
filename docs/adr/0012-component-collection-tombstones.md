# Component Collection Tombstones

**Status: Implemented** 

## Decision

ScopeFoundry will use `ComponentCollection` for `BaseMicroscopeApp.hardware`
and `BaseMicroscopeApp.measurements`. It keeps live hardware and measurement
components in component order and exposes only live components through mapping
and attribute APIs.

Reload operations may temporarily remove a live component entry and keep its
name in an internal tombstone set plus the existing ordered-name list. The live
component objects remain in a regular dict. `keys()`, `values()`, `items()`,
iteration, `len()`, indexing, containment, and attributes hide tombstones, and
no `None` component is exposed.

Permanent removal deletes the backing slot. Reload uses `tombstone(name)`;
successful reload uses `restore(name, component)` or replacement assignment,
and failed reload restores the previous live component or reports the rollback
failure.

`OrderedAttrDict` remains in `ScopeFoundry.helper_funcs` as a backward-
compatible collection for existing users and plugins. It is no longer used for
application hardware or measurement registration.

## Consequences

- Plugins iterating or counting `.hardware` and `.measurements` only see live
  components.
- Reload preserves component collection and UI tree order.
- Tombstone state is confined to reload internals and cannot leak as `None`.
- Existing code using `OrderedAttrDict` keeps its prior behavior.
