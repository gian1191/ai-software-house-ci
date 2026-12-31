#!/usr/bin/env bash
# Pubblica nel ramo base i rami locali ai/<tema> della casa in coda: revisione firmata + land, uno alla volta.
# G63: solo quelli della casa (tools/rami_locali.py, «della_casa»). I lavori delle sessioni entrano con una richiesta.
# Stato in parole semplici: runs/cotti-ordini/rami-stato.txt. Rami messi da parte: rami-da-rivedere.txt.
R="${CASA_RADICE:-$HOME/Ai-Software-House}"; cd "$R" || exit 1
D=runs/cotti-ordini
S=$D/rami-stato.txt
RIV=$D/rami-da-rivedere.txt
TENT=$D/rami-tentativi.txt
PY="$R/.venv/bin/python"
say(){ echo "$(date '+%F %T') $*" >> "$S"; }
# G63: prima si guarda se land direbbe no a tutti, poi si chiama il Revisore: niente chiamate né avvisi a vuoto.
if [[ -n "${CLAUDECODE:-}${CLAUDE_CODE_ENTRYPOINT:-}" ]]; then say "ferma: lanciato da una sessione di Claude, il giro è solo della casa"; exit 0; fi
# O15: l'interruttore di emergenza, la stessa regola di tools/ferma_tutto.py (qui a mano: vale anche se Python non parte).
casa_ferma() {
  local foglio="$1/ferma-tutto.txt"
  [[ -e "$foglio" || -L "$foglio" ]] || return 1
  [[ ! "$(cat "$foglio" 2>/dev/null)" =~ ^[[:space:]]*[Aa][Cc][Cc][Ee][Ss][Oo][[:space:]]*$ ]]
}
if casa_ferma runs; then say "ferma: casa ferma dall'interruttore di emergenza"; exit 0; fi
if [[ -f runs/sonar-blocco.txt && "${SONAR_CORREZIONE:-0}" != 1 ]]; then say "ferma: Sonar è peggiorato (runs/sonar-blocco.txt), riprovo al prossimo giro"; exit 0; fi
git fetch -q origin
# G26: un ramo dal nome non valido (ai/--help) non va né dal Revisore né a land: si mette da parte con il motivo.
for T in $("$PY" -m tools.rami_locali --non-validi); do
  grep -qxF -- "$T" "$RIV" 2>/dev/null && continue
  printf '# ai/%s: nome del ramo non valido\n%s\n' "$T" "$T" >> "$RIV"
  say "ai/$T: nome del ramo non valido, messo in rami-da-rivedere.txt senza chiamare il Revisore"
done
ALTRI="$("$PY" -m tools.rami_locali --lasciati | tr '\n' ' ')"
[[ -z "$ALTRI" ]] || say "non sono lavori della casa, li lascio alle richieste: ${ALTRI% }"
for T in $("$PY" -m tools.rami_locali); do
  grep -qxF -- "$T" "$RIV" 2>/dev/null && { say "$T: già in rami-da-rivedere.txt, salto"; continue; }
  if casa_ferma runs; then say "ferma: casa ferma dall'interruttore di emergenza"; exit 0; fi
  pgrep -f "start_house.py" >/dev/null && { say "ferma: la casa sta lavorando, riprovo al prossimo giro"; exit 0; }
  say "$T: avvio la revisione firmata"
  # B88: il Revisore è sempre quello della casa ($R, python -P), mai la copia che il lavoro porta in work/$T.
  (cd "$R" && PYTHONPATH="$R" "$PY" -P -m tools.revisore_cli --richiesta "Revisione del ramo locale $T" -- "$T") >>"$S" 2>&1 || { say "$T: il Revisore non ha approvato, messo in rami-da-rivedere.txt"; echo "$T" >> "$RIV"; continue; }
  if ! tools/session_sync.sh land "$T" >>"$S" 2>&1; then
    K=$(grep -c "^$T$" "$TENT" 2>/dev/null); echo "$T" >> "$TENT"
    [[ "${K:-0}" -ge 2 ]] && { echo "$T" >> "$RIV"; say "$T: pubblicazione fallita 3 volte, messo in rami-da-rivedere.txt"; } || say "$T: pubblicazione non riuscita, riprovo al prossimo giro"
    continue
  fi
  tools/session_sync.sh finish "$T" >>"$S" 2>&1
  say "$T: pubblicato in main"
done
say "giro rami finito"
