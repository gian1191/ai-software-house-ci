#!/bin/sh
# Attiva gli hook versionati in tools/git-hooks per questo repo (e i suoi worktree).
cd "$(dirname "$0")/.." || exit 1
chmod +x tools/git-hooks/*
git config core.hooksPath tools/git-hooks
echo "Hook attivati: tools/git-hooks (pre-push protegge main e sviluppo)."
