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

command -v git >/dev/null || { echo "Errore: git non trovato." >&2; exit 1; }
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

# 2. Git
if git rev-parse --is-inside-work-tree >/dev/null 2>&1 && [[ "$(git rev-parse --show-toplevel)" == "$PROJECT" ]]; then
  echo "2/5 Il progetto è già un repository git: salto git init"
else
  echo "2/5 git init"
  git init -q -b main
fi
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
PY="$HOUSE/.venv/bin/python"; [[ -x "$PY" ]] || PY=python3
REPO_ARGS=()
if [[ $NO_GITHUB -eq 0 ]] && ! git remote get-url origin >/dev/null 2>&1; then
  OWNER="$(gh api user -q .login 2>/dev/null || true)"
  if [[ -n "$OWNER" ]]; then REPO_ARGS=(--github-repo "$OWNER/$REPO_NAME"); fi
fi
echo "3/5 house-config.json"
"$PY" "$HOUSE/tools/project_config.py" "$PROJECT" ${REPO_ARGS[@]+"${REPO_ARGS[@]}"} | sed 's/^/   /'

# Se .env o file di database erano già tracciati, li togliamo dall'indice (restano sul disco)
for pat in '.env' '.env.*' '*.sqlite' '*.sqlite3' '*.db'; do
  git ls-files -z -- "$pat" ':(glob)**/'"$pat" 2>/dev/null | grep -qz . && {
    echo "   Attenzione: file '$pat' già tracciati, li tolgo da git (restano sul disco)"
    git rm -r -q --cached --ignore-unmatch -- "$pat" ':(glob)**/'"$pat" || true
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
ELENCO="$(mktemp "${TMPDIR:-/tmp}/import.XXXXXX")"
trap 'rm -f "$ELENCO" "$ELENCO.tipi"' EXIT  # gli elenchi spariscono alla fine, anche se lo script si ferma a metà

# 4. Commit
echo "4/5 Commit"
git add -A
# Una chiave che sta solo sul disco non entra mai nel salvataggio dello script, anche se una sottocartella la
# riaccende nel suo .gitignore o se era già messa da parte con «git add»: esce dall'indice e resta sul disco.
git_vero diff --cached --name-only --diff-filter=A --no-renames -z > "$ELENCO"
leggi_chiavi
for file in ${TROVATE[@]+"${TROVATE[@]}"}; do
  if ! motivo="$(git --literal-pathspecs rm -q --cached -- "$file" 2>&1)"; then
    echo "Errore: non riesco a togliere dal salvataggio questa chiave: $file" >&2
    echo "Di solito succede perché il file è segnato da saltare (skip-worktree) o sta fuori dalla parte del progetto scaricata (sparse-checkout)." >&2
    echo "Non ho salvato niente e non ho spinto niente su GitHub. Toglila tu, il file resta sul disco: git rm --cached --sparse -- <file>. Poi rilancia." >&2
    printf 'Il messaggio di git: %s\n' "$motivo" >&2
    exit 1
  fi
  echo "   l'ho trovata sul disco: non la salvo: $file"
done
if [[ ${#TROVATE[@]} -gt 0 ]]; then
  echo "   Consiglio: mettila fra i file ignorati (nel .gitignore della sua cartella), altrimenti un salvataggio fatto a mano la riprende."
fi
if git diff --cached --quiet; then
  echo "   Niente da committare"
else
  git -c user.name="${GIT_AUTHOR_NAME:-$(git config user.name || echo Ai-Software-House)}" \
      -c user.email="${GIT_AUTHOR_EMAIL:-$(git config user.email || echo noreply@localhost)}" \
      commit -q -m "Import in Ai-Software-House"
fi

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
elenca() {  # una riga per file, con i primi 5 posti dove sta; con «spinta» dice anche se parte con questa spinta
  local i j luoghi quanti parte riga
  for i in ${CHIAVI[@]+"${!CHIAVI[@]}"}; do
    luoghi="" quanti=0 parte=0
    for j in ${DOVE_FILE[@]+"${!DOVE_FILE[@]}"}; do
      if [[ "${DOVE_FILE[$j]}" == "${CHIAVI[$i]}" ]]; then
        quanti=$((quanti + 1))
        if [[ $quanti -le 5 ]]; then luoghi="${luoghi:+$luoghi, }${DOVE_LUOGO[$j]}"; fi
        if [[ "${DOVE_LUOGO[$j]}" == "$ATTUALE" ]]; then parte=1; fi
      fi
    done
    if [[ $quanti -gt 5 ]]; then luoghi="$luoghi e altri $((quanti - 5))"; fi
    riga="file trovato"
    if [[ "${1:-}" == spinta ]]; then
      riga="resta fuori da questa spinta"; [[ $parte -eq 0 ]] || riga="parte con questa spinta"
    fi
    printf '   %s: %s (%s)\n' "$riga" "${CHIAVI[$i]}" "$luoghi"
  done
  for i in ${ILLEGGIBILI[@]+"${ILLEGGIBILI[@]}"}; do
    printf '   %s: punta dritta a un file senza nome, non so leggerlo: guardalo a mano\n' "$i"
  done
}

if ! chiavi_nei_salvataggi --all; then
  echo "Errore: un ramo è rotto, non posso controllare la storia. Non ho spinto niente su GitHub." >&2
  exit 1
fi
CHIAVI=(${TROVATE[@]+"${TROVATE[@]}"}) DOVE_FILE=() DOVE_LUOGO=() ILLEGGIBILI=() RIFERIMENTI=() TIPI=() POSTI=()
ATTUALE="$(luogo "$(git symbolic-ref -q HEAD || echo HEAD)")"  # il ramo che parte con la spinta dello script
# Tutti i riferimenti in un colpo solo, e in un altro colpo solo il tipo di quello a cui puntano, aperto fino in
# fondo (un'etichetta di un'etichetta di un albero è un albero).
git_vero for-each-ref --format='%(refname)' > "$ELENCO"
while IFS= read -r rif; do RIFERIMENTI+=("$rif") POSTI+=("$(luogo "$rif")"); done < "$ELENCO"
sed 's/$/^{}/' "$ELENCO" | git_vero cat-file --batch-check='%(objecttype)' > "$ELENCO.tipi"
while IFS= read -r tipo; do TIPI+=("$tipo"); done < "$ELENCO.tipi"
if ! git symbolic-ref -q HEAD >/dev/null; then RIFERIMENTI+=(HEAD) TIPI+=(commit) POSTI+=("$(luogo HEAD)"); fi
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
        RIFERIMENTI+=("$punta") TIPI+=(commit) POSTI+=("salvataggio attuale del worktree $cartella")
      fi ;;
  esac
done
exec 3<&-
# Ogni riferimento, uno per uno. Le etichette che puntano dritte a un albero (una cartella) o a un file si aprono
# sempre, perché «log --all» le salta. I salvataggi si rileggono solo se «log --all» ha trovato una chiave, per
# dire dove sta: con centinaia di etichette rileggere tutta la storia per ognuna costa decine di secondi.
for i in ${RIFERIMENTI[@]+"${!RIFERIMENTI[@]}"}; do
  rif="${RIFERIMENTI[$i]}" tipo="${TIPI[$i]}" TROVATE=()
  case "$tipo" in
    commit) [[ ${#CHIAVI[@]} -eq 0 ]] || chiavi_nei_salvataggi "$rif" ;;
    tree) git_vero ls-tree -r -z --name-only "$rif^{}" > "$ELENCO"; leggi_chiavi ;;
    *) ILLEGGIBILI+=("${POSTI[$i]}") ;;
  esac
  for file in ${TROVATE[@]+"${TROVATE[@]}"}; do
    DOVE_FILE+=("$file"); DOVE_LUOGO+=("${POSTI[$i]}")
    nuovo=1
    for gia in ${CHIAVI[@]+"${CHIAVI[@]}"}; do [[ "$gia" != "$file" ]] || nuovo=0; done
    [[ $nuovo -eq 0 ]] || CHIAVI+=("$file")
  done
done
if [[ ${#CHIAVI[@]} -gt 0 || ${#ILLEGGIBILI[@]} -gt 0 ]]; then
  if [[ $NO_GITHUB -eq 1 ]]; then
    echo "   ATTENZIONE: nella storia c'è una chiave: prima di spingere a mano, cambiala e ripulisci la storia."
    elenca
  elif [[ $CHIAVI_CAMBIATE -eq 1 && "$ATTUALE" == "$(luogo HEAD)" ]]; then
    echo "Errore: non posso spingere: il progetto non è su un ramo (il salvataggio attuale è fuori dai rami) e git non sa con che nome mandarlo su GitHub." >&2
    elenca >&2
    echo "Non ho spinto niente su GitHub. Torna su un ramo (git switch <ramo>) e rilancia con --ho-cambiato-le-chiavi." >&2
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
  echo "Non ho spinto niente su GitHub. Torna su un ramo (git switch <ramo>) e rilancia." >&2
  exit 1
fi

# 5.Repository GitHub privato
if [[ $NO_GITHUB -eq 1 ]]; then
  echo "5/5 --no-github: salto la creazione del repository"
elif git remote get-url origin >/dev/null 2>&1; then
  echo "5/5 Esiste già il remote origin ($(git remote get-url origin)): faccio solo push"
  git push -u origin HEAD
else
  echo "5/5 Creo il repository privato '$REPO_NAME' e faccio push"
  gh repo create "$REPO_NAME" --private --source=. --remote=origin --push
fi

echo
echo "Fatto. Backup: $BACKUP"
