# ScopeFoundry

ScopeFoundry is an extensible framework for laboratory applications that discover and coordinate hardware and measurement capabilities.

## Language
**Application**
A collection of components, can spawn threads for parallel execution of component functionalities, can provide a ui.

**Project Folder**
A directory that contains ScopeFoundry implementations, including multiple Applications and a single **ScopeFoundryHW Folder** containing Components. It is the default root when launching Applicatons.

**Project Management**
Operations that create, update, reconcile **Project Folder** and its associated Application environment. It is performed by ScopeFoundry Tools or explicit ScopeFoundry project commands.

**Tools Mode**
A top-level scope of ScopeFoundry Tools. Includes: Create Project, Project Management, or IPYNB.

**Reconciliation**
Bringing a **Project Folder** in agreement with the framework recommended state without replacing unrelated project content.

**ScopeFoundryHW Folder**
A folder in a **Project Folder** that contains Component implementations, typically organized with each hardware device, or a group of devices from the same manufacturer, in a subfolder.

**Implementation directory**
The directory where an **Application** is implemented. Each Application is associated with one **Project Folder**. Typically, an Implementation directory is a subfolder of the **Project Folder**, but it may also be the **Project Folder** itself.
_Avoid_: Application folder

**Component**
A Plugin that provides hardware access or experimental functionality.
_Avoid_: Extension, plugin

**Component Collection**
The registered Hardware or Measurement Components available in an Application, presented in component order.

**User**
Runs and configures an **Application**.

**Application developer**
Develops **Applications** and **Components** for a **User**. The framework assumes no privilege boundaries between **User** and **Application developer**.

**Skill**
A reusable instruction package that guides AI coding agents when performing development work.

**Component Skill**
A **Skill** maintained by the **Application developer** that provides development guidance for a particular **Component**. It is stored close to the **Component** implementation.

**Core Developer**
An entity developing the ScopeFoundry framework that is shipped as module.

**Contributor**
A **Core Developer** that has contributed to the official repository, typically with an accepted PR.

**Hardware Component**
A **Component** that represents and controls a physical or virtual piece of equipment.
_Short_: hw

**Measurement**
A **Component** that defines an experiment or analysis, including its run behavior and acquired results.
_Short_: mm

**Logged Quantity**
A named value that represents application, hardware, or measurement state and can trigger changes when its value changes.
_Avoid_: parameter
_Short_: lq

**lq_path**
A string that describes how a LoggedQuantity can be accessed. Format: "<component-type mm or hw>/<component-name>/<LQ-name>" or "app/<LQ-name>"

**Settings**
The collection of **Logged Quantities** owned by an **Application** or **Component**.
_Avoid_: Preset, configuration, preferences, parameters
_Implemented_by_: LQCollection 

**Preferences**
A user-facing configuration dialog that organizes application configurations without itself being a collection of **Settings**.

**Operation**
A named action that can be invoked by an **Application** or **Component**, usually through the graphical interface.
_Avoid_: Button, command

**Data Browser**
An optional application for exploring and displaying **Datasets**.
_Avoid_: H5 browser

**Presentation**
An Application-wide strategy for displaying user-interface **Panels**.

**Presentation Shell**
The presentation-owned container around application-wide UI outside individual
**Panels**, including main-window chrome, status bar, tree column, quick access,
and dialog parenting.

**Presentation Host**
The runtime interface that installs and manages a selected **Presentation** without exposing Presentation-specific UI implementations to the **Application**.

**Menu Registry**
The Application-owned registry that creates shell menus and registers
Presentation-specific or feature-specific `QAction` objects.

**Panel**
A presentation-independent user-interface view displayed by a **Presentation**.
A Panel may display a Component view, the console, logs, or another framework-owned
view. MDI Presentation may represent a Panel as a subwindow or tab.

**Component Tree Presenter**
The presentation owned view of live Hardware and Measurement Components in the
Application tree, including component row lifecycle and removal.

**Widget View Presenter**
The presentation owned synchronization of a created Qt view with a Logged
Quantity collection or Operation collection, including dynamic widget cleanup.

**Status-bar Logging**
The latest qualifying log record displayed on the main Application status bar.

**Consol Logging**
Log records written to the terminal stderr stream.

**Log Entry**
A timestamped record of Application activity or a reported condition.

**Coalesced Log Entry**
Consecutive equal **Log Entries** represented together with a count.

**Presentation State**
The persisted state needed to restore an Application's selected **Presentation**,
including active Panel, window placement, and geometry.

**MDI Presentation**
A **Presentation** strategy that displays Panels as tabs or subwindows in `QMdiArea`.

**Detached Presentation**
A **Presentation** strategy that displays each Measurement Panel in a top-level window.

**Docked Presentation**
A reserved **Presentation** strategy for native docking. Its initial implementation
uses MDI presentation behavior until a dedicated docking adapter is implemented.

**Favorites Widget**
The quick-access presentation of an Application's saved favorite Settings,
Operations, Setting groups, and favorite Profiles.

**ScopeFoundry File**
A `.scopefoundry` file that stores application-specific configurations applied at startup. Its layout is controlled by the **Core developer**.

**Settings file**
A file that saves the values of **Settings**. It may contain only a subset of an **Application** or **Component** settings.

**Window Position file**
The saved placement and state of an **Application** window or a **Component** window.
_Avoid_: Window layout

**Profile**
A saved, selectable snapshot of an **Application** including the relevant **Settings files** and **Window Position file**.
_Avoid_: Preset, configuration, preferences

**H5 Data File**
A file containing acquired **Datasets** and recorded **Settings**, and therefore also treated as a **Settings file**.
_Avoid_: HDF5 file, data file

**Dynamic Component Lifecycle**
The discovery and persisted state behavior for restoring, adding, renaming, configuring, removing, and rolling back a **Component** after **Application** startup.

**Application Restart**
A lifecycle action that ends the current **Application** and begins a fresh **Application** lifecycle while restoring the latest saved Application state.
_Distinct from_: **Component Reload**

**Component Reload**
A reset that replaces a running **Component** while preserving its kind, name, order, and persistent **Settings**. Runtime-only state belongs to the retired Component and is not transferred.

**Application Initialization Phase**
An ordered, one-time stage in **Application** startup. A phase assumes the phases required by the selected startup mode are complete.

**Application Core Initialization**
The first **Application Initialization Phase**, in which the Application establishes its non-visual state and coordination containers without creating UI or Components.

**Application UI Initialization**
The second **Application Initialization Phase**, in which the Application makes its user interface and UI coordination ready before Components exist.

**Application Component Initialization**
The final **Application Initialization Phase**, in which the Application adds Components and completes persisted startup state. It follows UI Initialization when the Application has a graphical interface.

**UI-less Application**
An **Application** instance whose startup mode omits **Application UI Initialization** and runs **Application Component Initialization** directly after **Application Core Initialization**. It uses persisted Settings but has no framework-owned graphical interface or window positions.

**Recommendation**
A framework-defined or application-defined suggestion that a condition is unresolved and may affect **Application** or project features.

**Recommendation State**
The applicability lifecycle of a **Recommendation**: active, dismissed, or stale.
A resolved **Recommendation** is not represented as a state; it is omitted after a successful live re-check no longer finds it applicable.

