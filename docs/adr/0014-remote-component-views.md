# Separate Component ownership from presentation

**Status:** Proposed

An Application with Components may run without UI and be presented by another Application process. The owner process remains authoritative for Component behavior, Settings, Operations, and acquired data. The presentation process uses remote proxies to read state, request permitted Setting writes, invoke permitted Operations, and render views.

Each machine has a peer Supervisor shared by its local Applications. Supervisors handle discovery, privileges, and process lifecycle, while Applications exchange Component state and data directly after a connection is approved. A single Supervisor may manage multiple local Applications; App B* is therefore another Application managed by the same Supervisor as App A.

- **Management plane:** Supervisors discover, attach, launch, stop, restart, and authorize Applications.
- **Control plane:** Applications exchange metadata, Setting writes, Operations, lifecycle events, progress, and errors.
- **Data plane:** local viewers use low-latency shared memory for read-only live data; remote viewers use the network.

## Local topology

```text
                    Machine 1
+------------------------------------------------+
|                  Supervisor                    |
|        manages App A and App B*                 |
|                                                |
|  +-----------+         +-----------+           |
|  |   App A   |<------->|   App B*  |           |
|  | owner     | control | viewer/UI |           |
|  +-----+-----+         +-----+-----+           |
|        |                     ^                 |
|        | writes              | read-only       |
|        v                     | low latency     |
|  +-----------------------------------------+   |
|  |              Shared memory              |   |
|  +-----------------------------------------+   |
+------------------------------------------------+
```

## Remote topology

```text
Machine 1                                  Machine 2
+--------------------------+             +--------------------------+
|       Supervisor S1      |<-- peers -->|       Supervisor S2      |
|       manages App A      |             |       manages App B      |
|                          |             |                          |
|      +------------+      |             |      +------------+      |
|      |   App A    |      |   network   |      |   App B    |      |
|      | owner      |<=========================>| viewer/UI  |      |
|      +------------+      | control +   |      +------------+      |
|                          | data        |                          |
+--------------------------+             +--------------------------+
```

App B and App B* may request Setting changes and invoke permitted Operations, but App A validates and applies every mutation. B* uses local shared memory for low-latency live data; App B uses network transfer. Published measurement data remains read-only to both viewers. The Supervisors select the route but do not relay high-rate data.

## Privilege levels

| Level | Capabilities |
| --- | --- |
| **Discover / attach** | Find Applications and establish a read-only connection. |
| **Control Components** | Read published Settings and data, write permitted Settings, and invoke permitted Operations. |
| **Manage Applications** | Launch, stop, or restart an Application through its Supervisor. |

Privileges are granted independently at two boundaries:

- The **Supervisor** authorizes discovery and process-management access.
- The **owner Application** authorizes each viewer's Component, Setting, Operation, and data access.

Process-management privileges do not imply control of Components, and Component control does not imply permission to launch or stop the Application.

## Remote launch flow

```mermaid
sequenceDiagram
    participant B as App B
    participant SB as Supervisor on B's machine
    participant SA as Supervisor on A's machine
    participant A as App A

    B->>SB: Request attach or launch A
    SB->>SA: Resolve Application and privileges
    alt A is already running
        SA-->>SB: Existing session and endpoint
    else A is not running
        SA->>A: Launch UI-less Application
        A-->>SA: Ready with session and capabilities
        SA-->>SB: New session and endpoint
    end
    SB-->>B: Approved route
    B->>A: Connect and identify as viewer
    A-->>B: Component snapshot
    B-->>A: Subscribe to state and live data
```

If A crashes, its viewers enter a disconnected state and retain their presentation layout. The Supervisor may reconnect to an existing process or relaunch A according to policy, after which viewers receive a new session and reconcile proxies by stable Component identity. Arbitrary Operations and unsafely stale Setting writes are not replayed automatically.
