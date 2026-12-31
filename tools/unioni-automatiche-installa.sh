#!/usr/bin/env bash
# Una volta sola, da Terminale:  bash tools/unioni-automatiche-installa.sh
# Per toglierlo:                 bash tools/unioni-automatiche-installa.sh togli
# Attiva un job launchd ogni 25 minuti che lancia tools/unioni_automatiche.sh. Non usa Claude.
if ! command -v launchctl >/dev/null 2>&1; then  # solo-mac: ok (questo comando è solo del Mac)
  echo "Questo comando è solo per il Mac. Qui usa: tools/servizi_installa.sh installa"; exit 1
fi
D="$HOME/Library/LaunchAgents/com.ai-software-house.unioni-automatiche.plist"
if [[ "${1:-}" = "togli" ]]; then launchctl bootout "gui/$(id -u)" "$D" 2>/dev/null; rm -f "$D"; echo "Unioni automatiche tolte."; exit 0; fi
# La casa è quella in cui sta questo script; da una cartella di lavoro vale la casa vera.
qui="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if comune="$(git -C "$qui" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then qui="$(dirname "$comune")"; fi
S="$qui/tools/unioni_automatiche.sh"
[[ -f "$S" ]] || { echo "Manca $S: prima porta in main questo lavoro."; exit 1; }
mkdir -p "$HOME/Library/LaunchAgents"
cat > "$D" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>Label</key><string>com.ai-software-house.unioni-automatiche</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$S</string></array>
<key>StartInterval</key><integer>1500</integer>
<key>RunAtLoad</key><true/>
</dict></plist>
PL
launchctl bootout "gui/$(id -u)" "$D" 2>/dev/null
launchctl bootstrap "gui/$(id -u)" "$D" && echo "Attivo: controlla ogni 25 minuti. Registro: runs/cotti-ordini/unioni-automatiche.log"
