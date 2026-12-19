---
name: scopefoundry-components
description: Implement or modify ScopeFoundry hardware and measurement components. Use when creating subclasses of HardwareComponent or Measurement, adding LoggedQuantities or operations, implementing device connections, or writing acquisition and HDF5 workflows.
metadata:
  version: "2.4.1"
---

# ScopeFoundry Component Development

Use this skill when implementing or changing a ScopeFoundry `HardwareComponent` or `Measurement`. Keep component behavior compatible with the framework lifecycle and isolate hardware access, GUI work, and acquisition responsibilities.

## Workflow

1. Inspect nearby components and the target app registration before designing the component.
2. Choose the component type:
   - `HardwareComponent`: owns device setup, connection state, hardware access, and hardware-backed settings.
   - `Measurement`: owns acquisition, run state, display updates, and dataset lifecycle.
   - Existing reusable scan or measurement bases should be reused instead of recreating their lifecycle.
3. Implement `setup()` first for all persistent settings, operations, choices, units, ranges, and initial values.
4. Implement hardware or acquisition behavior only after the settings contract is clear.


## Hardware components

### Required shape

- Subclass `ScopeFoundry.hardware.HardwareComponent`, or import `HardwareComponent` from `ScopeFoundry`.
- Give the component a stable, unique `name`.
- Create persistent settings in `setup()`, not in `connect()` or `disconnect()`.
- Implement `connect()` and `disconnect()`; add `post_connect()` only for setup that must run on the Qt main thread.
- Keep the low-level device object in a named attribute such as `self.device` or `self.dev`.
- Disconnect and close the device in `disconnect()`, remove hardware bindings, and delete or reset the device reference safely.

### Logged quantities

- Use `settings.New("X", dtype=..., ...)` for component configuration and state.
- Set `ro=True` for read-only hardware state or other values that must not be changed by the user.
- Set `dtype`, `initial`, `unit`, `vmin`, `vmax`, `choices`, and `spinbox_decimals` when they improve the interface and prevent invalid values.
- Prefer stable names and retrieve a `LoggedQuantity` with `self.settings.get_lq("X")` when the object API is needed. Use `self.settings["X"]` to read or assign a value. Assigning a Python attribute such as `self.x = self.settings.New(...)` is valid but optional; do not keep the attribute and name access out of sync.
- When `X` belongs to another component, access it through the app by full path: `self.app.get_lq("hw/<component_name>/X")` for hardware or `self.app.get_lq("mm/<measurement_name>/X")` for measurements.
- Use `connect_to_hardware(read_func=...)`, `connect_to_hardware(write_func=...)`, or both for hardware-backed settings.
- Bind one physical state or operation cleanly. Avoid two settings that write the same device parameter through conflicting lambdas.
- Call `settings.disconnect_all_from_hardware()` in `disconnect()` before closing the device.
- Make an LoggedQuantity `protected=True` when it changing might cause harm (e.g, an actuators target position that might damage the device or pose a safety risk).
- Use `set_before_connection=True` for LoggedQuantities that should be set before the hardware connection is established (e.g, addresses, com ports, etc.)



### Connection lifecycle

- Treat `connect()` as the boundary that opens resources and installs hardware bindings.
- Raise or let framework-handled exceptions propagate for connection failures; do not set `connected=True` manually.
- Idempotence matters: repeated connect/disconnect cycles must not leak threads, callbacks, timers, or devices.
- Use `post_connect()` for setup that must run on the Qt main thread after `connect()` succeeds.
- Keep `debug_mode` behavior cheap and optional, such as extra logging or mock-device access.
- Add operations with `self.add_operation(...)` for explicit actions that are not naturally represented by a writable LoggedQuantity.

### Hardware driver isolation

- Keep vendor SDK calls behind a small driver or interface class when the vendor API is nontrivial.
- Pass `debug_mode` or an explicit debug/mock option to the driver only if the component supports simulated operation.
- Convert vendor-specific exceptions and units at the component boundary.
- Avoid importing vendor packages at module import time unless optional-import behavior is intentional and clearly reported.
- Never block `connect()` indefinitely; expose timeouts and configurable addresses or serial numbers as settings.

## Measurements

### Required shape

- Subclass `ScopeFoundry.measurement.Measurement`, or import `Measurement` from `ScopeFoundry`.
- Give the component a stable, unique `name`.
- Implement `setup()` for persisted measurement settings and `run()` for acquisition.
- Implement `pre_run()` for main-thread setup that must happen immediately before acquisition.
- Implement `post_run()` for main-thread cleanup or result finalization.
- Implement `setup_figure()` and `update_display()` for Qt graphical interfaces.
- In `setup_figure()`, assign the top-level Qt widget to `self.ui`; it is the measurement's graphical interface entry point.

### Thread and GUI boundaries

- `run()` executes in the measurement acquisition thread. It must not create or update Qt widgets or emit direct GUI changes.
- `pre_run()` executes on the main thread before the acquisition thread starts.
- `post_run()` executes on the main thread after the acquisition thread finishes.
- Put periodic visual updates in `update_display()`; keep it short and avoid blocking device or file I/O.
- Read hardware-backed settings in `run()` with `self.settings.get_lq("X").read_from_hardware()` when a read function is associated with the LoggedQuantity. Use `self.settings["X"]` for ordinary settings and copy values needed across thread boundaries before the loop.
- Respect `interrupt_measurement_called` and return the `run` function promptly from acquisition loops.
- Start and wait for a nested measurement with `start_nested_measure_and_wait(...)`. Set `nested_interrupt=False` only when interrupting the outer measurement must not interrupt that nested measurement.

### Run state and interruption

- Set `progress` only from values with a clear bounded meaning, normally a float from 0 to 100 using `self.set_progress()`.
- Use the framework's `start()` and activation setting for normal start/stop behavior.
- In `run()`, check `self.interrupt_measurement_called` at loop boundaries and close local resources with `finally`. Do not call private lifecycle methods or call `terminate()` to implement normal interruption.
- Return normally for a clean acquisition and set end-state behavior only through the framework unless a subclass base provides an established override.
- Hardware stop calls must be best-effort cleanup, not a replacement for leaving the acquisition loop.

### Hardware access from measurements

- Retrieve hardware with `self.app.hardware["name"]`; validate it by name and cache the reference only after it is selected.
- Check `connected` before acquisition and start connection explicitly if the measurement requires it.
- Do not assume a hardware setting or device reference exists before `pre_run()` or `connect()`.
- Call hardware reads through LoggedQuantities or the device's thread-safe API. Use the hardware component's lock if the device requires serialized access.
- Never disconnect hardware from an unrelated component solely to start or stop a measurement.

## Data and HDF5

- Open datasets and create measurement groups at the point where the measurement is ready to run.
- Use `new_dataset_metadata()` and `open_new_h5_file()` or `save_h5()` instead of inventing unrelated filenames.
- Create HDF5 datasets with stable names and shapes that match the actual scan or acquisition.
- Store units, dimensions, scan coordinates, settings, and hardware metadata in or alongside the datasets so the result can be analyzed offline.
- Close HDF5 files in the framework lifecycle; avoid leaving a file open after interruption or failure.
- Keep `self.data` as a display/acquisition buffer only if it has a clear in-memory representation; do not mix raw device objects with saved arrays.

## UI and operations

- Build static UI structure in `setup_figure()` and add only brief periodic updates to `update_display()`.
- Reuse `New_UI(...)`, `new_start_stop_button()`, and existing layout helpers for consistency.
- Build or update UI only on the Qt main thread.
- Expose repeatable actions as operations instead of embedding ad hoc buttons in component setup.
- Show invalid or unavailable hardware state in the UI without overwriting its physical state silently.

## Testing and validation

- make a scopefoundry test app file so the user can test the component in isolation.

Only implement write unit tests after user complains about missing tests or not working.

- Test setup with a minimal app or the existing mock component patterns.
- Test connect/disconnect twice and verify no stale device reference or hardware binding remains.
- Test an interrupted measurement and verify run loops exit, resources close, and HDF5 output remains closed.
- Test measurement boundaries: no widget mutation in `run()` and no blocking Qt calls in `update_display()`.
- Test units, ranges, choices, and default values; validation belongs near the LoggedQuantity definition.
- For hardware without a simulator, build a driver mock or test only lifecycle setup and binding behavior.
- Run the narrowest relevant test module, then broaden only if a shared framework surface changed.

## Completion checklist

Before finishing:

- The component name and settings paths are stable and unique.
- `setup()` contains persistent settings and operations.
- Hardware resources open in `connect()` and close completely in `disconnect()`.
- Hardware bindings are removed before the device is closed.
- `run()` contains acquisition only; Qt UI work is in main-thread lifecycle methods.
- Interruption and failure paths close resources and stop loops.
- Saved datasets have stable names, shapes, units, and metadata.
- Optional vendor dependencies fail clearly and do not break unrelated components.
