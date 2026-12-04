#!/usr/bin/env bash
# Ufficio virtuale sempre acceso: lo registra come servizio di macOS (LaunchAgent), così parte
# da solo all'accesso al Mac, si riavvia se si chiude e basta aprire http://127.0.0.1:3002.
# Se la porta è occupata (per esempio da un ufficio lanciato a mano) aspetta che si liberi.
#
#   tools/office_service.sh install     # attiva (eventuale --project NOME per seguire un solo progetto)
#   tools/office_service.sh uninstall   # disattiva e rimuove
#   tools/office_service.sh status      # è acceso?

set -e
HOUSE="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"  # vale anche se lo lanci con zsh
LABEL="com.ai-software-house.office"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/ai-software-house-office.log"
URL="http://127.0.0.1:3002"

case "$1" in
  install)
    extra=""
    if [[ "$2" == "--project" && -n "$3" ]]; then
      extra="<string>--project</string><string>$3</string>"
    fi
    mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
    cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$HOUSE/.venv/bin/python</string><string>-m</string><string>tools.visual_office</string><string>--wait-port</string>$extra</array>
  <key>EnvironmentVariables</key><dict><key>PYTHONUNBUFFERED</key><string>1</string></dict>
  <key>WorkingDirectory</key><string>$HOUSE</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
EOF
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    launchctl bootstrap "gui/$(id -u)" "$PLIST"
    echo "🏢 Ufficio attivo: parte da solo a ogni accesso. Apri $URL"
    ;;
  uninstall)
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
    echo "Ufficio disattivato."
    ;;
  status)
    if count=$(curl -fsS "$URL/api/sessions" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d), sum(s["status"] in ("in corso","errore","ferma?") for s in d))'); then
      echo "✅ Ufficio acceso su $URL · sessioni: ${count% *} (attive: ${count#* })"
    else
      echo "⛔ Ufficio spento (log: $LOG)"
    fi
    launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -E "^\s*(runs|last exit code) =" | sed 's/^[[:space:]]*/   servizio: /'
    ;;
  *)
    echo "Uso: $0 install [--project NOME] | uninstall | status"
    exit 1
    ;;
esac
