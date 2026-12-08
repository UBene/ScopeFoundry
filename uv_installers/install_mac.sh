#!/bin/bash
# TODO: chmod +x setup_app.sh
set -e  # Exit immediately if any command fails

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  source "$HOME/.local/bin/env"
fi

if [ ! -f pyproject.toml ]; then
    echo "Initializing project with Python 3.14..."
    uv init --python 3.14 --no-package
fi

echo "Adding ScopeFoundry..."
# Development version of ScopeFoundry
# uv add ../scopefoundry/ScopeFoundry/dist/scopefoundry-2.4.0-py3-none-any.whl

# ScopeFoundry 3.4.0 - 3.4.+ will not need PyQt6
uv add PyQt6
uv add ScopeFoundry
# uv sync --upgrade-package ScopeFoundry

echo "Initializing ScopeFoundry..."
uv run python -m ScopeFoundry init
echo "Synchronizing ScopeFoundry Skills..."
uv run python -m ScopeFoundry update-skills
rm -f README.md
rm -rf src

# run the app in another terminal
osascript -e "tell application \"Terminal\"
  activate
  do script \"cd '$PWD' && uv run python fancy_app.py\"
end tell"


# Ask to install vs code if not installed
if [ ! -d "/Applications/Visual Studio Code.app" ]; then
  if osascript -e 'display dialog "Visual Studio Code is not installed. Would you like to install it now - (Recommended for your app development?" buttons {"Cancel", "Install"} default button "Install"' >/dev/null 2>&1; then
    curl -L "https://visualstudio.com" -o /tmp/vscode.zip
    unzip -q /tmp/vscode.zip -d /Applications
    rm /tmp/vscode.zip
  fi
    cat << 'EOF' >> ~/.zprofile
    export PATH="$PATH:/Applications/Visual Studio Code.app/Contents/Resources/app/bin"
    EOF
    source ~/.zprofile
fi