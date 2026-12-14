# Synchronize Shipped Skills with Tools and Installers

**Status:** Implemented


ScopeFoundry ships framework-managed **Skills** and synchronizes them through
explicit operations, not application startup. Source directories use versioned
names such as `scopefoundry-components-v2.4.1`; destinations use normal
agent-discovery names. `python -m ScopeFoundry update-skills` is the public
synchronization command.

A framework-managed source is identified by a directory name beginning with `scopefoundry-*` and ending in `-v<semantic-version>`. Semantic versions determine whether an existing destination is replaced. The destination and installed version are tracked in `.agents/skills/.scopefoundry-skills.json`, for example `{"scopefoundry-components":"2.4.1"}`. A higher source version replaces the unversioned destination and updates the manifest. A name present in the manifest but absent from the installed package is removed together with its destination and manifest entry.

Directories without a manifest entry are application-owned. **Component Skills**
remain owned by the **Application developer**. Synchronization failures are
best-effort and do not prevent package installation.

The ScopeFoundry `GLOSSARY.md` is framework development context and is not synchronized into application repositories. Shipped Skills may reference or bundle framework documentation, while applications remain responsible for their own domain glossary.
