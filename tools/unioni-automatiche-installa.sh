#!/usr/bin/env bash
# Una volta sola, da Terminale:  bash tools/unioni-automatiche-installa.sh
# Per toglierlo:                 bash tools/unioni-automatiche-installa.sh togli
# Attiva un job launchd ogni 25 minuti che lancia tools/unioni_automatiche.sh. Non usa Claude.
D="$HOME/Library/LaunchAgents/com.ai-software-house.unioni-automatiche.plist"
if [[ "${1:-}" = "togli" ]]; then launchctl bootout "gui/$(id -u)" "$D" 2>/dev/null; rm -f "$D"; echo "Unioni automatiche tolte."; exit 0; fi
S="$HOME/Ai-Software-House/tools/unioni_automatiche.sh"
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
