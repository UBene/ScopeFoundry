# Application Recommendations

**Status:** Draft

A recommendation describes a suggested action for the application developer. Recommendation become important when porting can not be fully automatic but can also just inform the application devs and user about new features. The existance of a recommendation can also be a marker that a specific feature is not availble. 

There can be 3 levels of recommendations:

- blue: informational
- orange:  prevents certain features
- red: critical (strongly discouraged to make breaking features)

Recommendation pending implementation:

1. [orange] An unresolved Project Folder association, This recommendation is shown when startup cannot resolve the Application's `project_folder` association. It may advise the developer to select or define a Project Folder and associate it through ScopeFoundry Tools. A Project Folder is identified by the `.scopefoundry/tools.ini` marker. When
relevant, the recommendation may advise creating this marker and migrating

2. [blue] When `tools_defaults.ini` is present recommend to move to .`scopefoundry/tools.ini` if not present else recommend deletion.

3. [orange] Git is not required for ScopeFoundry Project Folders or Project Management update operations. When Git is unavailable, uv may initialize the project without a VCS repository, and Project Management continues normally. The installer may recommend installing Git for version control and rollback workflows. Git is required by the existing GitHub publish and Component subtree import/pull workflows. Publishing also requires GitHub CLI plus an authenticated GitHub account; public Component imports use GitHub access but do not require a GitHub account.

Recommendation presentation is not implemented. Deferred installer, Project
Management, and recommendation work is listed in
[Installer and Project Management TODOs](../installer-project-management-todos.md).
