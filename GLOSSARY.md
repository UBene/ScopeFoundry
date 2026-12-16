# ScopeFoundry

ScopeFoundry is an extensible framework for laboratory applications that discover and coordinate hardware and measurement capabilities.

## Language
**Application**
A collection of components, can spawn threads for parallel execution of component functionalities, can provide a ui.

**Project Folder**
A directory that contains ScopeFoundry implementations, including multiple Applications and a single **ScopeFoundryHW Folder** containing Components. It is the default root when launching Applicatons.

**Installer**
A workflow that creates or selects a **Project Folder**, prepares `uv` and a selected Python version, and hands the selected create or update operation to **Project Management**.

**Project Management**
Operations that create, update, reconcile, or open a **Project Folder** and its associated Application environment. It is performed by ScopeFoundry Tools or explicit ScopeFoundry project commands.

**Tools Mode**
A top-level scope of ScopeFoundry Tools: Create Project, Open Project, or IPYNB.

**Reconciliation**
Bringing a **Project Folder**’s managed ScopeFoundry state into agreement with the framework without replacing unrelated project content.

**Anaconda to uv Porting**
Migrating an existing Anaconda environment and its dependencies into uv management for a **Project Folder** without replacing unrelated project content.

**ScopeFoundryHW Folder**
A folder in a **Project Folder** that contains Component implementations, typically organized with each Component in a subfolder.

**Implementation directory**
The directory where an **Application** is implemented. Each Application is associated with one **Project Folder**. Typically, an Implementation directory is a subfolder of the **Project Folder**, but it may also be the **Project Folder** itself.
_Avoid_: Application folder

**Component**
A Plugin that provides hardware access or experimental functionality.
_Avoid_: Extension, plugin

**User**
Runs and configures an **Application**.

**Application developer**
Develops **Applications** and **Components** for a **User**. The framework assumes no privilege boundaries between **User** and **Application developer**.

**Skill**
A reusable instruction package that guides AI coding agents when performing development work.

**Component Skill**
A **Skill** maintained by the **Application developer** that provides development guidance for a particular **Component**. It is stored close to the **Component** implementation.

**Core developer**
An entity developing the ScopeFoundry framework that is shipped as module.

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

**Operation**
A named action that can be invoked by an **Application** or **Component**, usually through the graphical interface.
_Avoid_: Button, command

**Data Browser**
An optional application for exploring and displaying **Datasets**.
_Avoid_: H5 browser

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

**Recommendation**
A framework-defined or application-defined suggestion that a condition is unresolved and may affect **Application** or project features.

**Recommendation State**
The applicability lifecycle of a **Recommendation**: active, dismissed, or stale.
A resolved **Recommendation** is not represented as a state; it is omitted after a successful live re-check no longer finds it applicable.

**Feature Capability**
The availability of a named application or project feature, with the **Recommendations** that affect it.
