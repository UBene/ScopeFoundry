# Three Application Logging Handlers

**Status:** Implemented

BaseMicroscopeApp uses three independent logging destinations because terminal
output, durable diagnostics, and transient UI feedback have different levels,
lifecycle needs, and performance costs.

## Decision

- **Consol logging**
  - Writes qualifying records to terminal stderr.
  - Disabled by default.
  - Default minimum level: `DEBUG`.
- **File logging**
  - Writes qualifying records to `<working_dir>/log/<app>_log_<timestamp>.txt`.
  - Enabled by default.
  - Default minimum level: `INFO`.
  - Flushes at least once per second and during application shutdown.
- **Status-bar logging**
  - Displays the latest qualifying record in the status bar.
  - Enabled by default.
  - Default minimum level: `INFO`.
  - Updates the status button no more than once every 50 ms.
- Each handler has a separate persisted enable switch and minimum level under
  Preferences > Logging.
- Consecutive equal log entries coalesce independently in File and Status-bar
  logging with an `xN` count.
- Coalesced entries retain the timestamp of the first entry in the run.
- Status-bar history keeps the newest five entries and opens only when the button
  is clicked.
- The status popup provides:
  - complete, wrapping, selectable log text
  - `RESET`, which clears the status history and current status message
  - `FULL LOG`, which flushes and opens the active file with the operating system
- A missing or disabled log file produces a warning ending in
  `--> Enable File Logging`.
- The Logging preferences tab warns: “Logging might hamper performance.”

## What this achieves

- Gives users control over logging cost and output volume.
- Preserves a durable, timestamped diagnostic file without forcing every repeat
  to be written separately.
- Keeps status-bar updates responsive and prevents repeated log entries from
  overwhelming the UI.
- Lets users inspect a short recent-history snapshot without continuously
  updating popup widgets, which reduces CPU work.
- Makes the complete log accessible through the platform's normal file-opening
  behavior.
- Makes logging settings survive application restarts through the existing
  microscope configuration.

## Considered Options

- **One shared logging level and enable switch.** Rejected because terminal,
  file, and status-bar output serve different purposes and may need different
  levels.
- **A continuously live status popup.** Rejected because repeatedly rebuilding
  Qt menu widgets was an avoidable CPU cost.
- **Writing every repeated file entry separately.** Rejected because repeated
  warnings or hardware reports would make the log noisy and inflate file size.

## Consequences

- Status-bar history is an on-demand snapshot rather than a continuously
  synchronized widget.
- File and status-bar coalescing use separate state, so an `xN` count in one
  destination does not affect the other.
- Frequent or DEBUG-level logging can still affect performance; the preference
  warning and independent controls make that cost configurable.
