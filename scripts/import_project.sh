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

# .gitignore: aggiunge solo le righe mancanti
touch .gitignore
for line in ".env" ".env.*" "!.env.example" "node_modules/" "venv/" ".venv/" "__pycache__/" \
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

# 4. Commit
echo "4/5 Commit"
git add -A
if git diff --cached --quiet; then
  echo "   Niente da committare"
else
  git -c user.name="${GIT_AUTHOR_NAME:-$(git config user.name || echo Ai-Software-House)}" \
      -c user.email="${GIT_AUTHOR_EMAIL:-$(git config user.email || echo noreply@localhost)}" \
      commit -q -m "Import in Ai-Software-House"
fi

# Chiavi nei salvataggi: toglierle adesso non basta, la spinta porta su GitHub anche quelli vecchi.
# Si guarda tutta la storia vera (anche altri rami, unioni e cambi di nome), prima di spingere.
if [[ $NO_GITHUB -eq 0 ]]; then
  ELENCO="$(mktemp "${TMPDIR:-/tmp}/import.XXXXXX")"
  trap 'rm -f "$ELENCO"' EXIT  # l'elenco sparisce anche se lo script si ferma a metà
  # GIT_GRAFT_FILE=/dev/null: un file .git/info/grafts non può nascondere un salvataggio al controllo.
  GIT_GRAFT_FILE=/dev/null git --no-replace-objects log --all --root --diff-merges=separate --no-renames --no-show-signature \
    --diff-filter=A --name-only --format= -z > "$ELENCO"
  sort -z -u -o "$ELENCO" "$ELENCO"
  CHIAVI=()
  shopt -s nocasematch
  exec 3< "$ELENCO"
  while IFS= read -r -d '' file <&3; do
    case "${file##*/}" in
      .env.example) ;;
      .env|.env.*|*.env|*.pem|*.key|credentials*.json) CHIAVI+=("$file") ;;
    esac
  done
  exec 3<&-
  shopt -u nocasematch
  rm -f "$ELENCO"
  if [[ ${#CHIAVI[@]} -gt 0 ]]; then
    if [[ $CHIAVI_CAMBIATE -eq 1 ]]; then
      echo "   ATTENZIONE: hai scritto --ho-cambiato-le-chiavi: questi file vanno su GitHub insieme alla storia:"
      printf '     %s\n' "${CHIAVI[@]}"
    else
      echo "Errore: la chiave è nella storia: cambiala e ripulisci la storia." >&2
      printf '   file trovato: %s\n' "${CHIAVI[@]}" >&2
      echo "Non ho spinto niente su GitHub. Se hai già cambiato le chiavi, rilancia con --ho-cambiato-le-chiavi." >&2
      exit 1
    fi
  fi
fi

# 5. Repository GitHub privato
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
