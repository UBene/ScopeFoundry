# ScopeFoundry

A Python platform for controlling custom laboratory experiments.

<http://www.scopefoundry.org>

## Python Requirements

* **Python 3.14** is recommended for new projects.
  (as of December 2026, not all dependencies support Python 3.15)
* Currently tested with Python 3.10, 3.13, and 3.14; earlier versions might
  still be compatible.

_Optional:_

* qtconsole
* pyqtdarktheme (for dark mode on windows 10 or lower)
* matplotlib

## Installation

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then install Python 3.14:

```sh
uv python install 3.14
```

We recommend [Visual Studio Code](https://code.visualstudio.com/) for editing
with AI integration. We further recommend Git version control, which can be
installed within VS Code.

## Creating a new Project

We recommend using ScopeFoundry Tools to create and manage a new project.

**Option A: ScopeFoundry Tools UI**

```sh
uv run --python 3.14 --with ScopeFoundry python -m ScopeFoundry create-project
```

**Option B: Create from a single command**

```sh
uv run --python 3.14 --with ScopeFoundry python -m ScopeFoundry create-project --project-folder <your_project_folder> --app-name my_app
```

Replace `your_project_folder` with the path to the Project Folder and
`my_app` with the name of your first Application.

## Updating an existing Project

If you have uv and your application shows **Preferences → Recommendations**, you
can update ScopeFoundry directly under **Advanced → ScopeFoundry
Tools → Project management → Update**.

Otherwise, update ScopeFoundry manually using the instructions below.

### If you use uv (recommended)

```sh
uv run --python 3.14 --with ScopeFoundry python -m ScopeFoundry update-project
```

Make sure your project is selected and press update.
This updates the direct ScopeFoundry requirement to the latest compatible
PyPI release, and reconciles the Project Folder.

### If you are using Conda

```sh
conda activate <your_conda_environment>
conda update scopefoundry
```

We still recommend migrating from Conda to uv for better integration with
ScopeFoundry Tools after updating to the latest release.

#### Migration from Conda

Install uv, do the same steps as updating using uv described above. Now you might be lacking the dependencies that you can get by running conda commands:

```sh
conda activate <your_conda_environment>
conda env export --from-history --no-builds > environment.yml
conda list --export > conda-requirements.txt
```

Then review and add the required package names to the existing `[project]`
`dependencies` list in `pyproject.toml`:

```toml
[project]
dependencies = [
    "your-pypi-package",
]
```


## Recommended Folder Structure

```bash
your_project_folder/
├── pyproject.toml                    # uv project configuration
├── uv.lock                           # Resolved dependencies
├── .python-version                   # Selected Python version
├── .scopefoundry/                    # Project-wide ScopeFoundry files
├── .agents/
│   └── skills/                       # Framework-synchronized and application skills
├── ScopeFoundryHW/
│   └── company1_model1/
│       ├── company1_model1_hw.py     # Hardware component
│       ├── company1_model1_dev.py    # Optional low-level utilities
│       ├── company1_model1_readout.py # Hardware-specific measurement
│       └── company1_model1_app.py
├── measurements/                     # Project-wide measurements
├── your_app/                         
│   ├── app.py                        # Application entry point
│   ├── app.scopefoundry              # Application configuration
│   └── measurements/
└── ScopeFoundryTools.X               # Platform-specific Tools launcher
```

Applications are placed in subfolders of the Project Folder. ScopeFoundry Tools
manages project-wide metadata under `.scopefoundry/`. The Application framework
manages `.scopefoundry` application configuration files. `.agents/skills/` contains
framework-synchronized Skills and may also contain Skills managed by the
Application developer.

A generated Application can usually be started with:

```sh
uv run python -m your_app.app
```

Starting with v2.5.0, a launcher can be generated under
**Preferences → Recommendations**.

## Analyze H5 data with Jupyter

With ScopeFoundry installed in a uv project, navigate to the folder containing
H5 files and run:

```sh
uv run python -m ScopeFoundry ipynb
```

`analyze_with_ipynb` generates convenience functions for loading data with
Python. See the
[analysis-with-Jupyter documentation](https://scopefoundry.org/docs/30_tips-and-tricks/analyze-with-ipynb/).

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

## For ScopeFoundry Core Developers

Core developers should fork the repository on [GitHub](https://github.com/ScopeFoundry/ScopeFoundry) and place the checkout alongside or inside the development Project Folder:

```bash
your_project_folder/
├── ScopeFoundry/
│   └── # ScopeFoundry framework source checkout
├── pyproject.toml
├── your_app/
└── ...
```

Starting with v2.5.0, Core developers can use the ScopeFoundry Tools `source`
option to link projects to their own GitHub fork.

The `source` value can be `official-latest`, a pinned PyPI release such as
`v2.5.0`, or a Git repository URL/local checkout. It also allows a project to
be created or updated from a non-official build with one command:

```sh
uv run --python 3.14 \
  --with "ScopeFoundry @ git+https://github.com/<YOUR_GH_USER_NAME>/ScopeFoundry.git" \
  python -m ScopeFoundry create-project \
  --project-folder <your_project_folder> \
  --app-name my_app \
  --source https://github.com/<YOUR_GH_USER_NAME>/ScopeFoundry.git
```

To test an explicitly packaged GitHub release, pass the direct release asset
URL instead:

```sh
python -m ScopeFoundry update-project \
  --project-folder <your_project_folder> \
  --source https://github.com/UBene/ScopeFoundry/releases/download/v2.5.0.dev2/scopefoundry-2.5.0.dev2-py3-none-any.whl
```

See the
[core development instructions](https://scopefoundry.org/docs/1000_core-development/#contribute).

## Documentation

See <http://www.scopefoundry.org>