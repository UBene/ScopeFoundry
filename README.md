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

uv is the recommended Python environment and package manager for new
ScopeFoundry projects.

If you are porting from ScopeFoundry 2.4.0 or lower, back up `your_project_folder`
before migration. ScopeFoundry migration snapshots contain only selected
manifest and dependency text; they are not a full-project backup.

### Windows installer

For Windows, the ScopeFoundry installer is the recommended entry point. Download
the latest installer and run it:

<https://github.com/ScopeFoundry/ScopeFoundry/releases/latest/download/ScopeFoundry-Setup.exe>

The installer creates or selects a Project Folder, prepares uv and Python,
and then hands create or update operations to ScopeFoundry Tools or the
ScopeFoundry project commands.

We recommend [Visual Studio Code](https://code.visualstudio.com/download) for
code editing and AI-assisted development extensions.

### Installer equivalent

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) if it is
not already available, then run one of the public ScopeFoundry project commands:

To create a new Project Folder

```sh
uv run --with ScopeFoundry python -m ScopeFoundry create-project \
  --project-folder your_project_folder --python 3.14 --app-name your_app
```

To update an existing uv-managed Project Folder:

```sh
uv run --with ScopeFoundry python -m ScopeFoundry update-project \
  --project-folder your_project_folder
```

ScopeFoundry Tools performs uv environment mutations and Project Folder
reconciliation. The low-level operations remain available as implementation
details, but project commands are the supported entry points.

Git and Visual Studio Code are optional for project use.

## Legacy (pip/anaconda)

Anaconda and pip are legacy installation paths. ScopeFoundry migration support
can set up uv for an existing project and offers import, manual export, or
continue-without-migration choices. Back up the complete Project Folder before
starting migration.

### If you already have all the requirements

```sh
pip install scopefoundry
```

### Starting from scratch with Anaconda

1. Download and install the [Miniconda](https://www.anaconda.com/download/success) Python distribution.
2. Create an environment with the required dependencies. In the `anaconda(3) prompt`, run:
    ```sh
    conda create -n scopefoundry python=3.13
    ```
    ```sh
    conda activate scopefoundry
    ```
3. To install `scopefoundry`:
    ```sh
    pip install pyqt6 qtconsole pyqtdarktheme matplotlib scopefoundry
    ```

    *`qtconsole`, `matplotlib`, and `pyqtdarktheme` are optional.*


### Legacy upgrade

```sh
# conda activate scopefoundry
pip install --upgrade scopefoundry
```

## Getting Started

After installation, open or navigate to `your_project_folder`, then start
ScopeFoundry Tools:

```sh
uv run python -m ScopeFoundry tools
```

This will provide tools to create an initial ScopeFoundry App along with templates to develop hardware and add measurement components.

The Project Folder launcher created by ScopeFoundry Tools can also start Tools
with the Project Folder already selected. To create or reconcile a Project
Folder directly:

```sh
uv run python -m ScopeFoundry create-project --project-folder your_project_folder
```

[More details](https://scopefoundry.org/docs/1_getting-started/)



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