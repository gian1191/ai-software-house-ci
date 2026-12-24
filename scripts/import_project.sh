#!/usr/bin/env bash
# Importa un progetto esistente nella Ai-Software-House.
# Uso: scripts/import_project.sh [--no-github] [--ho-cambiato-le-chiavi] <percorso-progetto> [nome-repo]
set -euo pipefail

HOUSE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"  # la radice del repo: lo script sta in scripts/

NO_GITHUB=0
CHIAVI_CAMBIATE=0
ARGOMENTI=()
for arg in "$@"; do
  case "$arg" in
    --no-github) NO_GITHUB=1 ;;
    --ho-cambiato-le-chiavi) CHIAVI_CAMBIATE=1 ;;
    *) ARGOMENTI+=("$arg") ;;
  esac
done
set -- ${ARGOMENTI[@]+"${ARGOMENTI[@]}"}

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "Uso: $0 [--no-github] [--ho-cambiato-le-chiavi] <percorso-progetto> [nome-repo]" >&2
  exit 1
fi

[[ -d "$1" ]] || { echo "Errore: '$1' non è una cartella." >&2; exit 1; }
PROJECT="$(cd "$1" && pwd -P)"
NAME="$(basename "$PROJECT")"
REPO_NAME="$(printf "%s" "${2:-$NAME}" | tr " _" "--" | tr -cd "A-Za-z0-9.-")"
[[ -n "$REPO_NAME" ]] || { echo "Errore: nome repository non valido." >&2; exit 1; }

case "$PROJECT" in
  "$HOUSE"|"$HOUSE"/*) echo "Errore: il progetto non può essere la Ai-Software-House stessa." >&2; exit 1 ;;
esac

# Git, mentre lavora in una cartella, può far partire programmi scelti da quella cartella. Queste sono le difese della casa,
# le stesse di OPZIONI_GIT_SICURE in tools/workspace.py (una prova confronta i due elenchi). Passano dall'ambiente, così
# valgono per ogni git che parte da qui, anche quelli di gh e del foglio, e vincono sulla configurazione del progetto.
DIFESE=("core.fsmonitor=" "core.hooksPath=/dev/null" "core.pager=cat" "core.attributesFile=/dev/null" "diff.ignoreSubmodules=all" "submodule.recurse=false")
# Solo per importare: un sottomodulo andato avanti va salvato come sempre (senza entrarci), git non fa partire da solo le sue
# pulizie dentro un altro comando, e non spinge anche i sottomoduli.
DIFESE+=("diff.ignoreSubmodules=dirty" "maintenance.auto=false" "push.recurseSubmodules=no")
quante="${GIT_CONFIG_COUNT:-0}"
for voce in "${DIFESE[@]}"; do
  export "GIT_CONFIG_KEY_$quante=${voce%%=*}" "GIT_CONFIG_VALUE_$quante=${voce#*=}"
  quante=$((quante + 1))
done
export GIT_CONFIG_COUNT="$quante" GIT_ALLOW_PROTOCOL="${GIT_ALLOW_PROTOCOL:-file:git:http:https:ssh}"
# Più sotto a git si dice «tutto meno questi nomi». Con una di queste variabili accesa nel tuo Terminale git leggerebbe
# quelle parole in un altro modo.
unset GIT_LITERAL_PATHSPECS GIT_GLOB_PATHSPECS GIT_NOGLOB_PATHSPECS GIT_ICASE_PATHSPECS

# Il progetto può averlo scritto un altro: se un file che stiamo per scrivere è un collegamento (una «freccia»), la
# scrittura finirebbe in un altro posto del computer. Si guarda prima di toccare qualsiasi cosa.
PY="$HOUSE/.venv/bin/python"; [[ -x "$PY" ]] || PY=python3
if [[ -L "$PROJECT/.gitignore" ]]; then
  echo "Errore: nel progetto c'è una cosa che non mi torna: '.gitignore'. Può farmi scrivere in un altro posto del computer, e io scrivo solo dentro la cartella del progetto." >&2
  echo "Mi fermo senza scrivere niente. Se il progetto è tuo, metti lì un file normale e rilancia." >&2
  exit 1
fi
command -v git >/dev/null || { echo "Errore: git non trovato." >&2; exit 1; }  # il controllo qui sotto gli fa delle domande
GUARDA=(--controlla)
[[ $NO_GITHUB -eq 1 ]] || GUARDA+=(--pubblica)  # se poi si spinge, conta anche dove
"$PY" "$HOUSE/tools/project_config.py" "${GUARDA[@]}" "$PROJECT" >/dev/null || exit 1
# I file grandi di git (git-lfs) arrivano su GitHub solo con un aggancio del progetto, e quelli qui sono spenti: ci
# andrebbero dei segnaposto al loro posto.
if [[ $NO_GITHUB -eq 0 && -n "$(find "$PROJECT" -name node_modules -prune -o \( -name .gitattributes -o -path '*/.git/info/attributes' \) -type f -exec grep -lE 'filter=lfs' {} +)" ]]; then
  echo "Errore: questo progetto usa i file grandi di git (git-lfs), e io da solo non riesco a portarli su GitHub." >&2
  echo "Non ho salvato niente. Rilancia con --no-github: lo salvo qui sul computer. Poi, se il progetto è tuo, mandalo tu su GitHub a mano." >&2
  exit 1
fi

if [[ $NO_GITHUB -eq 0 ]]; then
  command -v gh >/dev/null || { echo "Errore: gh (GitHub CLI) non trovato." >&2; exit 1; }
  gh auth status >/dev/null 2>&1 || { echo "Errore: gh non è loggato. Esegui: gh auth login" >&2; exit 1; }
fi

# 1. Backup compresso sul Desktop
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP="$HOME/Desktop/${NAME}-backup-${STAMP}.tar.gz"
echo "1/5 Backup in $BACKUP"
tar -czf "$BACKUP" \
  --exclude='node_modules' --exclude='venv' --exclude='.venv' \
  -C "$(dirname "$PROJECT")" "$NAME"

cd "$PROJECT"
# Prima di ogni git: agganci e impostazioni che non conosco escono dalla strada di git. La copia qui sopra li ha ancora.
"$PY" "$HOUSE/tools/project_config.py" --metti-da-parte "$PROJECT" | sed 's/^/   /'

# 2. Git
if git --git-dir="$PROJECT/.git" rev-parse --git-dir >/dev/null 2>&1 && git rev-parse --is-inside-work-tree >/dev/null 2>&1 && [[ "$(git rev-parse --show-toplevel)" == "$PROJECT" ]]; then
  echo "2/5 Il progetto è già un repository git: salto git init"
else
  echo "2/5 git init"
  git init -q -b main
fi
# Una regola sola per tutto quello che viene dopo: git deve usare il deposito in «.git», già controllato, e questa cartella.
# Se «.git» è rovinato («git init» non lo aggiusta) git ne userebbe un altro, trovato in cima al progetto o più in alto.
SUO="$(git --git-dir="$PROJECT/.git" rev-parse --absolute-git-dir || true)"
USATO="$(git rev-parse --absolute-git-dir || true)"
CIMA="$(git rev-parse --show-toplevel || true)"
if [[ -z "$SUO" || -z "$CIMA" || ! "$USATO" -ef "$SUO" || ! "$CIMA" -ef "$PROJECT" ]]; then
  echo "Errore: git non usa la cartella '.git' di questo progetto, o lavora su un'altra cartella. Non ho salvato niente." >&2
  echo "Di solito '.git' è rovinata: rimettila a posto o toglila (dentro c'è la storia dei salvataggi), poi rilancia." >&2
  exit 1
fi
# Da qui in poi git non cerca più: se «.git» si rovina a metà strada si ferma, invece di usarne un altro.
export GIT_DIR="$SUO" GIT_WORK_TREE="$PROJECT"
come_da_solo() {  # per i passi che possono far partire gli agganci del progetto (preparare, salvare, spingere) e per gh
  # Con il deposito fissato, una prova lanciata da un aggancio che usa git in un'altra cartella scriverebbe in questo
  # progetto, e gh non riconoscerebbe la cartella. Qui il fissaggio si toglie, ma solo dopo aver richiesto a git, da
  # solo, quale deposito e quale cartella usa: se non sono più quelli controllati ci si ferma.
  local libero=(env -u GIT_DIR -u GIT_WORK_TREE)
  if [[ ! "$("${libero[@]}" git rev-parse --absolute-git-dir)" -ef "$SUO" || ! "$("${libero[@]}" git rev-parse --show-toplevel)" -ef "$PROJECT" ]]; then
    echo "Errore: a metà strada git ha smesso di usare la cartella '.git' di questo progetto, o lavora su un'altra cartella." >&2
    echo "Mi fermo qui, senza andare avanti. Guarda la cartella '.git' del progetto, poi rilancia." >&2
    exit 1
  fi
  "${libero[@]}" "$@"
}
fermato_a_meta() {  # se a fermarsi è stato il controllo qui sopra, il suo messaggio basta: gli altri consigli non c'entrano
  if [[ "$1" == *"Errore: a metà strada git ha smesso"* ]]; then printf '%s\n' "$1" >&2; exit 1; fi
}
# Più avanti serve «worktree list -z», che git conosce dalla versione 2.36 (2022): uno più vecchio risponde con
# l'errore d'uso (129). Meglio saperlo adesso, prima di toccare i file del progetto e di salvare.
vecchio=0
git worktree list --porcelain -z >/dev/null 2>&1 || vecchio=$?
if [[ $vecchio -eq 129 ]]; then
  echo "Errore: questo git è troppo vecchio ($(git version)): serve la versione 2.36 o una più nuova." >&2
  echo "Non ho salvato niente e non ho spinto niente su GitHub. Aggiorna git e rilancia." >&2
  exit 1
fi

# I nomi dei file che di solito contengono chiavi: un punto solo, per il .gitignore e per il controllo della storia.
NOMI_CHIAVE=(".env" ".env.*" "*.env" "*.pem" "*.key" "credentials*.json")
NOMI_CHIAVE+=("id_rsa" "id_ed25519" "*.p12" "*.pfx" ".npmrc" ".netrc" "secrets.json")

# .gitignore: aggiunge solo le righe mancanti (così lo script non salva una chiave che stava solo sul disco)
touch .gitignore
for line in "${NOMI_CHIAVE[@]}" "!.env.example" "node_modules/" "venv/" ".venv/" "__pycache__/" \
            "*.sqlite" "*.sqlite3" "*.db" "*.db-journal" "pgdata/" ".DS_Store"; do
  grep -qxF -- "$line" .gitignore || echo "$line" >> .gitignore
done

# 3. house-config.json dall'esempio, con nome, repo, branch e comandi dedotti dal progetto
#    (un file già presente non si tocca)
REPO_ARGS=()
if [[ $NO_GITHUB -eq 0 ]] && ! git remote get-url origin >/dev/null 2>&1; then
  OWNER="$(gh api user -q .login 2>/dev/null || true)"
  if [[ -n "$OWNER" ]]; then REPO_ARGS=(--github-repo "$OWNER/$REPO_NAME"); fi
fi
echo "3/5 house-config.json"
# Fuori dai rami il ramo base del foglio resterebbe vuoto, e un foglio già presente non si tocca. Con GitHub lo script
# più avanti si ferma e consiglia un ramo: il foglio nasce al lancio dopo, con il ramo giusto.
if [[ $NO_GITHUB -eq 0 ]] && ! git symbolic-ref -q HEAD >/dev/null; then
  echo "   lo preparo quando il progetto è su un ramo"
else
  "$PY" "$HOUSE/tools/project_config.py" "$PROJECT" ${REPO_ARGS[@]+"${REPO_ARGS[@]}"} | sed 's/^/   /'
fi

# Su un GitHub nuovo parte solo il ramo di lavoro: se quello principale resta sul computer, alla fine lo si dice.
RAMO_SOLO="" PRINCIPALE=""
if [[ $NO_GITHUB -eq 0 ]] && ! git remote get-url origin >/dev/null 2>&1; then
  lavoro="$(git symbolic-ref -q --short HEAD || true)"
  for ramo in main master; do
    if [[ -z "$PRINCIPALE" ]] && git show-ref --verify -q "refs/heads/$ramo"; then PRINCIPALE="$ramo"; fi
  done
  if [[ -n "$PRINCIPALE" && -n "$lavoro" && "$lavoro" != main && "$lavoro" != master ]]; then RAMO_SOLO="$lavoro"; fi
fi

ELENCO="$(mktemp "${TMPDIR:-/tmp}/import.XXXXXX")"
trap 'rm -f "$ELENCO" "$ELENCO".*' EXIT  # gli elenchi spariscono alla fine, anche se lo script si ferma a metà

# La regola, una sola: durante l'importazione git lavora in UN deposito, quello del progetto, già ripulito qui sopra.
# Un deposito dentro il progetto (un sottomodulo, un clone in una sottocartella) per git è una riga del suo elenco dei file:
# «quel deposito, a quel punto della sua storia». «git add» e «git rm», per vedere se lì dentro c'è qualcosa di non salvato,
# ci entrano con un altro git, che segue la configurazione di QUEL deposito: filtri, agganci, un'altra cartella di lavoro.
# Per salvare il progetto non serve entrarci: il punto della storia git lo legge da fuori. Quindi quei due comandi i
# depositi dentro li saltano, e il punto lo segna più sotto «git update-index», che dentro non lancia niente.
depositi_dentro() {  # mette in DENTRO i depositi dentro che git ha nel suo elenco e che sul disco sono una cartella
  local riga nome
  DENTRO=()
  git ls-files -s -z > "$ELENCO.dentro" || return 1
  # Al giro qui sotto, che in bash è lento, arrivano solo le righe dei depositi (160000). Gli a capo dentro i nomi
  # diventano il carattere 1 e poi tornano, perché grep legge una riga alla volta.
  LC_ALL=C tr '\0\n' '\n\001' < "$ELENCO.dentro" | { LC_ALL=C grep '^160000 ' || true; } | LC_ALL=C tr '\n\001' '\0\n' > "$ELENCO.righe"
  exec 3< "$ELENCO.righe"
  while IFS= read -r -d '' riga <&3; do
    nome="${riga#*$'\t'}"
    if [[ -d "$nome" && ! -L "$nome" ]]; then DENTRO+=("$nome"); fi  # dove non c'è una cartella git non ha dove entrare
  done
  exec 3<&-
  # Git un deposito non lo segna mai dentro una cartella «.git», né fuori dal progetto: un elenco così è scritto a mano,
  # e porta in un posto che il controllo di prima non ha guardato.
  shopt -s nocasematch
  for nome in ${DENTRO[@]+"${DENTRO[@]}"}; do
    if [[ "/$nome/" == */.git/* || "/$nome/" == */../* || "$nome" == /* ]]; then
      shopt -u nocasematch
      echo "Errore: nell'elenco dei file di git c'è un deposito in un posto dove git non lo segna mai: '$nome'. Quell'elenco è stato scritto a mano." >&2
      echo "Non ho salvato niente e non ho spinto niente su GitHub. Se il progetto è tuo, toglilo dall'elenco (git update-index --force-remove -- <nome>) e rilancia." >&2
      exit 1
    fi
  done
  shopt -u nocasematch
}
e_dentro() {  # vero se questo nome è uno dei depositi dentro
  local nome
  for nome in ${DENTRO[@]+"${DENTRO[@]}"}; do
    if [[ "$nome" == "$1" ]]; then return 0; fi
  done
  return 1
}
dietro_un_collegamento() {  # vero se una delle cartelle sopra questo nome è un collegamento
  local resto="$1" fatto=""
  while [[ "$resto" == */* ]]; do
    fatto="$fatto${resto%%/*}"
    resto="${resto#*/}"
    if [[ -L "$fatto" ]]; then return 0; fi
    fatto="$fatto/"
  done
  return 1
}
senza_entrare() {  # mette in RICHIESTE i file chiesti a git (nessuno = tutti) meno i depositi dentro. $1: add o rm
  local nome comando="$1"
  shift
  RICHIESTE=()
  if [[ ${#DENTRO[@]} -eq 0 ]]; then
    if [[ $# -gt 0 ]]; then RICHIESTE=(-- "$@"); fi
    return 0
  fi
  : > "$ELENCO.senza"
  if [[ $# -gt 0 ]]; then printf '%s\0' "$@" >> "$ELENCO.senza"; fi
  for nome in "${DENTRO[@]}"; do
    # Un deposito dietro un collegamento per «git add» non c'è più: lo toglie dall'elenco senza entrarci, e rifiuta
    # di sentirlo nominare. «git rm» invece il collegamento lo segue.
    if [[ "$comando" == add ]] && dietro_un_collegamento "$nome"; then continue; fi
    # Il nome va scritto con una barra rovescia davanti al primo carattere e a ogni segno speciale. Vuol dire lo stesso
    # nome, ma scritto «alla lettera» git lo scambia per una richiesta di salvare la cartella che lo contiene: se il
    # progetto quella cartella dice di non salvarla (node_modules, vendor), «git add» si rifiuta.
    nome="${nome//\\/\\\\}"; nome="${nome//\*/\\*}"; nome="${nome//\?/\\?}"; nome="${nome//\[/\\[}"
    if [[ "$nome" != \\* ]]; then nome="\\$nome"; fi
    printf ':(exclude,glob)%s\0' "$nome" >> "$ELENCO.senza"
  done
  if [[ -s "$ELENCO.senza" ]]; then RICHIESTE=(--pathspec-from-file="$ELENCO.senza" --pathspec-file-nul); fi
}
segna_i_depositi() {  # i depositi dentro andati avanti: il punto nuovo si segna leggendolo da fuori, uno per uno
  local dati nome
  if [[ ${#DENTRO[@]} -eq 0 ]]; then return 0; fi
  git diff-files --raw -z --ignore-submodules=dirty > "$ELENCO.dentro" || return 1
  exec 3< "$ELENCO.dentro"
  while IFS= read -r -d '' dati <&3 && IFS= read -r -d '' nome <&3; do
    if [[ "$dati" != ":160000 "* && "$dati" != *" U" ]] || ! e_dentro "$nome" || dietro_un_collegamento "$nome"; then continue; fi
    come_da_solo git update-index --add --remove -- "$nome" || return 1
  done
  exec 3<&-
}
non_riesco_a_leggere() {
  echo "Errore: non riesco a leggere l'elenco dei file di git di questo progetto. Non ho salvato niente e non ho spinto niente su GitHub." >&2
  exit 1
}

# Se .env o file di database erano già tracciati, li togliamo dall'indice (restano sul disco)
depositi_dentro || non_riesco_a_leggere
gia_tracciato() {  # vero se git ha nel suo elenco un file con quel nome. Un deposito dentro non è un file: resta dov'è
  local file
  git ls-files -z -- "$1" ':(glob)**/'"$1" > "$ELENCO.dentro" 2>/dev/null || return 1
  exec 3< "$ELENCO.dentro"
  while IFS= read -r -d '' file <&3; do
    if ! e_dentro "$file"; then exec 3<&-; return 0; fi
  done
  exec 3<&-
  return 1
}
for pat in '.env' '.env.*' '*.sqlite' '*.sqlite3' '*.db'; do
  gia_tracciato "$pat" && {
    echo "   Attenzione: file '$pat' già tracciati, li tolgo da git (restano sul disco)"
    senza_entrare rm "$pat" ':(glob)**/'"$pat"
    come_da_solo git rm -r -q --cached --ignore-unmatch "${RICHIESTE[@]}" || true
  }
done

# Gli attrezzi per riconoscere le chiavi: servono prima del salvataggio dello script e poi per la storia.
e_chiave() {  # vero se il nome del file (senza cartella) è uno di NOMI_CHIAVE, maiuscole o minuscole
  local nome="${1##*/}" schema esito=1
  shopt -s nocasematch
  for schema in "${NOMI_CHIAVE[@]}"; do
    if [[ "$nome" == $schema && "$nome" != ".env.example" ]]; then esito=0; fi
  done
  shopt -u nocasematch
  return $esito
}
git_vero() {  # GIT_GRAFT_FILE=/dev/null e niente «replace»: nessun trucco del computer nasconde un salvataggio
  # (e niente avviso di 8 righe sui «grafts» a ogni chiamata, che seppellirebbe il messaggio vero)
  GIT_GRAFT_FILE=/dev/null git -c advice.graftFileDeprecated=false --no-replace-objects "$@"
}
leggi_chiavi() {  # mette in TROVATE i file delle chiavi elencati in $ELENCO (nomi separati da NUL)
  local file
  TROVATE=()
  sort -z -u -o "$ELENCO" "$ELENCO"
  exec 3< "$ELENCO"
  while IFS= read -r -d '' file <&3; do
    if e_chiave "$file"; then TROVATE+=("$file"); fi
  done
  exec 3<&-
}

# 4. Commit
echo "4/5 Commit"
# Git si rifiuta, per esempio, se un file nuovo sta fuori dalla parte del progetto scaricata: lo diciamo in italiano,
# senza i suoi suggerimenti in inglese (consiglia di aggiungere quel file per forza, e può essere una chiave).
depositi_dentro || non_riesco_a_leggere
senza_entrare add
if ! motivo="$(come_da_solo git -c advice.updateSparsePath=false add -A ${RICHIESTE[@]+"${RICHIESTE[@]}"} 2>&1 && segna_i_depositi 2>&1)"; then
  fermato_a_meta "$motivo"
  printf 'Errore: non riesco a preparare il salvataggio: git si rifiuta. Il messaggio di git: %s\n' "$motivo" >&2
  echo "Non ho salvato niente e non ho spinto niente su GitHub." >&2
  # «Sposta il file» si dice solo se il file è nuovo e sta fuori dalla parte scaricata: spostarne uno già salvato lo
  # toglierebbe anche da GitHub al lancio dopo. Conta la frase intera di git, perché i nomi dei file li sceglie chiunque.
  if [[ "$motivo" == *"outside of your sparse-checkout definition"* ]]; then
    echo "Un file nuovo sta fuori dalla parte del progetto scaricata (sparse-checkout). Se è una chiave, meglio così: non va salvata." >&2
    echo "Per ora sposta quel file fuori dalla cartella del progetto, poi rilancia." >&2
  else
    echo "Non spostare e non cancellare file: sistema quello che dice git, poi rilancia." >&2
  fi
  exit 1
fi
[[ -z "$motivo" ]] || printf '%s\n' "$motivo" >&2  # gli avvisi di git si vedono come prima
# Una chiave che sta solo sul disco non entra mai nel salvataggio dello script, anche se una sottocartella la
# riaccende nel suo .gitignore o se era già messa da parte con «git add»: esce dall'indice e resta sul disco.
git_vero diff --cached --name-only --diff-filter=A --no-renames -z > "$ELENCO"
leggi_chiavi
depositi_dentro || non_riesco_a_leggere  # «git add» può averne segnati di nuovi
CHIAVI_SUL_DISCO=()
for file in ${TROVATE[@]+"${TROVATE[@]}"}; do
  e_dentro "$file" || CHIAVI_SUL_DISCO+=("$file")  # un deposito dentro con il nome di una chiave non è un file: di suo si salva solo il punto
done
for file in ${CHIAVI_SUL_DISCO[@]+"${CHIAVI_SUL_DISCO[@]}"}; do
  if ! motivo="$(come_da_solo git --literal-pathspecs rm -q --cached -- "$file" 2>&1)"; then
    fermato_a_meta "$motivo"
    echo "Errore: non riesco a togliere dal salvataggio questa chiave: $file" >&2
    echo "Di solito succede perché il file è segnato da saltare (skip-worktree) o sta fuori dalla parte del progetto scaricata (sparse-checkout)." >&2
    echo "Non ho salvato niente e non ho spinto niente su GitHub. Toglila tu, il file resta sul disco: git rm --cached --sparse -- <file>. Poi rilancia." >&2
    printf 'Il messaggio di git: %s\n' "$motivo" >&2
    exit 1
  fi
  echo "   l'ho trovata sul disco: non la salvo: $file"
done
if [[ ${#CHIAVI_SUL_DISCO[@]} -gt 0 ]]; then
  echo "   Consiglio: mettila fra i file ignorati (nel .gitignore della sua cartella), altrimenti un salvataggio fatto a mano la riprende."
fi
if git diff --cached --quiet; then
  echo "   Niente da committare"
else
  come_da_solo git -c user.name="${GIT_AUTHOR_NAME:-$(git config user.name || echo Ai-Software-House)}" \
      -c user.email="${GIT_AUTHOR_EMAIL:-$(git config user.email || echo noreply@localhost)}" \
      commit -q -m "Import in Ai-Software-House"
fi

# Quello che c'era da salvare è entrato? «git add -A» salta in silenzio le modifiche ai file già salvati che stanno
# nella parte del progetto non scaricata (sparse-checkout, skip-worktree). Si guarda su una copia dell'indice.
cerca_fuori() {  # mette in FUORI i nomi di quei file
  local riga file
  git ls-files -z -t > "$ELENCO" || return 1
  : > "$ELENCO.salta"
  exec 3< "$ELENCO"
  while IFS= read -r -d '' riga <&3; do
    file="${riga#S }"
    if [[ "$riga" == "S "* && ( -e "$file" || -L "$file" ) ]]; then printf '%s\0' "$file" >> "$ELENCO.salta"; fi
  done
  exec 3<&-
  [[ -s "$ELENCO.salta" || "$(git config --bool core.sparseCheckout)" == true ]] || return 0
  cp -p "$(git rev-parse --git-path index)" "$ELENCO.indice" || return 1  # -p: la stessa data, o git si fida troppo
  come_da_solo env GIT_INDEX_FILE="$ELENCO.indice" git update-index -z --no-skip-worktree --stdin < "$ELENCO.salta" || return 1
  come_da_solo env GIT_INDEX_FILE="$ELENCO.indice" git update-index -q --refresh >/dev/null 2>&1 || true  # dice 1 se trova modifiche
  GIT_INDEX_FILE="$ELENCO.indice" git -c sparse.expectFilesOutsideOfPatterns=true \
    diff-files -z --name-only --ignore-submodules=dirty > "$ELENCO" || return 1
  exec 3< "$ELENCO"
  while IFS= read -r -d '' file <&3; do FUORI+=("$file"); done
  exec 3<&-
  return 0
}
FUORI=() CONTROLLATO=1
cerca_fuori || CONTROLLATO=0

# Chiavi nei salvataggi: toglierle adesso non basta, una spinta porta su GitHub anche quelli vecchi.
# Si guarda tutta la storia vera (anche altri rami, etichette, unioni e cambi di nome), anche con --no-github:
# chi poi spinge a mano deve saperlo.
chiavi_nei_salvataggi() {  # i file delle chiavi entrati in uno dei salvataggi indicati (--all, un ramo...)
  git_vero log "$@" --root --diff-merges=separate --no-renames --no-show-signature \
    --diff-filter=A --name-only --format= -z -- > "$ELENCO" || return 1
  leggi_chiavi
}
luogo() {  # dove sta un riferimento, in parole
  case "$1" in
    refs/heads/*) echo "ramo ${1#refs/heads/}" ;;
    refs/tags/*) echo "etichetta ${1#refs/tags/}" ;;
    HEAD) echo "salvataggio attuale, fuori dai rami" ;;
    *) echo "riferimento $1" ;;
  esac
}
dove_stanno() {  # per ogni chiave di CHIAVI, nello stesso ordine, una riga: in quanti posti sta, 1 se è anche nel
  # ramo ATTUALE (0 se no), i numeri dei primi 5 posti. La storia si rilegge una volta sola per tutti i posti: ogni
  # salvataggio eredita le chiavi dei salvataggi che lo precedono e aggiunge le sue; ogni posto prende quelle del suo.
  # Un nome di file non comincia mai con «/»: le righe che cominciano così sono i nostri segni. Gli a capo dentro i
  # nomi diventano il carattere 1, perché awk legge una riga alla volta.
  {
    {
      printf '%s\0' "${CHIAVI[@]}" ${ALBERI[@]+"${ALBERI[@]}"}
      git_vero log --all --root --diff-merges=separate --no-renames --no-show-signature \
        --diff-filter=A --name-only --format=/%H -z --
    } | LC_ALL=C tr '\0\n' '\n\001'
    echo "/storia"
    git_vero rev-list --all --topo-order --reverse --parents
    echo "/posti"
    printf '%s\n' "${PUNTE[@]}"
  } | LC_ALL=C awk -v attuale="$POSTO_ATTUALE" '
    function gruppo(elenco,   pezzi, n, i, c_e, nome) {  # il numero del gruppo con queste chiavi (0 = nessuna)
      n = split(elenco, pezzi, " ")
      for (i = 1; i <= n; i++) c_e[pezzi[i]] = 1
      nome = ""
      for (i = 1; i <= chiavi; i++) if (i in c_e) nome = nome " " i
      if (nome == "") return 0
      if (!(nome in numero)) { numero[nome] = ++gruppi; dentro[gruppi] = nome }
      return numero[nome]
    }
    $0 == "/storia" || $0 == "/posti" { parte = $0; next }
    parte == "" && /^\/\// { salvataggio = substr($0, 3); primo = 0; next }  # un albero
    parte == "" && /^\// { salvataggio = substr($0, 2); primo = 1; next }
    parte == "" && salvataggio == "" { quale[$0] = quale[$0] " " (++chiavi); next }
    parte == "" {  # git mette un a capo fra il segno del salvataggio e il suo primo file
      nome_file = (primo && substr($0, 1, 1) == "\001") ? substr($0, 2) : $0
      primo = 0
      if (nome_file in quale) entrate[salvataggio] = entrate[salvataggio] quale[nome_file]
      next
    }
    parte == "/storia" {
      ha[$1] = ha[$2] + 0; diverso = ($1 in entrate); elenco = entrate[$1]
      for (i = 2; i <= NF; i++) { if (ha[$i] != ha[$1]) diverso = 1; elenco = elenco dentro[ha[$i]] }
      if (diverso) ha[$1] = gruppo(elenco)
      next
    }
    {
      g = ($0 in ha) ? ha[$0] : gruppo(entrate[$0])
      n = split(dentro[g], pezzi, " ")
      for (i = 1; i <= n; i++) {
        if (++quanti[pezzi[i]] <= 5) primi[pezzi[i]] = primi[pezzi[i]] " " (posto + 0)
        if (posto + 0 == attuale) qui[pezzi[i]] = 1
      }
      posto++
    }
    END { for (i = 1; i <= chiavi; i++) print quanti[i] + 0, qui[i] + 0 primi[i] }'
}
elenca() {  # una riga per file, con i primi 5 posti dove sta; con «spinta» dice anche se parte con questa spinta
  local i=0 j luoghi quanti parte posti riga modo="${1:-}"
  if [[ ${#CHIAVI[@]} -gt 0 ]]; then dove_stanno > "$ELENCO"; else : > "$ELENCO"; fi
  exec 3< "$ELENCO"
  while read -r quanti parte posti <&3; do
    luoghi=""
    for j in $posti; do luoghi="${luoghi:+$luoghi, }${POSTI[$j]}"; done
    if [[ $quanti -gt 5 ]]; then luoghi="$luoghi e altri $((quanti - 5))"; fi
    riga="file trovato"
    if [[ "$modo" == spinta ]]; then
      riga="resta fuori da questa spinta"; [[ $parte -eq 0 ]] || riga="parte con questa spinta"
    fi
    printf '   %s: %s (%s)\n' "$riga" "${CHIAVI[$i]}" "$luoghi"
    i=$((i + 1))
  done
  exec 3<&-
  for i in ${ILLEGGIBILI[@]+"${ILLEGGIBILI[@]}"}; do
    printf '   %s: punta dritta a un file senza nome, non so leggerlo: guardalo a mano\n' "$i"
  done
}

if ! chiavi_nei_salvataggi --all; then
  echo "Errore: un ramo è rotto, non posso controllare la storia. Non ho spinto niente su GitHub." >&2
  exit 1
fi
CHIAVI=(${TROVATE[@]+"${TROVATE[@]}"}) ALBERI=() ILLEGGIBILI=() TIPI=() PUNTE=() POSTI=()
ATTUALE="$(luogo "$(git symbolic-ref -q HEAD || echo HEAD)")"  # il ramo che parte con la spinta dello script
# Tutti i riferimenti in un colpo solo, e in un altro colpo solo il tipo e la sigla di quello a cui puntano, aperto
# fino in fondo (un'etichetta di un'etichetta di un albero è un albero).
git_vero for-each-ref --format='%(refname)' > "$ELENCO"
while IFS= read -r rif; do POSTI+=("$(luogo "$rif")"); done < "$ELENCO"
sed 's/$/^{}/' "$ELENCO" | git_vero cat-file --batch-check='%(objecttype) %(objectname)' > "$ELENCO.tipi"
while read -r tipo punta; do TIPI+=("$tipo") PUNTE+=("$punta"); done < "$ELENCO.tipi"
if ! git symbolic-ref -q HEAD >/dev/null; then
  TIPI+=(commit) PUNTE+=("$(git rev-parse HEAD)") POSTI+=("$(luogo HEAD)")
fi
# Il salvataggio attuale di un altro worktree, fuori dai rami: «log --all» lo legge, for-each-ref no.
# «-z» chiede git 2.36 o più nuovo: il controllo è all'inizio, prima del salvataggio.
git_vero worktree list --porcelain -z > "$ELENCO"
exec 3< "$ELENCO"
while IFS= read -r -d '' riga <&3; do
  case "$riga" in
    "worktree "*) cartella="${riga#worktree }" ;;
    "HEAD "*) punta="${riga#HEAD }" ;;
    detached)
      if [[ "$(cd "$cartella" 2>/dev/null && pwd -P)" != "$PROJECT" ]]; then
        TIPI+=(commit) PUNTE+=("$punta") POSTI+=("salvataggio attuale del worktree $cartella")
      fi ;;
  esac
done
exec 3<&-
# Ogni posto, uno per uno. Le etichette che puntano dritte a un albero (una cartella) o a un file si aprono sempre,
# perché «log --all» le salta. I salvataggi non si rileggono qui: dove sta ogni chiave lo trova dove_stanno.
POSTO_ATTUALE=-1
for i in ${POSTI[@]+"${!POSTI[@]}"}; do
  if [[ "${POSTI[$i]}" == "$ATTUALE" ]]; then POSTO_ATTUALE=$i; fi
  case "${TIPI[$i]}" in
    commit) continue ;;
    tree) git_vero ls-tree -r -z --name-only "${PUNTE[$i]}" > "$ELENCO"; leggi_chiavi ;;
    *) ILLEGGIBILI+=("${POSTI[$i]}"); continue ;;
  esac
  ALBERI+=("//${PUNTE[$i]}" ${TROVATE[@]+"${TROVATE[@]}"})
  for file in ${TROVATE[@]+"${TROVATE[@]}"}; do
    nuovo=1
    for gia in ${CHIAVI[@]+"${CHIAVI[@]}"}; do [[ "$gia" != "$file" ]] || nuovo=0; done
    [[ $nuovo -eq 0 ]] || CHIAVI+=("$file")
  done
done
# Il lavoro è già salvato, ma fuori dai rami: tornare su un ramo vecchio lo farebbe sparire dalla cartella. Un ramo nuovo
# fatto da qui tiene tutto dov'è («checkout -b» e non «switch -c», che si rifiuta a metà di un riordino della storia).
CONSIGLIO_RAMO="Il tuo lavoro è salvato: crea un ramo nuovo da qui (git checkout -b importazione-$STAMP)"
if [[ ${#CHIAVI[@]} -gt 0 || ${#ILLEGGIBILI[@]} -gt 0 ]]; then
  if [[ $NO_GITHUB -eq 1 ]]; then
    echo "   ATTENZIONE: nella storia c'è una chiave: prima di spingere a mano, cambiala e ripulisci la storia."
    elenca
  elif [[ $CHIAVI_CAMBIATE -eq 1 && "$ATTUALE" == "$(luogo HEAD)" ]]; then
    echo "Errore: non posso spingere: il progetto non è su un ramo (il salvataggio attuale è fuori dai rami) e git non sa con che nome mandarlo su GitHub." >&2
    elenca >&2
    echo "Non ho spinto niente su GitHub. $CONSIGLIO_RAMO e rilancia con --ho-cambiato-le-chiavi." >&2
    exit 1
  elif [[ $CHIAVI_CAMBIATE -eq 1 ]]; then
    echo "   ATTENZIONE: hai scritto --ho-cambiato-le-chiavi. Questi file sono nella storia; con questa spinta parte solo il ${ATTUALE}:"
    elenca spinta
  else
    echo "Errore: la chiave è nella storia: cambiala e ripulisci la storia." >&2
    elenca >&2
    echo "Non ho spinto niente su GitHub. Se hai già cambiato le chiavi, rilancia con --ho-cambiato-le-chiavi." >&2
    exit 1
  fi
elif [[ $NO_GITHUB -eq 0 && "$ATTUALE" == "$(luogo HEAD)" ]]; then
  echo "Errore: non posso spingere: il progetto non è su un ramo (il salvataggio attuale è fuori dai rami) e git non sa con che nome mandarlo su GitHub." >&2
  echo "Non ho spinto niente su GitHub. $CONSIGLIO_RAMO e rilancia." >&2
  exit 1
fi

# 5. Repository GitHub privato
if [[ $NO_GITHUB -eq 1 ]]; then
  echo "5/5 --no-github: salto la creazione del repository"
elif git remote get-url origin >/dev/null 2>&1; then
  RAMO_SOLO=""
  echo "5/5 Esiste già il remote origin ($(git remote get-url origin)): faccio solo push"
  come_da_solo git push -u origin HEAD
else
  echo "5/5 Creo il repository privato '$REPO_NAME' e faccio push"
  come_da_solo gh repo create "$REPO_NAME" --private --source=. --remote=origin --push
fi

echo
# «Fatto» da solo vuol dire che è arrivato tutto. Negli altri casi si dice che cosa è rimasto fuori e cosa fare.
FUORI_DAI_RAMI=0
if [[ $NO_GITHUB -eq 1 && "$ATTUALE" == "$(luogo HEAD)" ]]; then FUORI_DAI_RAMI=1; fi
if [[ $CONTROLLATO -eq 1 && ${#FUORI[@]} -eq 0 && -z "$RAMO_SOLO" && $FUORI_DAI_RAMI -eq 0 ]]; then
  echo "Fatto. Backup: $BACKUP"
  exit 0
fi
echo "Finito, ma leggi qui sotto: non è tutto a posto. Backup: $BACKUP"
if [[ $CONTROLLATO -eq 0 ]]; then
  echo "- Non sono riuscito a controllare se è entrato tutto nel salvataggio. Guardalo tu con: git status"
fi
if [[ ${#FUORI[@]} -gt 0 ]]; then
  echo "- Queste modifiche NON sono nel salvataggio, perché il file sta nella parte del progetto non scaricata. Sul computer restano:"
  for file in "${FUORI[@]}"; do
    if e_chiave "$file"; then
      printf '   %s (di solito contiene chiavi: non salvarlo)\n' "$file"
    else
      printf '   %s\n' "$file"
    fi
  done
  echo "  Per salvare un file (solo se dentro non ci sono chiavi): git update-index --no-skip-worktree -- <file>,"
  echo "  poi git add --sparse -- <file>, git commit$([[ $NO_GITHUB -eq 1 ]] || echo " e git push")."
fi
if [[ -n "$RAMO_SOLO" ]]; then
  echo "- Su GitHub è arrivato solo il ramo di lavoro $RAMO_SOLO. Il ramo principale $PRINCIPALE è rimasto sul computer."
  echo "  Per mandare anche quello: git push origin $PRINCIPALE"
  if [[ ${#CHIAVI[@]} -gt 0 || ${#ILLEGGIBILI[@]} -gt 0 ]]; then
    echo "  Prima guarda l'elenco qui sopra: spingi solo se quelle chiavi le hai già cambiate."
  fi
fi
if [[ $FUORI_DAI_RAMI -eq 1 ]]; then
  echo "- Il salvataggio attuale è fuori dai rami. $CONSIGLIO_RAMO."
fi
