# ScopeFoundry development roles

ScopeFoundry distinguishes a **Core developer**, an **Application developer**, and a **User**.

- The **Core developer** maintains and releases the ScopeFoundry framework. ScopeFoundry manages framework-owned Skills and framework documentation shipped in `_resources`.
- The **Application developer** implements and maintains **Applications** and **Components** in the **Implementation directory**. The Application developer owns component-specific Skills, stores them close to the corresponding Component implementations, and manages application-owned documentation, including the application **GLOSSARY.md**, and any additional Skills under `.agents/skills/`. An application developer may fork the ScopeFoundry repo and propose PRs to the ScopeFoundry framework.
- The **User** runs and configures an **Application**. The User owns runtime configuration in the **Implementation directory**, but does not normally maintain framework or application development instructions.

Each framework-owned Skill source directory uses a versioned name, such as `scopefoundry-components-v2.4.1`. The version is the synchronization key: ScopeFoundry replaces the unversioned application destination, such as `.agents/skills/scopefoundry-components/`, when a newer compatible package ships a higher Skill version and removes obsolete framework-owned versions. Synchronization is invoked by `python -m ScopeFoundry update-skills`, during `python -m ScopeFoundry init`, and by ScopeFoundry installers after installing or upgrading ScopeFoundry.

ScopeFoundry synchronizes only framework-owned `scopefoundry-*` Skill directories into an application's `.agents/skills/`. It does not replace the application's glossary or arbitrary application-owned Skills.
