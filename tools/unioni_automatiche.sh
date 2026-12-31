#!/usr/bin/env bash
# Lanciato da launchd ogni 25 minuti. Nessun Claude, nessun token.
# Se il land su main è libero e la casa non sta lavorando, lancia in ordine:
#   1) revisione-pr211.sh   (solo se la PR 211 è ancora aperta)
#   2) allinea-tutto.sh     (PR della casa una alla volta; si ferma se Sonar peggiora)
# Se un passo si ferma scrive STOP-UNIONI.txt e NON riprova da solo: lo cancelli tu dopo aver letto il motivo.
# La casa è quella in cui sta questo script, su Mac e su Linux (ordine O04d). Da una cartella di lavoro vale la casa vera.
qui="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if comune="$(git -C "$qui" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then R="$(dirname "$comune")"; else R="$qui"; fi
cd "$R" || exit 1
PY="$R/.venv/bin/python"
D=runs/cotti-ordini
LOG=$D/unioni-automatiche.log
STOP=$D/STOP-UNIONI.txt
LOCK="${UNIONI_LOCK:-/tmp/unioni-automatiche.lock}"  # UNIONI_LOCK: solo per i test, per non toccare il lock vero
say(){ echo "$(date '+%F %T') $*" >> "$LOG"; }
notifica(){ "$HOME/.house-notify/shim/osascript" -e "display notification \"$1\" with title \"Casa: unioni\"" >/dev/null 2>&1 || true
  [[ -z "${UNIONI_LOCK:-}" && -x "$HOME/.house-notify/telegram_notifica.py" ]] && "$HOME/.house-notify/telegram_notifica.py" invia "Casa: unioni" "$1" >/dev/null 2>&1 || true
  # fuori dal Mac quegli attrezzi non ci sono: l'avviso lo manda il progetto, e se non parte lo si scrive
  if [[ "$(uname)" != Darwin && ! -x "$HOME/.house-notify/telegram_notifica.py" && -x "$PY" ]]; then
    "$PY" -m tools.telegram_notifica invia "Casa: unioni" "$1" >/dev/null 2>&1 ||
      say "avviso non mandato: controlla le due chiavi di Telegram in ~/.config/ai-software-house/ambiente.env"
  fi
}
PREFISSO="${UNIONI_PREFISSO-/opt/homebrew/bin:/usr/local/bin}"  # UNIONI_PREFISSO: solo per i test (comandi finti davanti a tutto)
[[ -n "$PREFISSO" ]] && export PATH="$PREFISSO:$PATH"

# O15: l'interruttore di emergenza, la stessa regola di tools/ferma_tutto.py (qui a mano: vale anche se Python non parte).
casa_ferma() {
  local foglio="$1/ferma-tutto.txt"
  [[ -e "$foglio" || -L "$foglio" ]] || return 1
  [[ ! "$(cat "$foglio" 2>/dev/null)" =~ ^[[:space:]]*[Aa][Cc][Cc][Ee][Ss][Oo][[:space:]]*$ ]]
}
if casa_ferma runs; then say "casa ferma dall'interruttore di emergenza: non unisco niente"; exit 0; fi
# Senza gli attrezzi della casa lo script girerebbe a vuoto senza dirlo: lo scrive nel registro del computer e si ferma.
if [[ ! -f "$D/stato-land.sh" ]]; then
  [[ -x "$PY" ]] || PY=python3
  registri="$("$PY" -m tools.sistema registri)" || exit 1
  echo "$(date '+%F %T') Non posso unire: manca $R/$D/stato-land.sh (è un attrezzo della casa, sta in runs/cotti-ordini)." >> "$registri/ai-software-house-unioni.log"
  exit 1
fi

if [[ -f "$STOP" ]]; then
  eta=$(( $(date +%s) - $(if [[ "$(uname)" = Darwin ]]; then stat -f %m "$STOP"; else stat -c %Y "$STOP"; fi) ))
  tent=$(cat "$D/stop-tentativi.txt" 2>/dev/null || echo 0)
  if [[ "$eta" -ge 3600 && "$tent" -lt 3 ]]; then
    echo $((tent+1)) > "$D/stop-tentativi.txt"
    say "stop vecchio di $((eta/60)) minuti: lo tolgo e riprovo (tentativo $((tent+1)) di 3)"
    rm -f "$STOP"
  else
    say "fermo: c'è $STOP ($(head -1 "$STOP"))"
    echo "$(date '+%F %T') FERMO: $(head -1 "$STOP")" > "$D/unioni-stato.txt"
    exit 0
  fi
fi
mkdir "$LOCK" 2>/dev/null || { say "già in corso, salto"; exit 0; }
trap 'rmdir "$LOCK"' EXIT

stato="$(bash $D/stato-land.sh | sed -n 2p | cut -d: -f1)"
[[ "$stato" = "LIBERO" ]] || { say "land occupato, riprovo dopo"; exit 0; }
pgrep -f "start_house.py" >/dev/null && { say "la casa sta lavorando, riprovo dopo"; exit 0; }
gh auth status >/dev/null 2>&1 || { say "gh non collegato, salto"; exit 0; }

[[ -x "$PY" ]] || say "manca .venv in $R: i passi in Python di questo giro saltano"

fermo(){ echo "$1" > "$STOP"; say "FERMO: $1"; notifica "Fermo: $1"; exit 1; }

# 1) PR 211
if [[ -f $D/revisione-pr211.sh ]] && [[ "$(gh pr view 211 --json state --jq .state 2>/dev/null)" = "OPEN" ]]; then
  say "lancio revisione-pr211.sh"
  bash $D/revisione-pr211.sh >> "$LOG" 2>&1 || fermo "revisione-pr211.sh fermo, leggi $D/revisione-pr211-stato.txt"
  notifica "PR 211 unita in main."
fi

# 2) PR della casa
if [[ -f $D/allinea-tutto.sh ]]; then
  aperte="$(gh pr list --state open --limit 100 --json number --jq length 2>/dev/null || echo 0)"
  if [[ "${aperte:-0}" -gt 0 ]]; then
    say "lancio allinea-tutto.sh ($aperte PR aperte)"
    cp $D/fila.txt $D/fila.prima-unioni.txt 2>/dev/null
    bash $D/allinea-tutto.sh >> "$LOG" 2>&1
    # i «rilavora-pr-N» appena accodati che rifanno un lavoro già in fila si tolgono subito
    .venv/bin/python -m tools.rifacimento_doppio $D $D/fila.prima-unioni.txt >> "$LOG" 2>&1 || true
    # «PR 211 o la casa ancora al lavoro» non è un guasto: come sopra, riprovo al prossimo giro, niente STOP-UNIONI.txt
    if tail -1 $D/allinea-tutto-stato.txt 2>/dev/null | grep -q "casa ancora al lavoro"; then
      say "allinea-tutto: la casa sta lavorando, riprovo dopo"; exit 0
    fi
    ultima="$(tail -1 $D/allinea-pr-stato.txt 2>/dev/null)"
    case "$ultima" in
      *FERMO*) fermo "allinea-pr: $ultima";;
      *FINITO*) notifica "PR della casa allineate.";;
    esac
    [[ -f $D/allinea-tutto-stato.txt ]] && tail -1 $D/allinea-tutto-stato.txt | grep -q FERMO && fermo "allinea-tutto: $(tail -1 $D/allinea-tutto-stato.txt)"
  fi
fi

# 2b) sblocca gli ordini in attesa le cui dipendenze sono ora in main
.venv/bin/python -m tools.sblocca_attese >> "$LOG" 2>&1 || true

# 2c) rami locali ai/<tema> in coda: revisione firmata + land, uno alla volta
if [[ -f tools/rami_locali_pubblica.sh ]]; then
  say "lancio rami_locali_pubblica.sh"
  bash tools/rami_locali_pubblica.sh >> "$LOG" 2>&1
fi

# 2d) smistatore: rimette in fila gli ordini bocciati una volta sola (al massimo 2 per giro) e scrive il rapporto
.venv/bin/python -m tools.smistatore_sessioni >> "$LOG" 2>&1 || true
# ordini archiviati: destino da soli (copia di sicurezza prima di spostare)
.venv/bin/python -m tools.archivio_ordini_giro >> "$LOG" 2>&1 || true

# 2e) ordini fermi («non pronti» / esito non registrato): superati archiviati, gli altri rimessi in fila (max 2 per giro)
.venv/bin/python -m tools.ordini_fermi >> "$LOG" 2>&1 || true

say "giro finito"
