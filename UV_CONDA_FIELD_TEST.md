# ScopeFoundry uv / Conda Field Test

Test the updated README workflow using the Git repository
`https://github.com/UBene/ScopeFoundry.git` instead of the `ScopeFoundry`
package resolved from PyPI.

## Test details

- [ ] Date:
- [ ] Existing Conda environment:
- [ ] Existing Project Folder:
- [ ] Test source: `https://github.com/UBene/ScopeFoundry.git`

## 1. Before migration

- [ ] Back up the existing Conda environment and Project Folder.
- [ ] Activate the Conda environment.
- [ ] Start the existing application.
- [ ] Test representative hardware.
- [ ] Run a short measurement and reopen the H5 file.

```text
Conda baseline:
```

## 2. Install uv and Python

Run the README command:

```sh
uv python install 3.14
```

- [ ] uv is installed.
- [ ] Python 3.14 is installed.

## 3. Start ScopeFoundry Tools

Run ScopeFoundry Tools from the Git repository source:

```sh
uv run --python 3.14 \
  --with "ScopeFoundry @ git+https://github.com/UBene/ScopeFoundry.git" \
  python -m ScopeFoundry tools
```

- [ ] Tools starts.
- [ ] The Git repository source is used.
- [ ] The Create Project source field defaults to `official-latest`.
- [ ] The source field accepts `https://github.com/UBene/ScopeFoundry.git`.

## 4. Test migration of the existing Conda project

Follow the README migration export commands:

```sh
conda activate <your_conda_environment>
conda env export --from-history --no-builds > environment.yml
conda list --from-history --export > conda-requirements.txt
```

Run `update-project` against the existing Project Folder and select the Git
repository source:

```sh
uv run --python 3.14 \
  --with "ScopeFoundry @ git+https://github.com/UBene/ScopeFoundry.git" \
  python -m ScopeFoundry update-project \
  --project-folder <your_project_folder> \
  --source https://github.com/UBene/ScopeFoundry.git
```

- [ ] Conda exports are created.
- [ ] The existing Project Folder is used.
- [ ] Reconciliation completes.
- [ ] `pyproject.toml` and `uv.lock` exist or remain valid.
- [ ] Existing application, hardware, and measurement files remain.
- [ ] Missing dependencies are added to the project as needed.
- [ ] `pyproject.toml` contains a Git dependency for ScopeFoundry.
- [ ] The dependency resolves to the Git repository source.

Repeat the update command once:

- [ ] Reconciliation is repeatable.
- [ ] No duplicate applications, Skills, launchers, or settings occur.

```text
Migration result:
Repeated update result:
Missing dependencies:
Unexpected behavior:
```

## 5. Test project creation

Run the command-line create-project command with the Git repository source:

```sh
uv run --python 3.14 \
  --with "ScopeFoundry @ git+https://github.com/UBene/ScopeFoundry.git" \
  python -m ScopeFoundry create-project \
  --project-folder your_project_folder \
  --app-name my_app \
  --source https://github.com/UBene/ScopeFoundry.git
```

- [ ] A new Project Folder is created.
- [ ] `my_app/app.py` exists.
- [ ] `pyproject.toml` and `uv.lock` exist.
- [ ] `pyproject.toml` contains a Git dependency for ScopeFoundry.
- [ ] The application imports the Git repository source.
- [ ] The application starts with the README-style command:

  ```sh
  cd your_project_folder
  uv run python my_app/app.py
  ```

## 6. Final check

- [ ] Existing Conda project still opens for rollback.
- [ ] Migrated project starts under uv.
- [ ] Hardware and representative measurement work.
- [ ] H5 save and reopen work.

| Check | Pass | Fail |
|---|---:|---:|
| Conda baseline | [ ] | [ ] |
| uv/Python 3.14 | [ ] | [ ] |
| Tools | [ ] | [ ] |
| Existing project migration | [ ] | [ ] |
| Existing project repeated reconciliation | [ ] | [ ] |
| New project creation | [ ] | [ ] |
| Hardware and H5 | [ ] | [ ] |

- [ ] PASS
- [ ] PASS WITH NOTES
- [ ] FAIL

Summary:

```text

```
