# Split Application initialization into three ordered phases

**Status:** Implemented

`BaseMicroscopeApp` initializes in three ordered phases:

1. **Application Core Initialization** creates non-visual state and coordination containers.
2. **Application UI Initialization** creates the graphical interface and connects UI observers.
3. **Application Component Initialization** adds Components and restores persisted Settings.

Benefits:

- Makes initialization dependencies explicit.
- Lets Components register against an already prepared UI.
- Allows UI-less Applications to run Core Initialization followed by Component Initialization.
- Prevents non-visual startup from constructing graphical state.
- Reduces hidden coupling between core state, UI, and Components.
- Makes each startup mode easier to test and evolve.
