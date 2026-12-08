# Synchronize Shipped Skills with Tools and Installers

**Status:** Implemented


ScopeFoundry ships framework-managed **Skills** from the private `ScopeFoundry/_resources/skills/` package resources and synchronizes them through explicit ScopeFoundry operations, not application startup. Source directories use versioned names such as `scopefoundry-components-v2.4.1`; destinations use normal agent-discovery names such as `.agents/skills/scopefoundry-components/`. `python -m ScopeFoundry update-skills` is the public synchronization command. `python -m ScopeFoundry init` synchronizes Skills after creating an application, and ScopeFoundry installers invoke `update-skills` after installing or upgrading the module.

A framework-managed source is identified by a directory name beginning with `scopefoundry-*` and ending in `-v<semantic-version>`. Semantic versions determine whether an existing destination is replaced. The destination and installed version are tracked in `.agents/skills/.scopefoundry-skills.json`, for example `{"scopefoundry-components":"2.4.1"}`. A higher source version replaces the unversioned destination and updates the manifest. A name present in the manifest but absent from the installed package is removed together with its destination and manifest entry.

Directories without a manifest entry are application-owned and are never replaced or removed. **Component Skills** remain owned by the **Application developer** and are stored close to their **Component** implementations. Synchronization stages complete directories before replacement and performs failures as best-effort operations that do not prevent initialization or package installation. ScopeFoundry installers continue only as their existing success policy requires: Skill synchronization failures must not become a framework package update failure.

The ScopeFoundry `GLOSSARY.md` is framework development context and is not synchronized into application repositories. Shipped Skills may reference or bundle framework documentation, while applications remain responsible for their own domain glossary.
