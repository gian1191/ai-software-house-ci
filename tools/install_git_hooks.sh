#!/bin/sh
# Accende il lucchetto di git (pre-push: protegge main e sviluppo) per questo progetto e le sue cartelle di lavoro.
#   sh tools/install_git_hooks.sh                         dai file del progetto (tools/git-hooks), come sempre
#   sh tools/install_git_hooks.sh fuori [da-sola|chiedi]  G57b: da una copia FUORI dai file del progetto
#   sh tools/install_git_hooks.sh dentro                  torna indietro: la copia fuori finisce nella scorta
# La copia fuori sta nella cartella di git (.git/hooks/casa): riportare indietro il progetto o togliere una sua cartella
# non la tocca. È sempre quella di main, presa da GitHub in quel momento. La mette Titolare dal Terminale; dopo una
# promozione la aggiorna la casa, ma solo con «da-sola». Mai una sessione di Claude. Lo stato lo legge
# tools/hooks/lucchetto_fuori.py.
cd "$(dirname "$0")/.." || exit 1
fermo() { echo "Lucchetto dei rami: $*" >&2; exit 1; }

if [ -z "${1:-}" ]; then
  chmod +x tools/git-hooks/*
  git config core.hooksPath tools/git-hooks
  echo "Hook attivati: $(git config --get core.hooksPath) (pre-push protegge main e sviluppo)."
  exit 0
fi

case "$1 ${2:-}" in "fuori "|"fuori da-sola"|"fuori chiedi"|"dentro ") ;; *) fermo "non conosco «$*». Si usa: fuori, fuori da-sola, fuori chiedi, dentro." ;; esac
[ -z "${CLAUDECODE:-}${CLAUDE_CODE_ENTRYPOINT:-}" ] || fermo "questa copia la cambia Titolare dal Terminale, o la casa: mai una sessione di Claude."
# Una sessione di solito non ha un terminale, e qui si ferma. È un inciampo, non un muro: chi lancia programmi con lo stesso
# utente può farsi un terminale finto. Le forme scritte in chiaro le ferma prima il guardiano (tools/hooks/main_protetto.py).
[ "$1" = fuori ] || [ -t 0 ] || fermo "la copia si toglie solo scrivendo il comando in un Terminale. Non ho cambiato niente."
# Con le impostazioni della copia rovinate git non risponde a niente: allora vale la cartella .git che si vede qui.
comune="$(git rev-parse --git-common-dir 2>/dev/null)" || comune=.git
[ -d "$comune" ] || fermo "qui non c'è un progetto git."
comune="$(cd "$comune" && pwd -P)"
fuori="$comune/hooks/casa"
nuova="$comune/hooks/casa.nuova"
scorta="$comune/hooks/scorta-lucchetto/$(date +%Y%m%d-%H%M%S)-$$"
acceso() { git config --get core.hooksPath; }
buono() { [ -x "$1" ] && [ "$(git hash-object --no-filters "$1")" = "$(git rev-parse "origin/main:tools/git-hooks/pre-push")" ]; }

if [ "$1" = fuori ]; then  # prima si prende quella buona: se non arriva, non si tocca niente
  # impostazioni della copia rovinate: si tolgono subito, si riscrivono fra poco
  [ ! -e "$fuori/impostazioni" ] || git config --file "$fuori/impostazioni" --list >/dev/null 2>&1 || rm -rf "$fuori/impostazioni"
  git rev-parse --git-dir >/dev/null || fermo "le impostazioni di git sono rovinate: non ho cambiato niente. Dillo a Claude."
  git fetch --quiet origin "+refs/heads/main:refs/remotes/origin/main" || fermo "GitHub non risponde: non ho cambiato niente. Riprova più tardi."
  git rev-parse --quiet --verify "origin/main:tools/git-hooks/pre-push" >/dev/null || fermo "in main non c'è il lucchetto: non ho cambiato niente."
fi
mkdir -p "$scorta" && cp -p "$comune/config" "$scorta/config" || fermo "non riesco a fare la copia di scorta: non ho cambiato niente."
{ [ ! -e "$fuori" ] && [ ! -L "$fuori" ]; } || cp -R "$fuori" "$scorta/casa" || fermo "non riesco a fare la copia di scorta: non ho cambiato niente."

if [ "$1" = dentro ]; then
  git config --file "$comune/config" --unset-all include.path '^hooks/casa/impostazioni$'
  [ -z "$(git config --file "$comune/config" --get-all include.path '^hooks/casa/impostazioni$')" ] || fermo "non riesco a cambiare le impostazioni di git: non ho tolto niente."
  rm -rf "$fuori"
  echo "Lucchetto dei rami: tolta la copia fuori dal progetto. Adesso vale $(acceso). Scorta: $scorta"
  exit 0
fi

# La copia nuova si prepara tutta da un'altra parte e si guarda se è buona: finché non lo è, quella di prima resta com'è.
scelta="${2:-$(git config --file "$fuori/impostazioni" --get casa.lucchetto 2>/dev/null)}"
rm -rf "$nuova"
mkdir "$nuova" && git cat-file blob "origin/main:tools/git-hooks/pre-push" > "$nuova/pre-push" && chmod 755 "$nuova/pre-push" \
  && git config --file "$nuova/impostazioni" core.hooksPath "$fuori" \
  && git config --file "$nuova/impostazioni" casa.lucchetto "${scelta:-chiedi}" \
  && cp -p "$comune/config" "$nuova/config" && printf '\n[include]\n\tpath = hooks/casa/impostazioni\n' >> "$nuova/config" \
  && buono "$nuova/pre-push" \
  || { rm -rf "$nuova"; fermo "non riesco a scrivere la copia (il disco è pieno?). Non ho cambiato niente, il lucchetto è quello di prima."; }

# Un collegamento, o un file con quel nome, porterebbe fuori strada: lì ci deve essere una cartella vera.
[ -d "$fuori" ] && [ ! -L "$fuori" ] || rm -rf "$fuori"
mkdir -p "$fuori"
for nome in pre-push impostazioni; do  # ogni file prende il posto del vecchio in un colpo solo: il lucchetto non manca mai
  [ ! -d "$fuori/$nome" ] || rm -rf "$fuori/$nome"
  mv -f "$nuova/$nome" "$fuori/$nome"
done
# In fondo alle impostazioni di git: vince l'ultima riga, quindi un «core.hooksPath» scritto prima (o dopo, da una
# versione vecchia di questo programma: git lo mette nella sezione [core], più in alto) non spegne la copia fuori.
[ "$(acceso)" = "$fuori" ] || mv -f "$nuova/config" "$comune/config"
rm -rf "$nuova"
if [ "$(acceso)" != "$fuori" ] || ! buono "$fuori/pre-push"; then
  mv -f "$scorta/config" "$comune/config"
  rm -rf "$fuori"
  { [ ! -e "$scorta/casa" ] && [ ! -L "$scorta/casa" ]; } || cp -R "$scorta/casa" "$fuori"
  fermo "la copia non si accende (di solito un'altra impostazione di git vince su questa): ho rimesso tutto com'era. Dillo a Claude."
fi
echo "Lucchetto dei rami acceso fuori dai file del progetto: $fuori (uguale a quello di main). Scorta: $scorta"
