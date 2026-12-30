#!/usr/bin/env bash
# Needs git and the GitHub CLI (run `gh auth login` first).
set -euo pipefail
cd "$(dirname "$0")/.."
git init -b main
git add .
git commit -m "Initial project structure"
gh repo create similar-case-detection --private --source=. --push
