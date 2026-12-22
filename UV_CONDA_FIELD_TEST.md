# ScopeFoundry uv / Conda Field Test

Test the updated README workflow using the packaged ScopeFoundry GitHub release
`v2.5.0.dev5` instead of the `ScopeFoundry` package resolved from PyPI.

## Test details

- [x] Date:
- [x] Existing Conda environment:
- [x] Existing Project Folder:
- [x] Test source: `https://github.com/UBene/ScopeFoundry/releases/download/v2.5.0.dev5/scopefoundry-2.5.0.dev5-py3-none-any.whl`
- [x] Test release: `v2.5.0.dev5`

## 1. Before migration

- [x] Back up the existing Conda environment and Project Folder.
- [x] Activate the Conda environment.
- [x] Start the existing application.
- [x] Test representative hardware.
- [x] Run a short measurement and reopen the H5 file.

```text
Conda baseline:
```

## 2. Install uv and Python

Run the README command:

```sh
uv python install 3.14
```

- [x] uv is installed.
- [x] Python 3.14 is installed.

## 3. Start ScopeFoundry Tools

Run ScopeFoundry Tools from the packaged GitHub release:

```sh
uv run --python 3.14 \
  --with "ScopeFoundry @ https://github.com/UBene/ScopeFoundry/releases/download/v2.5.0.dev5/scopefoundry-2.5.0.dev5-py3-none-any.whl" \
  python -m ScopeFoundry tools
```

- [x] Tools starts.
- [x] The `v2.5.0.dev5` packaged release is used.
- [x] The Create Project source field defaults to `official-latest`.
- [x] The source field accepts the direct GitHub release wheel URL.
- [x] The packaged wheel version is `2.5.0.dev5`.

## 4. Test migration of the existing Conda project

Follow the README migration export commands:

```sh
conda activate <your_conda_environment>
conda env export --from-history --no-builds > environment.yml
conda list --from-history --export > conda-requirements.txt
```

Run `update-project` against the existing Project Folder and select the
direct `v2.5.0.dev5` GitHub release wheel:

```sh
uv run --python 3.14 \
  --with "ScopeFoundry @ https://github.com/UBene/ScopeFoundry/releases/download/v2.5.0.dev5/scopefoundry-2.5.0.dev5-py3-none-any.whl" \
  python -m ScopeFoundry update-project \
  --project-folder <your_project_folder> \
  --source https://github.com/UBene/ScopeFoundry/releases/download/v2.5.0.dev5/scopefoundry-2.5.0.dev5-py3-none-any.whl
```

- [x] Conda exports are created.
- [x] The existing Project Folder is used.
- [x] Reconciliation completes.
- [x] `pyproject.toml` and `uv.lock` exist or remain valid.
- [x] Existing application, hardware, and measurement files remain.
- [x] Missing dependencies are added to the project as needed.
- [x] `pyproject.toml` contains a direct ScopeFoundry release-wheel dependency.
- [x] The dependency resolves to the `v2.5.0.dev5` GitHub release asset.

Repeat the update command once:

- [ ] Reconciliation is repeatable.
- [x] No duplicate applications, Skills, launchers, or settings occur.

```text
Migration result: conda list --from-history --export > conda-requirements.txt should no have --from-history arg
Repeated update result:
once .venv exist but no py
Missing dependencies:
Unexpected behavior:
```

## 5. Test project creation

Run the command-line create-project command with the direct
`v2.5.0.dev5` GitHub release wheel:

```sh
uv run --python 3.14 `
  --with "ScopeFoundry @ https://github.com/UBene/ScopeFoundry/releases/download/v2.5.0.dev5/scopefoundry-2.5.0.dev5-py3-none-any.whl" `
  python -m ScopeFoundry create-project ` 
  --project-folder C:\Users\Q-lab\scopefoundry `
  --app-name my_app `
  --source https://github.com/UBene/ScopeFoundry/releases/download/v2.5.0.dev5/scopefoundry-2.5.0.dev5-py3-none-any.whl
```

- [x] A new Project Folder is created.
- [x] `my_app/app.py` exists.
- [x] `pyproject.toml` and `uv.lock` exist.
- [x] `pyproject.toml` contains a direct ScopeFoundry release-wheel dependency.
- [x] The application imports code from the packaged `v2.5.0.dev5` release.
- [ ] The application starts with the README-style command:

  ```sh
  cd your_project_folder
  uv run python my_app/app.py
  ```

## 6. Final check

- [x] Existing Conda project still opens for rollback.
- [x] Migrated project starts under uv.
- [x] Hardware and representative measurement work.
- [x] H5 save and reopen work.

| Check | Pass | Fail |
|---|---:|---:|
| Conda baseline | [ x] | [ ] |
| uv/Python 3.14 | [x ] | [ ] |
| Tools | [x ] | [ ] |
| Existing project migration | [ ] | [ ] |
| Existing project repeated reconciliation | [ ] | [ x] |
| New project creation | [x ] | [ ] |
| Hardware and H5 | [x ] | [ ] |

- [ ] PASS
- [x] PASS WITH NOTES
- [ ] FAIL

Summary:

```text
uv run --python 3.14 \
  --with "ScopeFoundry @ https://github.com/UBene/ScopeFoundry/releases/download/v2.5.0.dev5/scopefoundry-2.5.0.dev5-py3-none-any.whl" \
  python -m ScopeFoundry update-project \
  --project-folder <your_project_folder> \
  --source https://github.com/UBene/ScopeFoundry/releases/download/v2.5.0.dev5/scopefoundry-2.5.0.dev5-py3-none-any.whl

fails when there is already a venv, maybe --clear should be used somewhere

when a new app is created it should try to create the launcher and shortcut

some commands are different for windows, in particular new line characters and chaining two commands togeter in one line with ampersand
