#!/usr/bin/env bash
# Installa (o toglie con "togli") la pulizia tutta (rami, PR e sessioni superate) ogni 30 minuti con launchd.
# Gira con gh e git del Mac, senza Claude. Cosa fa si legge in runs/pulizia-automatica.log.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="$(dirname "$(git -C "$HERE" rev-parse --path-format=absolute --git-common-dir)")"
DEST="$HOME/Library/LaunchAgents/com.ai-software-house.pulizia.plist"
if [[ "${1:-}" == "togli" ]]; then
  launchctl bootout "gui/$(id -u)" "$DEST" 2>/dev/null || true
  rm -f "$DEST"; echo "Pulizia tutta tolta."; exit 0
fi
sed -e "s#__RADICE__#$ROOT#g" -e "s#__HOME__#$HOME#g" "$HERE/tools/pulizia_tutta.plist.esempio" > "$DEST"
launchctl bootout "gui/$(id -u)" "$DEST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$DEST"
echo "Pulizia tutta installata: parte ora e poi ogni 30 minuti. Registro: $ROOT/runs/pulizia-automatica.log"
