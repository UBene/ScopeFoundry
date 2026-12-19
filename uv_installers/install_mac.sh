#!/bin/bash
set -e

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  source "$HOME/.local/bin/env"
fi

if [ ! -d "/Applications/Visual Studio Code.app" ]; then
  read -r -p "Install Visual Studio Code? [y/N]: " INSTALL_VSCODE
  if [[ "$INSTALL_VSCODE" =~ ^[Yy]$ ]]; then
    curl -L "https://visualstudio.com" -o /tmp/vscode.zip
    unzip -q /tmp/vscode.zip -d /Applications
    rm /tmp/vscode.zip
  fi
fi

exec uv run --with ScopeFoundry python -m ScopeFoundry tools
