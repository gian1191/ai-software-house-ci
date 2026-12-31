#!/usr/bin/env bash
# Lavoro in parallelo senza calpestarsi: ogni thread/sessione ha il suo worktree e il suo ramo.
#
#   tools/session_sync.sh start <tema> [file...]  crea work/<tema> (ramo ai/<tema>) da origin/main e ne stampa il percorso;
#                                         i file che pensi di toccare (e THREAD_TITOLO) vanno nel registro: avviso se altri li toccano
#   tools/session_sync.sh land <tema>     solo la casa (G50: mai le sessioni): rebase, test, push sul ramo base (fast-forward)
#   tools/session_sync.sh finish <tema>   toglie worktree e ramo di un tema già pubblicato
#   tools/session_sync.sh status          main locale vs origin, modifiche non committate, worktree dei temi
#   tools/session_sync.sh sync-main       porta la cartella condivisa (ramo cartella-condivisa) a origin/main (solo se pulita)
#   tools/session_sync.sh sync-skills     copia skills/ di origin/main in ~/.claude/skills (si fa già a ogni land)
#
# Un solo land alla volta (blocco in .git, con il nome di chi lo tiene); chi arriva dopo aspetta, avvisa (Mac+Telegram) e riparte da solo.
# «start», «status» e «land» avvisano se un file lo toccano anche altri temi o PR aperte (tools/sovrapposizioni.py); non blocca.
# Se main si muove durante la suite su file che la PR non tocca (tools/land_senza_rifare.py), il giro dopo non rifà controlli e suite.
# B13: se però i file nuovi di main parlano dei file della PR (una prova nuova che li importa o li nomina, un modulo che li importa),
# il giro dopo rilancia solo le prove mirate dei file della PR e dei file nuovi di main (da $PROVE_DA), mai la suite intera.
# Prima dei controlli land lancia tools/doc_obbligatoria.py e tools/doc_costanti.py: se cambia il codice devono cambiare i documenti.
# RAMO_BASE=sviluppo pubblica su sviluppo invece che su main (predefinito: main).
# K04: i controlli (DOC_CMD, REGOLE_CMD, CHECK_CMD, TEST_CMD) girano con tools/ di origin/$BASE (copia fidata, python -P):
# cambiare un controllore nel proprio ramo non cambia il controllo del proprio land.
# K07: prima del push land chiede da sé il verde pubblico (tools/verde_pubblico_prova.py), che nessuna variabile salta.
# G16: anche gli attrezzi piccoli del land (sovrapposizioni, avvisi, Sonar dopo il land, attesa del lucchetto) girano con
# i tools/ già approvati, mai con quelli del lavoro; e il land si lancia solo con lo script della casa, non con quello di un worktree.
# B32: prima del rebase land chiede da sé la revisione firmata di work/<tema> (interruttore runs/revisione-land.txt).
# K95: sempre con la chiave della casa (REVISORE_CHIAVE di chi lancia non conta), e di nuovo subito prima del push.
# G58: la chiave si cerca nella cartella di casa dell'utente vero, detta dal sistema: la HOME di chi lancia non conta.
# Variabili: SKIP_TESTS=1, SKIP_CHECKS=1 e i comandi REGOLE_CMD, DOC_CMD,
# CHECK_CMD, TEST_CMD valgono SOLO con runs/cotti-ordini/EMERGENZA.txt di meno di 1 ora (e lo dicono a voce alta):
# senza quel foglio vengono ignorati e girano i controlli veri.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GITDIR="$(git -C "$HERE" rev-parse --path-format=absolute --git-common-dir)"
ROOT="$(dirname "$GITDIR")"  # il checkout condiviso, anche se lo script gira da un worktree
LOCK="$GITDIR/session-sync.lock"
PY="$ROOT/.venv/bin/python"; [[ -x "$PY" ]] || PY=python3
[[ -n "${RAMO_BASE:-}" ]] || RAMO_BASE="$([[ -f "$ROOT/runs/ramo-base.txt" ]] && tr -d '[:space:]' < "$ROOT/runs/ramo-base.txt" || true)"  # interruttore unico: runs/ramo-base.txt
BASE="${RAMO_BASE:-main}"  # ramo dove si pubblica: main oggi, sviluppo dopo il passaggio (RAMO_BASE=sviluppo)
# K07: le «parole magiche» dell'ambiente valgono solo in emergenza (foglio di meno di 1 ora); altrimenti si ignorano.
EMERGENZA="$ROOT/runs/cotti-ordini/EMERGENZA.txt"
emergenza_recente() { [[ -f "$EMERGENZA" && -n "$(find "$EMERGENZA" -mmin -60 2>/dev/null)" ]]; }
COMANDI_DATI=""
for variabile in REGOLE_CMD DOC_CMD CHECK_CMD TEST_CMD; do [[ -z "${!variabile:-}" ]] || COMANDI_DATI+="$variabile "; done
COMANDI_IGNORATI=""
if [[ -n "$COMANDI_DATI" ]] && ! emergenza_recente; then
  COMANDI_IGNORATI="$COMANDI_DATI"; unset REGOLE_CMD DOC_CMD CHECK_CMD TEST_CMD
fi
# K04: «$PYF» è python con i soli tools/ della copia fidata ($IMPORT, preparata da copia_fidata a ogni giro del land).
PYF="env PYTHONPATH=\"\$IMPORT\" $PY -P"
# O15: l'interruttore di emergenza, la stessa regola di tools/ferma_tutto.py (qui a mano: vale anche se Python non parte).
casa_ferma() {
  local foglio="$1/ferma-tutto.txt"
  [[ -e "$foglio" || -L "$foglio" ]] || return 1
  [[ ! "$(cat "$foglio" 2>/dev/null)" =~ ^[[:space:]]*[Aa][Cc][Cc][Ee][Ss][Oo][[:space:]]*$ ]]
}
CASA_FERMA="casa ferma dall'interruttore di emergenza: non si pubblica niente finché Titolare non la riaccende"
# G16: python con i soli attrezzi approvati anche quando la copia fidata non c'è ancora: allora tools/ della casa
# ($ROOT, che segue main). Serve agli avvisi, che possono partire prima della copia (die, attesa del lucchetto).
py_approvato() {
  local dove="$ROOT"
  [[ -n "${IMPORT:-}" && -f "$IMPORT/tools/__init__.py" ]] && dove="$IMPORT"
  env PYTHONPATH="$dove" "${PY:-python3}" -P "$@"
}
# Prove di regola (controlli rapidi su tutto il repository): girano sempre, anche se TEST_CMD lancia solo alcuni test.
REGOLE_CMD="${REGOLE_CMD:-$PYF -m tools.load_guard run suite -- env -u RAMO_BASE $PYF -m tools.prove_di_regola --base origin/$BASE}"
# Una sola suite alla volta sul Mac: le altre aspettano in coda (tools/load_guard.py).
DOC_CMD="${DOC_CMD:-$PYF -m tools.doc_obbligatoria origin/$BASE && $PYF -m tools.doc_costanti}"
CHECK_CMD="${CHECK_CMD:-$PYF -m tools.load_guard run suite -- $PYF -m tools.land_checks origin/$BASE && $PYF -m tools.non_rompere origin/$BASE && $PYF -m tools.copertura_js origin/$BASE && $PYF -m tools.copertura_shell --controlla origin/$BASE && $PYF -m tools.sonar_copertura land origin/$BASE}"
TEST_CMD="${TEST_CMD:-$PYF -m tools.load_guard run suite -- $PYF -m tools.test_mirati_land \"\$PROVE_DA\"}"  # solo i test dei file toccati da $PROVE_DA

esito_land() { [[ "${cmd:-}" == land ]] && echo "$(date '+%F %T') land ${tema:-?}: $*" >> "$ROOT/runs/land-esiti.log" || true; }
avvisa_land() { [[ "${cmd:-}" == land ]] && py_approvato -m tools.notifica_esito "Casa: land ${BASE:-main}" "$*" >/dev/null 2>&1 || true; }
die() { echo "ERRORE: $*" >&2; esito_land "NON pubblicato: $*"; avvisa_land "Land ${tema:-?} NON pubblicato: $*"; exit 1; }
tema_ok() { [[ "${1:-}" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || die "tema non valido (usa lettere, numeri, - _ .): '${1:-}'"; }
# G50: land è solo della casa. Una sessione di Claude (si riconosce dall'ambiente) o il ramo di una sessione
# (ai/<Lnn>-…) non pubblicano mai con land: consegnano con una richiesta verso sviluppo. Prima di ogni altro controllo.
land_da_sessione() {
  if [[ -n "${CLAUDECODE:-}${CLAUDE_CODE_ENTRYPOINT:-}" ]]; then echo "lanciato da una sessione di Claude"
  elif [[ "${tema:-}" =~ ^[Ll][0-9]+- ]]; then echo "il ramo ai/$tema è di una sessione"
  else return 1; fi
}

lock() {
  local tries=0 avvisato=0
  until mkdir "$LOCK" 2>/dev/null; do
    local pid; pid="$(cat "$LOCK/pid" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && ! kill -0 "$pid" 2>/dev/null; then rm -rf "$LOCK"; continue; fi
    local chi; chi="$(cat "$LOCK/chi" 2>/dev/null || echo 'un altro lavoro')"
    tries=$((tries + 1)); [[ "$tries" -le 1800 ]] || die "il land di $chi è in corso da troppo (pid ${pid:-?}); riprova"
    if [[ "$avvisato" -eq 0 ]]; then
      avvisato=1
      echo "Aspetto che finisca il land di $chi (uno alla volta); poi riparto da origin/$BASE aggiornato, in automatico."
      py_approvato -m tools.avviso_attesa "land-${tema:-?}-$chi" "Il land «${tema:-?}»" "il land di «${chi}», uno alla volta su $BASE" \
        "Riparte da solo con $BASE aggiornato; se c'è un conflitto vero te lo dico." >/dev/null 2>&1 || true
    fi
    sleep 2
  done
  echo $$ > "$LOCK/pid"; echo "${tema:-?}" > "$LOCK/chi"
  trap 'rm -rf "$LOCK"' EXIT
}

# La cartella condivisa sta su un ramo dal nome suo, che segue origin/main: con «main» l'app attaccava a ogni thread
# la PR 633, che partiva da main. Il ramo neutro fa funzionare anche il `git pull --ff-only` della fila.
RAMO_CARTELLA=cartella-condivisa

root_clean() { [[ -z "$(git -C "$ROOT" status --porcelain --untracked-files=no)" ]]; }

sync_main() {
  [[ "$BASE" == main ]] || return 0  # con RAMO_BASE=sviluppo il main del checkout lo muove solo la promozione
  git -C "$ROOT" fetch --quiet origin main
  local ramo; ramo="$(git -C "$ROOT" rev-parse --abbrev-ref HEAD)"
  [[ "$ramo" = main || "$ramo" = "$RAMO_CARTELLA" ]] || { echo "Il checkout condiviso non è su $RAMO_CARTELLA né su main: non lo tocco."; return 0; }
  if ! root_clean; then
    echo "ATTENZIONE: il checkout condiviso ha modifiche non committate (qualcuno ci lavora dentro): main locale NON aggiornato."
    return 0
  fi
  if [[ "$ramo" = main ]]; then
    if git -C "$ROOT" rev-parse --verify --quiet "refs/heads/$RAMO_CARTELLA" >/dev/null; then
      git -C "$ROOT" merge-base --is-ancestor "$RAMO_CARTELLA" origin/main || { echo "ATTENZIONE: $RAMO_CARTELLA ha commit non in origin/main: cartella NON aggiornata."; return 0; }
      git -C "$ROOT" switch --quiet "$RAMO_CARTELLA"
    else
      git -C "$ROOT" switch --quiet -c "$RAMO_CARTELLA"
    fi
  fi
  git -C "$ROOT" branch --quiet --set-upstream-to=origin/main "$RAMO_CARTELLA"
  git -C "$ROOT" merge --ff-only --quiet origin/main && echo "Cartella condivisa ($RAMO_CARTELLA) allineata a origin/main ($(git -C "$ROOT" rev-parse --short HEAD))."
  git -C "$ROOT" fetch --quiet . refs/remotes/origin/main:refs/heads/main 2>/dev/null || echo "ATTENZIONE: il ramo main locale non è stato aggiornato."
}

# Allinea le skill globali di Claude Code (~/.claude/skills) a skills/ di origin/main; non blocca mai il land.
# K05: le skill vengono solo da origin/main (già promosso), mai da origin/$BASE; il programma che le copia è quello
# della cartella condivisa, che segue origin/main, mai una copia presa dal lavoro.
sync_skills() {
  local d; d="$(mktemp -d)" || return 0
  if git -C "$ROOT" archive origin/main skills 2>/dev/null | tar -x -C "$d" 2>/dev/null; then
    "$PY" "$ROOT/tools/sync_skills_globali.py" --src "$d/skills" 2>&1 || echo "Skill globali: sincronizzazione non riuscita (non blocca)."
  fi
  rm -rf "$d"
}

# K04: la copia fidata per i controlli. FIDATA è il lavoro (il suo commit) con tools/ preso da origin/$BASE, tranne gli
# script shell (quelli si misurano, non controllano). Sta in work/ come un worktree: le misure che guardano la loro
# cartella (copertura_js, copertura_shell, sonar_copertura) vedono il lavoro. IMPORT contiene solo «tools» (un
# collegamento a FIDATA/tools): nel PYTHONPATH non entra nient'altro del lavoro. Si toglie a ogni uscita.
# G15: niente `git archive` per la copia: ubbidisce al foglietto .gitattributes del lavoro (export-ignore salta un file,
# export-subst lo cambia). Qui si legge l'albero in un indice provvisorio (mai quello del lavoro) e si scrivono i file
# così come sono salvati. Argomenti: cartella git, albero, cartella di arrivo, percorsi (nessuno = tutto).
copia_albero() {
  local repo="$1" albero="$2" arrivo="$3" indice esito=0; shift 3
  indice="$(mktemp -d "${TMPDIR:-/tmp}/fidata-indice.XXXXXX")" || return 1
  GIT_INDEX_FILE="$indice/index" git -C "$repo" read-tree "$albero" \
    && GIT_INDEX_FILE="$indice/index" git -C "$repo" ls-files -z -- "$@" \
      | GIT_INDEX_FILE="$indice/index" git -C "$repo" checkout-index -z --stdin --prefix="$arrivo/" || esito=1
  rm -rf "$indice"
  return "$esito"
}

# G15: i file salvati (non i sottoprogetti) di un albero, uno per riga, nomi senza virgolette.
file_salvati() { git -c core.quotepath=off -C "$1" ls-tree -r "$2" -- "${@:3}" | awk -F '\t' '{ split($1, a, " "); if (a[2] == "blob") print $2 }'; }

# G15: nella copia ci sono esattamente i file attesi: quelli del lavoro fuori da tools/, i suoi script tools/**/*.sh
# e tools/ della base senza script. Se ne manca uno (o ce n'è uno in più) non si pubblica, e si dice quale.
controlla_copia() {
  local attesi presenti mancano in_piu
  attesi="$( { file_salvati "$wt" HEAD | grep -v '^tools/' || true
               file_salvati "$wt" HEAD tools | grep '\.sh$' || true
               file_salvati "$ROOT" "origin/$BASE" tools | grep -v '\.sh$' || true; } | LC_ALL=C sort -u)"
  presenti="$(cd "$FIDATA" && find . \( -type f -o -type l \) | sed 's|^\./||' | LC_ALL=C sort -u)"
  mancano="$(LC_ALL=C comm -23 <(printf '%s\n' "$attesi") <(printf '%s\n' "$presenti") | awk 'NR <= 5' | tr '\n' ' ')"
  in_piu="$(LC_ALL=C comm -13 <(printf '%s\n' "$attesi") <(printf '%s\n' "$presenti") | awk 'NR <= 5' | tr '\n' ' ')"
  [[ -z "$mancano" ]] || die "nella copia per i controlli mancano dei file (${mancano% }): non pubblico"
  [[ -z "$in_piu" ]] || die "nella copia per i controlli ci sono file in più (${in_piu% }): non pubblico"
}

copia_fidata() {
  rm -rf "${FIDATA:-}" "${IMPORT:-}"
  FIDATA="$(mktemp -d "$ROOT/work/.fidata-$tema.XXXXXX")" && IMPORT="$(mktemp -d "${TMPDIR:-/tmp}/fidata-import.XXXXXX")" \
    || die "non riesco a preparare la copia fidata dei controlli: non pubblico"
  copia_albero "$wt" HEAD "$FIDATA" || die "non riesco a copiare il lavoro per i controlli: non pubblico"
  rm -rf "$FIDATA/tools"
  copia_albero "$ROOT" "origin/$BASE" "$FIDATA" tools || die "non riesco a prendere tools/ da origin/$BASE: non pubblico"
  [[ -f "$FIDATA/tools/__init__.py" ]] || die "la copia fidata di tools/ da origin/$BASE è vuota: non pubblico"
  # G17 (nota 7, solo da sapere): la misura degli script usa i tools/*.py della base insieme agli script .sh del lavoro.
  # Un lavoro che cambia insieme uno script e il Python che lo script chiama può essere fermato per sbaglio: nel dubbio
  # blocca, quindi non è pericoloso.
  find "$FIDATA/tools" -name '*.sh' -type f -delete
  if [[ -n "$(git -C "$wt" ls-files -- ':(glob)tools/**/*.sh')" ]]; then
    copia_albero "$wt" HEAD "$FIDATA" ':(glob)tools/**/*.sh' || die "non riesco a copiare gli script del lavoro: non pubblico"
  fi
  controlla_copia
  ln -s "$FIDATA/tools" "$IMPORT/tools"
}

# B32: il sì firmato del Revisore lo controlla il land stesso, prima del rebase: non conta come è scritto il comando
# che lo lancia (il guardiano di Claude legge solo il testo). Programma di verifica preso da origin/$BASE come la
# copia fidata (K04, python -P), chiave del Revisore della casa, commit e diff letti in work/<tema>. Vale solo la
# riga «REVISIONE FIRMATA VALIDA» con uscita 0: ogni altro esito (errore, file rotto, chiave illeggibile) è un no.
# Interruttore runs/revisione-land.txt: «acceso» ferma il land; altrimenti scrive solo un avviso nel registro.
# G58: la cartella di casa dove sta la chiave la dice il sistema (utente vero, dal suo numero), non la variabile HOME:
# chi lancia il comando potrebbe puntarla su una cartella con una chiave inventata. Uguale sul Mac e su Oracle.
casa_vera() { "$PY" -I -c 'import os, pwd; print(pwd.getpwuid(os.getuid()).pw_dir)'; }
revisione_firmata() {
  local verifica uscita="" motivo prima casa=""
  verifica="$(mktemp -d "${TMPDIR:-/tmp}/revisione-land.XXXXXX")" || die "non riesco a preparare la verifica della revisione: non pubblico"
  prima="$(git -C "$wt" rev-parse HEAD 2>/dev/null || true)"
  # K95: senza REVISORE_CHIAVE di chi lancia il comando: vale sempre la chiave predefinita della casa.
  if casa="$(casa_vera)" && [[ "$casa" == /* ]] && copia_albero "$ROOT" "origin/$BASE" "$verifica" tools \
     && uscita="$(cd "$ROOT" && env -u REVISORE_CHIAVE HOME="$casa" PYTHONPATH="$verifica" "$PY" -P -m tools.revisione_land_firmata "$ROOT" "$tema" "origin/$BASE" 2>&1)" \
     && [[ "$(tail -n 1 <<< "$uscita")" == "REVISIONE FIRMATA VALIDA" ]]; then
    rm -rf "$verifica"; firmato="$prima" rivisto="$prima"; return 0
  fi
  rm -rf "$verifica"; firmato="" rivisto=""
  motivo="$(tail -n 1 <<< "$uscita")"
  [[ "$motivo" == "Revisione firmata non valida per "* ]] || motivo="Revisione firmata non valida per '$tema': non riesco a verificarla. Rilancia il Revisore."
  revisione_negata "$motivo"
}

# K95 (nota 4): l'interruttore si legge senza badare a maiuscole e spazi; una parola sconosciuta vale spento, e lo dice.
interruttore_revisione() {
  local parola
  parola="$(tr -d '[:space:]' 2>/dev/null < "$ROOT/runs/revisione-land.txt" | LC_ALL=C tr -cd '[:print:]' | tr '[:upper:]' '[:lower:]' || true)"
  case "$parola" in
    acceso) revisione_accesa=1 ;;
    spento|"") revisione_accesa=0 ;;
    *) revisione_accesa=0
       echo "AVVISO: runs/revisione-land.txt dice «${parola:0:40}»: interruttore con una parola che non conosco, lo considero spento" >&2
       esito_land "interruttore con una parola che non conosco: ${parola:0:40}, lo considero spento" ;;
  esac
}

# Acceso: il land si ferma con il motivo. Spento: solo un avviso, a voce e nel registro.
revisione_negata() {
  [[ "${revisione_accesa:-0}" != 1 ]] || die "$1"
  echo "AVVISO: $1 (controllo spento: runs/revisione-land.txt non dice «acceso»)" >&2
  esito_land "avviso, revisione: $1 (controllo spento)"
}

# K95 (nota 3): il commit da pubblicare deve essere quello rivisto (o la sua copia dopo il rebase), anche dopo minuti
# di controlli. Senza una revisione valida all'inizio (solo da spento) non c'è niente da riguardare: l'avviso c'è già.
lavoro_rivisto() {
  [[ -n "${rivisto:-}" ]] || return 0
  [[ "$(git -C "$wt" rev-parse HEAD)" == "$rivisto" ]] \
    || { revisione_negata "Revisione firmata non valida per '$tema': il codice è cambiato dopo la revisione. Rilancia il Revisore."; rivisto=""; }
}

# K68: il lucchetto di git (tools/git-hooks/pre-push) vale solo se core.hooksPath punta lì. Lo si dice, sull'errore
# (chi legge il percorso della cartella dall'uscita normale lo trova da solo), ma non lo si cambia da soli.
# G57b: se è acceso dalla copia fuori dai file del progetto (.git/hooks/casa), dice se quella copia è a posto.
# Vale solo la cartella di questo deposito, con dentro il lucchetto: un altro posto con lo stesso nome non conta.
copia_vera() {
  local vera; vera="$(git -C "$1" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)/hooks/casa"
  [[ "$2" == /* && "$2" -ef "$vera" && -f "$2/pre-push" && -x "$2/pre-push" ]]
}
controlla_lucchetto() {
  local guasto acceso
  guasto="$(python3 "$ROOT/tools/hooks/lucchetto_fuori.py" "$1" 2>/dev/null || true)"
  acceso="$(git -C "$1" config --get core.hooksPath 2>/dev/null || true)"
  if [[ -n "$guasto" ]]; then
    echo "ATTENZIONE: $guasto" >&2
  elif [[ "$acceso" != "tools/git-hooks" ]] && ! copia_vera "$1" "$acceso"; then
    echo "ATTENZIONE: il lucchetto di git è spento (core.hooksPath non è tools/git-hooks). Per riaccenderlo: $ROOT/tools/install_git_hooks.sh" >&2
  fi
}

cmd="${1:-}"; tema="${2:-}"
case "$cmd" in
  start)
    tema_ok "$tema"
    wt="$ROOT/work/$tema"
    if [[ -e "$wt/.git" ]]; then
      # cartella rimasta da una vecchia sessione e non più registrata in git: si sposta da parte, non si riusa
      if git -C "$wt" rev-parse --git-dir >/dev/null 2>&1; then controlla_lucchetto "$wt"; echo "$wt"; exit 0; fi
      mv "$wt" "$wt.vecchia-$(date +%s)"
    fi
    git -C "$ROOT" fetch --quiet origin "$BASE"
    # G70: insieme a sviluppo anche il ramo dei dati del secondo cervello (si legge e basta, mai eseguito).
    # Tutte le cartelle di lavoro lo vedono senza copiarlo; se GitHub non risponde si resta con quello che c'è.
    git -C "$ROOT" fetch --quiet --no-write-fetch-head origin "+refs/heads/cervello:refs/remotes/origin/cervello" 2>/dev/null || true
    git -C "$ROOT" worktree add --quiet -b "ai/$tema" "$wt" origin/$BASE
    git -C "$wt" branch --unset-upstream 2>/dev/null || true
    # Registro del tema (thread + file che pensi di toccare) e controllo sovrapposizioni PRIMA di cominciare.
    if [[ -f "$wt/tools/registro_temi.py" ]]; then
      (cd "$wt" && "$PY" -m tools.registro_temi scrivi "$tema" "${@:3}" && "$PY" -m tools.sovrapposizioni --tema "$tema" --base "$BASE" --radice "$ROOT") >&2 || true
    fi
    controlla_lucchetto "$wt"
    echo "$wt"
    ;;
  land)
    if motivo="$(land_da_sessione)"; then die "le sessioni consegnano con una richiesta verso sviluppo ($motivo): land non parte"; fi
    tema_ok "$tema"
    if casa_ferma "$ROOT/runs"; then echo "$CASA_FERMA" >&2; exit 3; fi
    # G16: lo script di un worktree potrebbe non fare la copia fidata: si pubblica solo con quello della casa.
    if [[ "$(cd "$HERE" && pwd -P)" != "$(cd "$ROOT" && pwd -P)" ]]; then
      echo "la pubblicazione si lancia dalla cartella della casa: $ROOT/tools/session_sync.sh land $tema" >&2
      exit 2
    fi
    wt="$ROOT/work/$tema"; [[ -e "$wt/.git" ]] || die "manca il worktree $wt (usa: start $tema)"
    [[ -z "$(git -C "$wt" status --porcelain)" ]] || die "ci sono modifiche non committate in $wt: committale prima"
    if [[ -f "$ROOT/runs/sonar-blocco.txt" && "${SONAR_CORREZIONE:-0}" != 1 ]]; then
      die "Sonar è peggiorato dopo l'ultima pubblicazione ($(cat "$ROOT/runs/sonar-blocco.txt")): prima si correggono i problemi (SONAR_CORREZIONE=1 per le correzioni)"
    fi
    lock
    trap 'rm -rf "$LOCK" "${FIDATA:-}" "${IMPORT:-}"' EXIT  # K04: anche la copia fidata, a ogni uscita
    interruttore_revisione  # K95: letto una volta, all'inizio del land
    revisione_firmata  # B32: prima del rebase, sul commit di work/<tema>
    if [[ -n "$COMANDI_IGNORATI" ]]; then
      echo "Comandi dati nell'ambiente ignorati (${COMANDI_IGNORATI% }): valgono solo con $EMERGENZA di meno di 1 ora. Girano i controlli veri." >&2
    elif [[ -n "$COMANDI_DATI" ]]; then
      echo "ATTENZIONE: EMERGENZA ($EMERGENZA di meno di 1 ora): uso i comandi dati nell'ambiente (${COMANDI_DATI% }) al posto dei controlli veri." >&2
    fi
    provata=""  # main su cui sono già passati controlli e suite in un giro precedente
    for _ in 1 2 3; do
      git -C "$wt" fetch --quiet origin "$BASE"
      lavoro_rivisto  # K95: si rimette in cima solo il commit rivisto
      git -C "$wt" rebase origin/$BASE >/dev/null 2>&1 || { conf="$(git -C "$wt" diff --name-only --diff-filter=U | head -5 | tr '\n' ' ')"; git -C "$wt" rebase --abort 2>/dev/null || true; die "conflitto vero nel rebase su origin/$BASE (file: ${conf:-?}): risolvilo in $wt con 'git rebase origin/$BASE', poi rilancia land"; }
      [[ -z "${rivisto:-}" ]] || rivisto="$(git -C "$wt" rev-parse HEAD)"  # K95: la copia del commit rivisto dopo il rebase
      copia_fidata
      if [[ -z "${sovrapposizioni_dette:-}" ]]; then  # G16: solo avviso, una volta, con l'attrezzo della copia fidata
        sovrapposizioni_dette=1
        [[ ! -f "$IMPORT/tools/sovrapposizioni.py" ]] \
          || (cd "$wt" && eval "$PYF -m tools.sovrapposizioni --tema \"\$tema\" --base \"\$BASE\" --radice \"\$ROOT\"") || true
      fi
      salta=0 PROVE_DA="origin/$BASE"  # salta: 0 tutto da capo, 1 niente da rifare, 2 solo le prove mirate (B13)
      if [[ -n "$provata" ]]; then
        esito_salta=0 uscita_salta=""
        uscita_salta="$(cd "$wt" && PYTHONPATH="$IMPORT" "$PY" -P -m tools.land_senza_rifare "$provata" origin/$BASE HEAD)" || esito_salta=$?
        [[ -z "$uscita_salta" ]] || echo "$uscita_salta"
        case "$esito_salta" in
          0) salta=1  # B34: il salto lascia una riga nel registro, prima di «pubblicato»
             quanti="$(sed -n 's/^file cambiati: \([0-9][0-9]*\)$/\1/p' <<< "$uscita_salta" | head -n 1)"
             esito_land "prove non rifatte: $BASE da $(git -C "$wt" rev-parse --short "$provata") a $(git -C "$wt" rev-parse --short "origin/$BASE"), ${quanti:-?} file cambiati in $BASE, nessuno in comune" ;;
          2) salta=2; PROVE_DA="$provata" ;;  # le prove dei file della PR più quelle dei file nuovi di main
        esac
      fi
      base_ora="$(git -C "$wt" rev-parse origin/$BASE)"
      echo "Documentazione obbligatoria e numeri dei documenti ..."
      (cd "$wt" && eval "$DOC_CMD") || die "la documentazione non è aggiornata: non pubblico"
      if [[ "$salta" == 0 && -f "$IMPORT/tools/prove_di_regola.py" ]]; then
        echo "Prove di regola ..."
        (cd "$wt" && eval "$REGOLE_CMD") || die "prove di regola fallite: non pubblico"
      fi
      if [[ "$salta" == 0 ]] && ! { [[ "${SKIP_CHECKS:-0}" == 1 ]] && emergenza_recente; }; then
        echo "Controlli di qualità sul diff ..."
        (cd "$wt" && eval "$CHECK_CMD") || die "controlli di qualità non superati: non pubblico (SKIP_CHECKS=1 solo in emergenza)"
      fi
      if [[ "$salta" != 1 ]] && ! { [[ "${SKIP_TESTS:-0}" == 1 ]] && emergenza_recente; }; then
        if [[ "$salta" == 2 ]]; then echo "Test mirati in $wt (file della PR e file nuovi di $BASE) ..."; else echo "Test in $wt ..."; fi
        (cd "$wt" && eval "$TEST_CMD") > "$GITDIR/session-sync-test.log" 2>&1 || { tail -30 "$GITDIR/session-sync-test.log"; die "test falliti: non pubblico (log completo: $GITDIR/session-sync-test.log)"; }
        grep -E '^(Test mirati|Prove scelte|Senza prove|Solo documenti|Nessuna prova)' "$GITDIR/session-sync-test.log" || true  # quali prove sono partite
      fi
      [[ "${SKIP_CHECKS:-0}" == 1 ]] && emergenza_recente && echo "ATTENZIONE: EMERGENZA, saltato anche il blocco su copertura e sicurezza." >&2
      provata="$base_ora"
      # K07: il verde pubblico lo chiede il comando stesso, per il commit che sta per pubblicare (copia fidata, -P).
      (cd "$wt" && PYTHONPATH="$IMPORT" "$PY" -P -m tools.verde_pubblico_prova controlla "$tema" "$(git -C "$wt" rev-parse HEAD)") \
        || die "manca il verde dei controlli pubblici per questo commit: non pubblico"
      # K95 (nota 3): subito prima del push si riguarda il commit; se è proprio quello firmato, la verifica si rifà intera.
      lavoro_rivisto
      [[ -z "${rivisto:-}" || "$rivisto" != "$firmato" ]] || revisione_firmata
      if casa_ferma "$ROOT/runs"; then echo "$CASA_FERMA" >&2; exit 3; fi  # fermata durante i controlli
      if git -C "$wt" push --quiet origin HEAD:$BASE 2>/dev/null; then
        echo "Pubblicato su origin/$BASE: $(git -C "$wt" rev-parse --short HEAD)."
        esito_land "pubblicato $(git -C "$wt" rev-parse --short HEAD)"
        avvisa_land "Land ${tema:-?} pubblicato su ${BASE:-main}: $(git -C "$wt" rev-parse --short HEAD)"
        sync_main
        sync_skills
        pubblicato="$(git -C "$wt" rev-parse HEAD)"  # G16: Sonar dopo il land con l'attrezzo della copia fidata
        if [[ "$BASE" != main && "${SONAR_SU_SVILUPPO:-0}" != 1 ]]; then echo "Sonar: su $BASE non c'è analisi (solo main e PR); resta il controllo sulle righe nuove di land_checks."; elif (cd "$wt" && eval "$PYF -m tools.sonar_dopo_land \"\$pubblicato\""); then rm -f "$ROOT/runs/sonar-blocco.txt"; else echo "Sonar peggiorato dopo questa pubblicazione: servono nuovi ordini di correzione prima di unire altro" > "$ROOT/runs/sonar-blocco.txt"; fi
        exit 0
      fi
      echo "origin/$BASE si è mosso nel frattempo: riprovo."
    done
    die "push rifiutato più volte: qualcuno sta pubblicando senza passare dallo strumento"
    ;;
  finish)
    tema_ok "$tema"
    wt="$ROOT/work/$tema"
    git -C "$ROOT" fetch --quiet origin "$BASE"
    git -C "$ROOT" merge-base --is-ancestor "ai/$tema" origin/$BASE || die "ai/$tema ha commit non pubblicati: fai prima land"
    [[ -z "$(git -C "$wt" status --porcelain 2>/dev/null)" ]] || die "modifiche non committate in $wt"
    git -C "$ROOT" worktree remove "$wt" && git -C "$ROOT" branch -D "ai/$tema" >/dev/null && echo "Tema $tema chiuso."
    ;;
  status)
    git -C "$ROOT" fetch --quiet origin main || echo "(fetch non riuscito)"
    echo "cartella condivisa ($(git -C "$ROOT" rev-parse --abbrev-ref HEAD)) vs origin/main: $(git -C "$ROOT" rev-list --left-right --count HEAD...origin/main | awk '{print $1" avanti, "$2" indietro"}')"
    d="$(git -C "$ROOT" status --porcelain --untracked-files=no)"
    [[ -z "$d" ]] && echo "checkout condiviso: pulito" || { echo "checkout condiviso: MODIFICHE NON COMMITTATE"; echo "$d"; }
    for wt in "$ROOT"/work/*/; do
      [[ -e "$wt/.git" ]] || continue
      t="$(basename "$wt")"
      echo "tema $t: $(git -C "$wt" rev-list --left-right --count HEAD...origin/$BASE | awk '{print $1" avanti, "$2" indietro"}')$([[ -n "$(git -C "$wt" status --porcelain)" ]] && echo ', modifiche non committate')"
    done
    [[ ! -d "$LOCK" ]] || echo "land in corso: $(cat "$LOCK/chi" 2>/dev/null || echo '?') (gli altri aspettano in fila)"
    [[ ! -f "$HERE/tools/sovrapposizioni.py" ]] || (cd "$HERE" && "$PY" -m tools.sovrapposizioni --base "$BASE" --radice "$ROOT") || true  # solo avviso
    ;;
  sync-main) lock; sync_main ;;
  sync-skills) git -C "$ROOT" fetch --quiet origin main; sync_skills ;;
  *) sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
