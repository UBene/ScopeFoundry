# ScopeFoundry

A Python platform for controlling custom laboratory experiments.

<http://www.scopefoundry.org>

## Python Requirements

* Currently tested with Python 3.10, 3.13, and 3.14.
* Python 3.14 is recommended for new projects.

_Optional:_

* qtconsole
* pyqtdarktheme (for dark mode on windows 10 or lower)
* matplotlib

## Installation

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then
install Python 3.14:

```sh
uv python install 3.14
```

Start ScopeFoundry Tools:

```sh
uv run --python 3.14 --with ScopeFoundry python -m ScopeFoundry tools
```

Create a new uv-managed Project Folder and Application. With no options, this
creates `~/my_scopefoundry/my_app/app.py`:

```sh
uv run --python 3.14 --with ScopeFoundry python -m ScopeFoundry create-project
```

Update an existing Project Folder:

```sh
uv run --with ScopeFoundry python -m ScopeFoundry update-project \
  --project-folder your_project_folder
```

Visual Studio Code and Git are optional. ScopeFoundry Tools also provides
project creation and update operations through its interface.

## Manual migration from Conda

ScopeFoundry does not migrate Conda environments automatically. Back up the
complete Project Folder, export the environment for review, create the uv
project, and add dependencies explicitly:

```sh
conda env export --from-history --no-builds > environment.yml
conda list --export > conda-requirements.txt
uv init --bare --python 3.14 --no-readme --vcs git
uv add ScopeFoundry
uv sync
```

Review `pyproject.toml` and `uv.lock`, then run and test representative
applications and hardware. Keep the backup until migration is verified.



## Recommended Folder Structure

```bash
your_project_folder/
├── pyproject.toml                    # uv project and dependency state
├── uv.lock                           # uv dependency lock
├── .scopefoundry/                    # Project metadata managed by ScopeFoundry
├── .agents/
│   └── skills/                       # Framework-synchronized and app-owned Skills
├── ScopeFoundryHW/
│   └── company1_model1/
│       ├── company1_model1_hw.py
│       ├── company1_model1_dev.py
│       └── company1_model1_test_app.py
├── measurements/
│   └── your_measurement_1.py
└── your_app/                         # Application implementation directory
    ├── app.py                        # Generated Application entry point
    └── app.scopefoundry              # Framework-managed Application configuration
```

Applications are placed in subfolders of the Project Folder. ScopeFoundry Tools
manages project-wide metadata under `.scopefoundry/`. The Application framework
manages `app.scopefoundry`, including Application association and configuration
information. `.agents/skills/` contains framework-synchronized Skills and may also
contain Skills managed by the application developer.

A generated Application can usually be started with:

```sh
uv run python your_app/app.py
```

Applications whose entry points differ should use the launch command provided by
ScopeFoundry Tools.

## For ScopeFoundry Core Developers

Normal applications do not need a ScopeFoundry source checkout. Core developers
should fork the repository on [GitHub](https://github.com/ScopeFoundry/ScopeFoundry)
and place the checkout alongside or inside the development Project Folder:

```bash
your_project_folder/
├── ScopeFoundry/
│   └── # ScopeFoundry framework source checkout
├── pyproject.toml
└── your_app/
```

Additions to ScopeFoundry are welcome. See [instructions here](https://scopefoundry.org/docs/1000_core-development/#contribute)

Maintainer
----------

Edward S. Barnard <esbarnard@lbl.gov>

## Contributors

* Benedikt Ursprung
* Nick Borys
* Jonas Zipfel
* Frank Ogletree
* Clarice Aiello
* Hao Wu
* Alan Buckley
* Peter Ercius
* Mark Hager


## Analyze h5 with Jupyter

With ScopeFoundry installed, you can navigate to your folder with h5 files and:

```sh
python -m ScopeFoundry ipynb
```

`analyze_with_ipynb` will generate convenience functions to load data with Python. For details [see here](https://scopefoundry.org/docs/30_tips-and-tricks/analyze-with-ipynb/).

## Documentation

See <http://www.scopefoundry.org>