#!/usr/bin/env bash
# Ordine O04b: consegna al portiere di questo computer i servizi scritti in tools/servizi_elenco.py
# (launchd sul Mac, systemd in modalità utente su Linux). I tre script di prima restano come sono.
#
#   tools/servizi_installa.sh installa   # scrive i file e accende
#   tools/servizi_installa.sh togli      # spegne e toglie i suoi file
#   tools/servizi_installa.sh stato      # esce 0 solo se sono accesi tutti quelli di cui si parla
#
# In fondo si può dire quali, uno o più fra: ufficio pulizia unioni (ordine O48). Gli altri non si toccano.
#   tools/servizi_installa.sh installa ufficio
# Senza scelta: sul Mac tutti e tre, come sempre; su Oracle «installa» non accende niente e lo dice. Finché la casa
# lavora sul Mac (runs/testimone.txt), su Oracle pulizia e unioni si rifiutano. Lo decide tools/servizi_elenco.py.
#
# Con «clone» in fondo (ordine O20) vale solo per il servizio che tiene aggiornata la copia su Oracle: gli altri tre
# restano spenti finché lì la casa dorme. Con «giri» (ordine O24) vale solo per il servizio che lancia i giri pubblici.
# Con «prove» (ordine O26) vale solo per il servizio che fa la prova di unione delle richieste pronte, sempre su Oracle.
# Con «checklist» (ordine O35) vale solo per il servizio che manda la checklist su Telegram: si accende su un computer solo.
# Con «sessioni» (ordine O36) vale solo per il servizio che apre le sessioni di Claude: per ora solo sul Mac.
# Con «giri-mac» (ordine O27) vale solo per il servizio che fa il pezzo dei giri del Mac: mai su Oracle.
# Con «unisci» (ordine O37) vale per i due servizi delle unioni da sole: per ora solo sul Mac.
set -uo pipefail

comando="${1:-}"
gruppo="${2:-casa}"
uso() {
  echo "Uso: $0 installa | togli | stato [clone | giri | giri-mac | prove | checklist | sessioni | unisci] oppure uno o più fra: ufficio pulizia unioni" >&2
  exit 2
}
case "$comando" in
  installa|togli|stato) ;;
  *) uso ;;
esac
case "$gruppo" in
  casa) quali=() ;;
  clone|giri|giri-mac|prove|checklist|sessioni|unisci) quali=("$gruppo") ;;
  ufficio|pulizia|unioni) quali=("${@:2}"); gruppo=scelta ;;
  *) uso ;;
esac
if [[ "$gruppo" == scelta ]]; then
  for quale in "${quali[@]}"; do
    case "$quale" in ufficio|pulizia|unioni) ;; *) uso ;; esac
  done
elif [[ $# -gt 2 ]]; then
  uso  # una parola in più non si ignora: si accenderebbe altro da quello che è stato chiesto
fi

muori() { echo "$1" >&2; exit 1; }

qui="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Da una cartella di lavoro (work/…) si installa comunque la casa vera.
if comune="$(git -C "$qui" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then
  casa="$(dirname "$comune")"
else
  casa="$qui"
fi
python="$casa/.venv/bin/python"
[[ -x "$python" ]] || python=python3
cd "$qui" || exit 1

gestore="$("$python" -m tools.sistema gestore)" || muori "Non riesco a chiedere a questo computer chi tiene accesi i servizi."
[[ "$gestore" == launchd || "$gestore" == systemd ]] ||
  muori "Non posso farlo: qui non c'è un programma che tenga accesi i servizi. Serve un Mac (launchd) oppure un Linux con systemd (il comando systemctl)."

[[ "$gruppo:$gestore" != clone:launchd ]] ||
  muori "Sul Mac non serve: la copia la tiene aggiornata la pulizia della casa."
[[ "$gruppo:$gestore" != giri:launchd ]] ||
  muori "Sul Mac non si accende: i giri da soli li lancia solo la macchina Oracle, così non si fanno due volte."
[[ "$gruppo:$gestore" != giri-mac:systemd ]] ||
  muori "Qui non si accende: è il pezzo dei giri che fa solo il Mac. Su questa macchina c'è «giri»."
[[ "$gruppo:$gestore" != prove:launchd ]] ||
  muori "Sul Mac non si accende: la prova di unione da sola la fa solo la macchina Oracle."
[[ "$gruppo:$comando:$gestore" != sessioni:installa:systemd ]] ||
  muori "Su questa macchina non si accende: la chiave di GitHub legge e basta, una sessione non potrebbe consegnare. Arriva col trasloco (O08)."
[[ "$gruppo:$comando:$gestore" != unisci:installa:systemd ]] ||
  muori "Su questa macchina non si accende: le unioni da sole arrivano col trasloco, dopo il controllo di sicurezza (O08)."

# Solo «installa» scrive i file: agli altri bastano i nomi. Dove stanno lo decide tools/servizi_elenco.py
# (il posto fisso del gestore, dentro la cartella dell'utente): da qui non gli si passa nessuna cartella.
if [[ "$comando" == installa ]]; then
  elenco="$("$python" -m tools.servizi_elenco scrivi "$gestore" "$casa" ${quali[@]+"${quali[@]}"})" || {
    [[ $? != 3 ]] || exit 1  # un «no» che tools/servizi_elenco.py ha già spiegato
    muori "Non riesco a preparare i file dei servizi."
  }
else
  elenco="$("$python" -m tools.servizi_elenco nomi "$gestore" ${quali[@]+"${quali[@]}"})" || muori "Non riesco a leggere l'elenco dei servizi."
fi

dominio="gui/$(id -u)"
errori=0

non_acceso() { echo "Non sono riuscito ad accendere $1." >&2; errori=1; }

non_spento() { echo "Non sono riuscito a spegnere $1." >&2; errori=1; }

togli_file() { rm -f "$1" || { echo "Non sono riuscito a cancellare $1." >&2; errori=1; }; }

rileggi() {
  systemctl --user daemon-reload ||
    { echo "Non sono riuscito a far rileggere i file al gestore dei servizi (systemctl --user daemon-reload)." >&2; errori=1; }
}

installa_launchd() {
  launchctl bootout "$dominio/$nome" >/dev/null 2>&1 || true  # solo-mac: ok (ramo del Mac)
  launchctl bootstrap "$dominio" "$file" || non_acceso "$nome"  # solo-mac: ok (ramo del Mac)
}

installa_systemd() {
  systemctl --user enable --now "$nome" || non_acceso "$nome"
}

togli_launchd() {
  if ! launchctl bootout "$dominio/$nome" >/dev/null 2>&1 &&  # solo-mac: ok (ramo del Mac)
     launchctl print "$dominio/$nome" >/dev/null 2>&1; then  # solo-mac: ok (ramo del Mac)
    non_spento "$nome"  # se non era acceso non è un errore: lo è se resta acceso
    return
  fi
  togli_file "$file"
}

togli_systemd() {
  if ! systemctl --user disable --now "$nome" >/dev/null 2>&1 &&
     systemctl --user is-active "$nome" >/dev/null 2>&1; then
    non_spento "$nome"
    return
  fi
  togli_file "$file"
  [[ "$file" != *.timer ]] || togli_file "${file%.timer}.service"
}

dillo() {
  if "$@" >/dev/null 2>&1; then
    echo "$nome: acceso"
  else
    echo "$nome: spento"
    errori=1
  fi
}

stato_launchd() { dillo launchctl print "$dominio/$nome"; }  # solo-mac: ok (ramo del Mac)
stato_systemd() { dillo systemctl --user is-active "$nome"; }

[[ "$comando:$gestore" != installa:systemd ]] || rileggi
exec 3<<< "$elenco"
while IFS=$'\t' read -r -u 3 nome file; do
  "${comando}_${gestore}"
done
[[ "$comando:$gestore" != togli:systemd ]] || rileggi

senza_linger=0
if [[ "$comando:$gestore" == installa:systemd ]]; then
  utente="$(id -un)"
  # Senza, i servizi partono solo quando qualcuno si collega al computer.
  loginctl enable-linger "$utente" || {
    senza_linger=1
    echo "Non sono riuscito a far partire i servizi anche senza nessuno collegato. Lancia a mano: sudo loginctl enable-linger $utente" >&2
  }
fi
if [[ "$comando" == installa && ! -x "$casa/.venv/bin/python" ]]; then
  echo "Manca la cartella .venv in $casa: i servizi non possono partire. Creala (python -m tools.pronto_per dice come) e rilancia." >&2
  errori=1
fi
registri=""
[[ "$comando" != installa ]] || registri="$("$python" -m tools.sistema registri)"
controlla="I registri sono in $registri. Controlla con: $0 stato${quali[*]:+ ${quali[*]}}"
if [[ "$comando" != stato && "$errori" != 0 ]]; then
  echo "Non tutto è andato a buon fine: leggi le righe qui sopra, sistema e rilancia." >&2
elif [[ "$comando" == installa && "$senza_linger" == 1 ]]; then
  echo "Servizi accesi, ma per ora partono solo quando qualcuno è collegato (vedi sopra). $controlla"
elif [[ "$comando" == installa ]]; then
  echo "Fatto. $controlla"
elif [[ "$comando" == togli ]]; then
  echo "Servizi tolti."
fi
if [[ "$gruppo" == scelta && "$comando" != stato ]]; then
  echo "Adesso sul computer:"
  tutti="$("$python" -m tools.servizi_elenco nomi "$gestore")" || muori "Non riesco a leggere l'elenco dei servizi."
  # in una shell a parte: un servizio spento qui è una notizia, non un errore
  (
    exec 3<<< "$tutti"
    while IFS=$'\t' read -r -u 3 nome _; do
      "stato_${gestore}"
    done
  )
fi
exit "$errori"
