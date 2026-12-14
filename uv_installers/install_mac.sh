#!/bin/bash
set -e

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  source "$HOME/.local/bin/env"
fi

PROJECT_FOLDER="${SCOPEFOUNDRY_PROJECT_FOLDER:-$PWD}"
read -r -p "Create a new Project Folder or update an existing one? [create/update]: " WORKFLOW
read -r -p "Project Folder [$PROJECT_FOLDER]: " SELECTED_FOLDER
PROJECT_FOLDER="${SELECTED_FOLDER:-$PROJECT_FOLDER}"

case "$WORKFLOW" in
  create)
    mkdir -p "$PROJECT_FOLDER"
    uv run --with ScopeFoundry python -m ScopeFoundry create-project \
      --project-folder "$PROJECT_FOLDER" \
      --python "${SCOPEFOUNDRY_PYTHON:-3.14}"
    ;;
  update)
    uv run --with ScopeFoundry python -m ScopeFoundry update-project \
      --project-folder "$PROJECT_FOLDER"
    ;;
  *)
    echo "Invalid workflow: choose create or update" >&2
    exit 2
    ;;
esac

if [ ! -d "/Applications/Visual Studio Code.app" ]; then
  read -r -p "Install Visual Studio Code? [y/N]: " INSTALL_VSCODE
  if [[ "$INSTALL_VSCODE" =~ ^[Yy]$ ]]; then
    curl -L "https://visualstudio.com" -o /tmp/vscode.zip
    unzip -q /tmp/vscode.zip -d /Applications
    rm /tmp/vscode.zip
  fi
fi
