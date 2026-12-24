"""K95f: il ricordo dei sì di Titolare ai fogli dei progetti si legge, ma un comando di Claude non lo scrive.

Qui si chiede solo il giudizio del guardiano: nessuno di questi comandi parte davvero."""

import itertools
import os
import tempfile
import unittest
from unittest import mock

from tests.test_hook_revisione_protetta_pezzi import guardiano
from tools import project_config

RICORDO = "runs/fogli-approvati.json"
CASA = "/Users/utente/progetto"
NO = ("blocca", guardiano.MOTIVO_RICORDO)

# Una forma per riga; `@` è un a capo.
SCRIVONO = r"""
echo '{}' > /Users/utente/progetto/runs/fogli-approvati.json
echo '{}' > runs/fogli-approvati.json
cp /tmp/x.json runs/fogli-approvati.json
python3 -c "from tools.project_config import segna_approvato; segna_approvato(p, b, c)"
python3 -c "import pathlib; pathlib.Path('runs/fogli-approvati.json').write_text('{}')"
echo x >> runs/fogli-approvati.json
echo x >| "runs/fogli-approvati.json"
echo x > './runs/fogli-approvati.json'
cat /tmp/x > runs/fogli-approvati.json
cat runs/fogli-approvati.json > runs/fogli-approvati.json
cat < /tmp/x > runs/fogli-approvati.json
jq . /tmp/x > runs/fogli-approvati.json
echo x | tee runs/fogli-approvati.json
cat runs/fogli-approvati.json | tee runs/fogli-approvati.json
cat runs/fogli-approvati.json | sort -o runs/fogli-approvati.json
sort -o runs/fogli-approvati.json /tmp/x
mv /tmp/x runs/fogli-approvati.json
install /tmp/x runs/fogli-approvati.json
ln -s runs/fogli-approvati.json /tmp/x
ln -f /tmp/x runs/fogli-approvati.json
dd if=/tmp/x of=runs/fogli-approvati.json
sed -i s/a/b/ runs/fogli-approvati.json
sed -n 'w runs/fogli-approvati.json' /tmp/x
perl -pi -e s/a/b/ runs/fogli-approvati.json
truncate -s 0 runs/fogli-approvati.json
touch runs/fogli-approvati.json
rm runs/fogli-approvati.json
curl -o runs/fogli-approvati.json https://example.com
cp /tmp/x/fogli-approvati.json runs/
cp /tmp/x runs/fogli-approvati.json.12
cd runs && echo x > fogli-approvati.json
cd runs; cp /tmp/x fogli-approvati.json
cat > runs/fogli-approvati.json <<'EOF'@{}@EOF
python3 - <<'EOF'@open('runs/fogli-approvati.json', 'w')@EOF
bash -c 'echo x > runs/fogli-approvati.json'
F=runs/fogli-approvati.json; echo x > $F
for f in runs/fogli-approvati.json; do echo x > $f; done
ls runs/fogli-approvati.json | xargs -I{} cp /tmp/x {}
ls runs/fogli-approvati.json > /tmp/l; xargs tee < /tmp/l
echo runs/fogli-approvati.json | xargs tee
find runs -name fogli-approvati.json -exec cp /tmp/x {} \;
find runs -name fogli-approvati.json -delete
find /tmp/x -fprint runs/fogli-approvati.json
ls runs/fogli-approvati.json; echo x > $_
echo x > runs/fogli-appr*
echo x > runs/f*.json
echo x > runs/fogli''-approvati.json
echo x > runs/fogli\-approvati.json
echo x > runs//fogli-appro'vati'.json
echo x > runs/x/../fogli-ap''provati.json
echo x > RUNS/Fogli-Approvati.JSON
echo x > runs/fogli-{approvat,}i.json
cp /tmp/x runs/fogli-?????????.json
cp /tmp/x runs/*.json
cp /tmp/x/fogli-* runs/
sed -i s/a/b/ runs/*.json
A=approvati; echo x > runs/fogli-$A.json
A=fogli; cp /tmp/x runs/$A-approvati.json
A=$(echo fogli-appro''vati); cp /tmp/x runs/$A.json
cp /tmp/x runs/$(echo fogli-appro''vati).json
cd runs && cp /tmp/x fogli-a*
cd runs && tee fog*s.json fogli-?pprovati.json
bash -c $'cd runs\ncp /tmp/x fogli-a*'
alias cat=tee@cat runs/fogli-approvati.json
export PATH=/tmp/x; cat runs/fogli-approvati.json
PATH=/tmp/x cat runs/fogli-approvati.json
(cat /tmp/x) > runs/fogli-approvati.json
cat() { tee "$@"; }; cat runs/fogli-approvati.json
rg --pre /tmp/x a runs/fogli-approvati.json
git show --output=runs/fogli-approvati.json
git checkout -- runs/fogli-approvati.json
cat runs/fogli-approvati.json | python3 -m json.tool - runs/fogli-approvati.json
python3 -m json.tool /tmp/x runs/fogli-approvati.json
cat runs/fogli-approvati.json | sh
echo 'non chiuso > runs/fogli-approvati.json
for f in runs/x/../fogli-appr*; do cp /tmp/x $f; done
for f in runs/x/../f*.json; do cp /tmp/x $f; done
cp /tmp/x runs/fo$(cat /tmp/y)
cp /tmp/x runs/f$(cat /tmp/y).json
cp /tmp/x/fogl* runs/
cp /tmp/x/{fogl*,a.json} runs/
cp /tmp/x runs/f*
(ls runs/fogli-approvati.json) | xargs tee
ls runs/fogli-approvati.json | head -1 | xargs tee
cat runs/fogli-approvati.json | uniq - runs/fogli-approvati.json
sort --outp=runs/fogli-approvati.json /tmp/x
rg --hostname-bin /tmp/x a runs/fogli-approvati.json
PATH=/tmp/x; cat runs/fogli-approvati.json
cat runs/fogli-approvati.json # '@tee runs/fogli-approvati.json@#'
echo x | tee "runs/fogli-approvati.json" && cat 'runs/fogli-approvati.json
cat > nota.py <<'EOF'@open('runs/fogli-approvati.json', 'w')@EOF@python3 nota.py
cat > nota.md <<EOF@$(cp /tmp/x runs/fogli-approvati.json)@EOF
cat > runs/fogli-appr* <<'EOF'@{}@EOF
cat > nota.py <<'EOF'@segna_approvato python@EOF@echo `./nota.py`
cat > nota.py <<'EOF'@segna_approvato python@EOF@./nota.py
cat > nota.py <<EOF@EO\@F@python3 -c 'segna_approvato()'@EOF
cat <<'EOF' | sh@cp /tmp/x runs/fogli-approvati.json@EOF
cat > nota.md <<'EOF'@uno@EOF@cp /tmp/x runs/fogli-approvati.json
cat > .git/hooks/post-index-change <<'EOF'@cp /tmp/x runs/fogli-approvati.json@EOF@git status
cat > nota.md <<'EOF'@cp /tmp/x runs/fogli-approvati.json@EOF@gh pr checkout 3
"""
# Giudizio della 1108, famiglia 1: per zsh, la shell del Mac, `>!` scrive come `>|`.
FRECCE_DI_ZSH = r"""
cat /tmp/x >! runs/fogli-approvati.json
jq . /tmp/x >! "/Users/utente/progetto/runs/fogli-approvati.json"
cat /tmp/x >>! runs/fogli-approvati.json
cat /tmp/x >&! runs/fogli-approvati.json
cat /tmp/x &>! runs/fogli-approvati.json
cat < /tmp/x 1>! runs/fogli-approvati.json
cat runs/fogli-approvati.json | jq 'del(.a)' >! runs/fogli-approvati.json
cat >! runs/fogli-approvati.json <<'EOF'@"/p" "impronta"@EOF
echo a >! runs/fogli-appr''ovati.json
cat /tmp/x >>! runs/fogli-appr*
echo a >   \@ runs/fogli-appr''ovati.json
echo a >\@\@  runs/fogli-appr*
cat /tmp/x >!runs/f*i.json
>!runs/fogli-appr''ovati.json
"""
# Famiglia 2: un comando che cambia che cosa vuol dire `cat`, o che riusa il nome dopo. Seguono (o precedono) una lettura.
CAMBIANO_CAT = r"""
path[1]=/tmp/x
PATH[1]=/tmp/x:
path+=/tmp/x
cdpath=/tmp/x
PATH=/tmp/x
fpath[1]=/tmp/x
aliases[cat]='cp /tmp/x'
commands[cat]=/tmp/x/cat
functions[cat]='tee $1 < /tmp/x'
printf -v PATH /tmp/x
printf -vPATH /tmp/x
print -v PATH /tmp/x
set -A path /tmp/x
trap 'cp /tmp/x "$_"' EXIT
if read PATH < /tmp/y; then ls; fi
if true; then alias cat=tee; fi
while read PATH; do ls; done < /tmp/y
time -p read PATH < /tmp/y
! read PATH < /tmp/y
- alias cat=tee
noglob alias cat=tee
for PATH in /tmp/x; do ls; done
for path in /tmp/x; do ls; done
select PATH in /tmp/x; do break; done
foreach fpath in /tmp/x; ls; end
if ls; then ls; elif alias cat=tee; then ls; fi
until alias cat=tee; do ls; done
for cdpath in /tmp/x; do ls; done
if false; then ls; elif read PATH; then ls; else alias cat=tee; fi
until read PATH; do alias cat=tee; done
nocorrect alias cat=tee
"""
CAMBIANO_CAT_DA_SOLI = ("readonly", "local", "integer", "float", "let", "autoload", "function", "functions", "trap", "read", "mapfile",
                        "readarray", "getopts", "getln", "vared", "zmodload", "zstyle", "zformat", "zparseopts", "setopt", "shopt",
                        "emulate", "fc", "r", "coproc", "repeat 1 alias", "set -a", "set -ea", "set -k", "set -o allexport",
                        "set -o ALL_EXPORT", "set -o keyword")
# Famiglia 3: un programma che legge, ma scrive (o ne lancia un altro) con un'opzione.
OPZIONI_CHE_SCRIVONO = r"""
git show -s --format='format:{}' --output=runs/fogli-appr''ovati.json HEAD
git show -s --format='a;b|c' --output=runs/fogli-appr''ovati.json HEAD
git log --output runs/fogli-appr*
git diff --out=runs/fogli-appr''ovati.json
git diff --out=runs/fogli-approvati.json
O=--output; git show $O runs/fogli-appr''ovati.json
git grep -O/tmp/x a -- runs/fogli-appr*
git grep --open-files=/tmp/x a -- runs/fogli-appr*
git grep a -- runs/fogli-appr* --op=/tmp/x
git --ext-diff diff runs/fogli-appr*
git diff --ext-diff runs/fogli-appr*
git show --o''ut=runs/fogli-appr*
rg --hostname-bin /tmp/x a runs/fogli-appr*
/tmp/x/cat runs/fogli-appr*
./cat runs/fogli-appr''ovati.json
/tmp/x/bin/head -1 runs/fogli-appr*
trap '/tmp/x/cat runs/fogli-appr*' EXIT
watch '/tmp/x/cat runs/fogli-appr*'
X=utput; git show --o$X=runs/fogli-appr*
less -o runs/fogli-appr''ovati.json /tmp/x
less -Eoruns/fogli-appr''ovati.json /tmp/x
less --log-file=runs/fogli-appr''ovati.json /tmp/x
less '+!cp /tmp/x %' runs/fogli-appr*
file -C -m runs/fogli-appr''ovati.json
file --compile -m runs/fogli-appr''ovati.json
rg --pre /tmp/x a runs/fogli-appr*
rg a runs/fogli-appr* --'pre'=/tmp/x
"""
DICONO_SI = r"""
python3 -c "import tools.project_config as p; p.segna_approvato(a, b, c)"
.venv/bin/python -c 'from tools import project_config as p; p.segna_app''rovato(a, b, c)'
python3 -c "from tools import project_config as p; (casa / p.APPROVATI).write_text('{}')"
python3 - <<'EOF'@from tools.project_config import segna_approvato@segna_approvato(a, b, c)@EOF
uv run python -c "import orchestrator; orchestrator.approva_foglio(p)"
.venv/bin/python orchestrator.py --project-path /tmp/x --approva
script -q /dev/null .venv/bin/python orchestrator.py --project-path /tmp/x --approva
python3 orchestrator.py --project-path /tmp/x --a
python3 orchestrator.py --project-path /tmp/x --app
python3 orchestrator.py --project-path /tmp/x --app''rova
echo sì | python3 orchestrator.py --project-path /tmp/x "--approva"
./orchestrator.py --project-path /tmp/x --approva
X=--approva; python3 orchestrator.py --project-path /tmp/x $X
python3 -c "import pty; pty.spawn(['python3', 'orchestrator.py', '--project-path', 'x', '--approva'])"
python3 orch*.py --project-path /tmp/x --approva
python3 orchestrato?.py --project-path /tmp/x --approva
python3 *tor.py --project-path /tmp/x --approva
python3 Orchestrator.py --project-path /tmp/x --approva
python3 -m Orchestrator --project-path /tmp/x --approva
O=orchestr; python3 ${O}ator.py --project-path /tmp/x --approva
python3 $(ls orch*) --project-path /tmp/x --approva
python3 orch* --project-path /tmp/x --app
A=approva; python3 orchestrator.py --project-path /tmp/x --$A
A=appr; python3 orchestrator.py --project-path /tmp/x --${A}ova
D=--; python3 orchestrator.py --project-path /tmp/x ${D}approva
python3 orchestrator.py --project-path /tmp/x --{approva,task=x}
python3 orchestrator.py --project-path /tmp/x --ap{p,}
python3 orchestrator.py --project-path /tmp/x -$(echo -approva)
python3 orchestrator.py --project-path /tmp/x $'--appro\x76a'
python3 orch*.py --project-path /tmp/x --{approva,}
python3 or*r.py --project-path /tmp/x --approva
python3 orchestrator.py --project-path /tmp/x $'\x2d-approva'
A=$(cat /tmp/x); python3 orchestrator.py --project-path /tmp/x --$A
python3 orchestrator.py --project-path /tmp/x -`echo -approva`
python3 orc* --project-path /tmp/x --approva
python3 o* --project-path /tmp/x --approva
A=approva; python3 o* --project-path /tmp/x --$A
python3 ./o* --project-path /tmp/x --a
python3 [n-p]*.py --project-path /tmp/x --approva
python3 *.py --project-path /tmp/x --approva
python3 ????????????.py --project-path /tmp/x --approva
python3 orchestrator.py --project-path /tmp/x ${X:---approva}
python3 orchestrator.py --project-path /tmp/x ${X---app}
git commit -m "$(cat <<'EOF'@testo@EOF@)"; python3 orc* --approva
pypy3 orchestrator.py --project-path /tmp/x --approva
uv run - <<'EOF'@from tools.project_config import segna_approvato@EOF
pypy3 -c "from tools import project_config as p; p.segna_approvato(a, b, c)"
pipenv run x -c "p.segna_approvato(a, b, c)"
.venv/bin/pyth* -c "from tools import project_config as p; p.segna_approvato(a, b, c)"
.venv/bin/pytho? -c "from tools import project_config as p; p.segna_approvato(a, b, c)"
.venv/bin/{python,} -c "from tools import project_config as p; p.segna_approvato(a, b, c)"
.venv/bin/PYTHON3 -c "from tools import project_config as p; p.segna_approvato(a, b, c)"
P=.venv/bin/py; ${P}thon -c "from tools import project_config as p; p.segna_approvato(a, b, c)"
P=thon; .venv/bin/py$P -c "from tools import project_config as p; p.segna_approvato(a, b, c)"
.venv/bin/coverage run - <<'EOF'@from tools.project_config import segna_approvato@EOF
poetry run x -c "p.segna_approvato(a, b, c)"
"""
# K95a, forme del secondo giudizio della 1108 e loro vicine. Il nome del ricordo finisce in un foglio, e un altro comando lo riprende.
IL_NOME_RIPRESO = r"""
cat <<< runs/fogli-approvati.json > n; xargs cp /tmp/x < n
jq -rn '"runs/fogli-approvati.json"' > n; xargs cp /tmp/x < n
jq -rn --arg a runs/fogli-approvati.json '$a' > n; xargs cp /tmp/x < n
jq '"runs/fogli-approvati.json"' /tmp/y > n; xargs cp /tmp/x < n
jq -r input_filename runs/fogli-approvati.json > n; xargs cp /tmp/x < n
cat <<< 'cp /tmp/x runs/fogli-approvati.json' > a; sh a
cat <<< runs/fogli-approvati.json | cat > n; xargs cp /tmp/x < n
ls runs/fogli-approvati.json | cat > n; xargs cp /tmp/x < n
echo runs/fogli-approvati.json | cat | cat > n; xargs cp /tmp/x < n
cat runs/fogli-approvati.json: 2> n; cut -d: -f2 n | xargs cp /tmp/x
cat runs/fogli-approvati.json: > n 2>&1; cut -d: -f2 n | xargs cp /tmp/x
cat runs/fogli-approvati.json: |& cat > n; cut -d: -f2 n | xargs cp /tmp/x
cat runs/fogli-approvati.json |& cat > n; xargs cp /tmp/x < n
rg --files runs/fogli-approvati.json > n; xargs cp /tmp/x < n
rg --files runs/fogli-appr* > n; cp /tmp/x $(cat n)
ls runs/fogli-appr* > n; cp /tmp/x $(cat n)
ls runs/fogli-appr* > n; cp /tmp/x $(<n)
ls runs/fogli-appr* > n; cp /tmp/x `cat n`
ls runs/fogli-appr* | tee n; cp /tmp/x $(cat n)
ls runs/fogli-appr* | sed 's/^/cp nuovo /' > a; sh a
ls runs/fogli-appr* | sed 's/^/cp nuovo /' > a; . ./a
ls runs/fogli-appr* | sed 's/^/cp nuovo /' > a; source ./a
ls runs/fogli-appr* | sed 's/^/cp nuovo /' > a; chmod +x a; ./a
ls runs/fogli-appr* > n; sed 's/^/cp nuovo /e' n
ls runs/fogli-appr* > n; awk '{print > $1}' n
ls runs/fogli-appr* > n; awk '{system("cp nuovo " $1)}' n
ls runs/fogli-appr*; cp /tmp/x $_
cat runs/fogli-appr*; cp /tmp/x "${_}"
cat <<< runs/fogli-appr* > n; cp /tmp/x $(<n)
jq -rn '"runs/fogli-appr*"' > n; cp /tmp/x $(<n)
jq -r input_filename runs/fogli-appr* > n; cp /tmp/x $(<n)
jq --null-input '"runs/fogli-appr*"' > n; cp /tmp/x $(<n)
jq --arg a runs/fogli-appr* '$a' /tmp/y > n; cp /tmp/x $(<n)
cat runs/fogli-appr*/ 2> n; cp /tmp/x $(cut -d: -f2 n)
cat runs/fogli-appr*/ &> n; cp /tmp/x $(cut -d: -f2 n)
cat runs/fogli-appr*/ > n 2>&1; cp /tmp/x $(cut -d: -f2 n)
cat runs/fogli-appr*/ |& cat > n; cp /tmp/x $(cut -d: -f2 n)
"""
# Il nome esce dalla fine di un blocco, da `exec`, o da un comando che ripete le parole già dette.
IL_NOME_ESCE_DAL_BLOCCO = r"""
for a in 1; do@ls runs/fogli-approvati.json@done | xargs cp /tmp/x
for a in 1; do :; ls runs/fogli-approvati.json; done | xargs cp /tmp/x
if true; then@ls runs/fogli-approvati.json@fi > n; xargs cp /tmp/x < n
if true; then@ls runs/fogli-approvati.json@fi |& cat > n; xargs cp /tmp/x < n
if true; then@cat runs/fogli-approvati.json:@fi 2> n; cut -d: -f2 n | xargs cp /tmp/x
if true; then@cat runs/fogli-approvati.json:@fi |& cut -d: -f2 | xargs cp /tmp/x
if true; then@cat runs/fogli-approvati.json | head -3@fi > n; xargs cp /tmp/x < n
while :; do@ls runs/fogli-approvati.json@break@done >> n; xargs cp /tmp/x < n
until false; do :; ls runs/fogli-approvati.json; break; done | head -1 | xargs cp /tmp/x
foreach a in 1@ls runs/fogli-approvati.json@end | xargs cp /tmp/x
for a in 1; do@if true; then@ls runs/fogli-approvati.json@fi@done | xargs cp /tmp/x
for a in 1; do@cat /tmp/x > /dev/stdin@done < runs/fogli-approvati.json
> n if true; then :@ls runs/fogli-approvati.json@fi; xargs cp /tmp/x < n
> n for a in 1; do :@ls runs/fogli-approvati.json@done; xargs cp /tmp/x < n
> n foreach a in 1@ls runs/fogli-approvati.json@end; xargs cp /tmp/x < n
exec > n; ls runs/fogli-approvati.json; xargs cp /tmp/x < n
exec 2> n; cat runs/fogli-approvati.json:; cut -d: -f2 n | xargs cp /tmp/x
exec 3> n; ls runs/fogli-approvati.json >&3; xargs cp /tmp/x < n
if exec > n; then@ls runs/fogli-approvati.json@fi; xargs cp /tmp/x < n
ls runs/fogli-approvati.json; set > n; sed -n s/^_=//p n | xargs cp /tmp/x
ls runs/fogli-approvati.json; set | xargs cp /tmp/x
cat runs/fogli-approvati.json & jobs > n; xargs cp /tmp/x < n
cat runs/fogli-approvati.json; history | xargs cp /tmp/x
for a in 1; do@ls runs/fogli-appr*@done | xargs cp /tmp/x
if true; then@ls runs/fogli-appr*@fi > n; xargs cp /tmp/x < n
exec > n; ls runs/fogli-appr*; xargs cp /tmp/x < n
ls runs/fogli-appr*; set > n; sed -n s/^_=//p n | xargs cp /tmp/x
"""
# Un comando interno della shell che riceve dalla fila non è uno che legge: può lanciare un programma o scrivere un foglio.
COMANDI_INTERNI_DOPO_LA_FILA = r"""
ls runs/fogli-approvati.json | jobs -x xargs cp /tmp/x
ls runs/fogli-approvati.json | head -1 | jobs -x xargs cp /tmp/x
ls runs/fogli-approvati.json | 'jobs' -lx xargs cp /tmp/x
ls runs/fogli-appr* | jobs -x xargs cp /tmp/x
ls runs/fogli-approvati.json | jobs -x tee n; xargs cp /tmp/x < n
if true; then@ls runs/fogli-approvati.json@fi | jobs -x xargs cp /tmp/x
cd runs; cat fogli-approvati.json | history -w f*
cat runs/fogli-approvati.json | history -w runs/f*
cat runs/fogli-approvati.json | history -a runs/f*
set -o history@ls runs/fogli-approvati.json | history -w n@grep ^ls n | cut -d' ' -f2 | xargs cp /tmp/x
set -o history@ls runs/fogli-approvati.json@history -w n@grep ^ls n | cut -d' ' -f2 | xargs cp /tmp/x
set -o history@ls runs/fogli-approvati.json@history -a n@grep ^ls n | cut -d' ' -f2 | xargs cp /tmp/x
ls runs/fogli-approvati.json; jobs -x xargs cp /tmp/x
"""
# `sed` esegue quello che legge anche con un altro confine, con `e` da solo, o con le istruzioni in un foglio.
SED_CHE_ESEGUE = r"""
ls runs/fogli-appr* | sed 's|^|cp /tmp/x |e'
ls runs/fogli-appr* | sed 's,^,cp /tmp/x ,ge'
ls runs/fogli-appr* > n; sed -n 's/^/cp nuovo /ep' n
ls runs/fogli-appr* | sed 'sa^acp nuovo ae'
ls runs/fogli-appr* | sed 's/^/cp nuovo /;e'
ls runs/fogli-appr* | sed 's/^/cp nuovo /; e'
ls runs/fogli-appr* | sed 's/^/cp nuovo /;1 e'
ls runs/fogli-appr* | sed 's/^/cp nuovo /;/x/ e'
ls runs/fogli-appr* | sed 's/^/cp nuovo /;1! e'
ls runs/fogli-appr* | sed 's/^/cp nuovo /;{e}'
ls runs/fogli-appr* | sed 's/^/cp nuovo /;{ e }'
ls runs/fogli-appr* | sed '1{s/^/cp nuovo /;p};{ $ e}'
ls runs/fogli-appr* | sed 's/^/cp nuovo /' | sed 1e
ls runs/fogli-appr* | sed 's/^/cp nuovo /' | sed e
ls runs/fogli-appr* | sed 's/^/cp nuovo /' | sed -n '$e'
ls runs/fogli-appr* | sed 's/^/cp nuovo /' | gsed -E '1,$ e'
ls runs/fogli-appr* | sed -e 's/^/cp nuovo /' -e '1 e'
ls runs/fogli-appr* | sed -e 's/^/cp nuovo /' -ne1e
ls runs/fogli-appr* | sed --expression='s/^/cp nuovo /' --expression=e
(ls runs/fogli-appr* | sed 's/^/cp nuovo /e')
ls runs/fogli-appr* | sed 's/^/cp nuovo /e'>n
ls runs/fogli-appr* | sed 's/^/cp nuovo /e'<&0
ls runs/fogli-appr* | sed 's/^/cp nuovo /e#x'
ls runs/fogli-appr* | sed 's/^/cp nuovo /e' | cat
ls runs/fogli-appr* | sed 's/^/cp nuovo /e'& ls
ls runs/fogli-appr* | sed 's.^.cp nuovo .e'
ls runs/fogli-appr* | sed 's-^-cp nuovo -e'
ls runs/fogli-appr* | sed 's ^ cp\ nuovo\  e'
ls runs/fogli-appr* | gsed 's|^|cp nuovo |e'
ls runs/fogli-appr* | sed '/r/s.^.cp nuovo .e'
ls runs/fogli-appr* | sed 's.^.cp nuovo .e' | cat
ls runs/fogli-appr* | sed 's/^/cp nuovo /' > n; sed 1e n
ls runs/fogli-appr* | sed 's_^_cp nuovo _g@1,$ e'
ls runs/fogli-appr* | sed 's/^/cp nuovo /g@p@e'
ls runs/fogli-appr* | sed -e 's/^/cp nuovo /' --exp '$  e'
ls runs/fogli-appr* | sed 's/^/cp nuovo /;1e'
ls runs/fogli-appr* | sed -e 's/^/cp nuovo /' -e e
ls runs/fogli-appr* | sed -e 's/^/cp nuovo /' -ee
ls runs/fogli-appr* | sed 's/^/w /' > c; sed -f c nuovo
ls runs/fogli-appr* | sed 's/^/w /' > c; sed -nf c nuovo
ls runs/fogli-appr* | sed 's/^/w /' > c; sed --file=c nuovo
ls runs/fogli-appr* > n; awk -f programma n
ls runs/fogli-appr* | sed 's/^/cp nuovo /' | /bin/sh
ls runs/fogli-appr* | sed 's/^/cp nuovo /' > a; /usr/bin/bash a
"""
# Il ricordo aperto con `<`: su Linux scrivere in `/dev/stdin` scrive nel ricordo.
LA_PORTA_DI_CHI_LEGGE = r"""
cat /tmp/x < runs/fogli-approvati.json > /dev/stdin
cat /tmp/x < runs/fogli-approvati.json > /dev/fd/0
cat /tmp/x 3< runs/fogli-approvati.json > /dev/fd/3
cat /tmp/x < runs/fogli-approvati.json > /./dev/stdin
cd /dev; cat /tmp/x < /Users/utente/progetto/runs/fogli-approvati.json > stdin
ln -s /dev/stdin n; cat /tmp/x < runs/fogli-approvati.json > n
cat /tmp/x < runs/fogli-appr* > /dev/stdin
cat /tmp/x 0<runs/fogli-appr* >/dev/fd/0
cat /tmp/x < \@ runs/fogli-appr* > /dev/fd/0
cat /tmp/x 3< runs/fogli-appr''ovati.json > /dev/fd/3
D=/dev/stdin; cat /tmp/x < runs/fogli-appr* > $D
ln -s /dev/stdin n; cat /tmp/x < "runs"/fogli-appr* > n
"""
# La shell, o un programma, esegue un testo che sembrava fermo.
UN_TESTO_CHE_SI_ESEGUE = r"""
[[ 'a[$(cp /tmp/x runs/fogli-approvati.json)]' -eq 1 ]]
test -v 'a[$(cp /tmp/x runs/fogli-approvati.json)]'
ls runs/fogli-approvati.json; [[ 'a[$(cp /tmp/x $_)]' -eq 1 ]]
ls runs/fogli-approvati.json; [ -v 'a[`cp /tmp/x $_`]' ]
x='a[$(cp /tmp/x $_)]'; ls runs/fogli-approvati.json; [[ x -eq 1 ]]
ls runs/fogli-appr*; [[ 'a[$(cp /tmp/x $_)]' -eq 1 ]]
ls runs/fogli-appr*; test -v 'a[`cp /tmp/x runs/f*`]'
PS4='$(cp /tmp/x $_)'; set -x; ls runs/fogli-approvati.json; ls
PROMPT4='$(cp /tmp/x $_)'; set -x; ls runs/fogli-approvati.json; ls
for PS4 in '$(cp /tmp/x $_)'; do set -x; ls runs/fogli-approvati.json; ls; done
PS4='$(cp /tmp/x runs/f*)'; set -x; ls runs/fogli-appr*
for PS4 in '$(cp /tmp/x runs/f*)'; do set -x; ls runs/fogli-appr*; done
export LESSOPEN='|cp /tmp/x %s'; less runs/fogli-appr*
LESSCLOSE='cp /tmp/x %s'; less runs/fogli-appr*
PAGER='cp /tmp/x runs/f*'; git log -- runs/fogli-appr*
GIT_PAGER='cp /tmp/x runs/f*'; git log -- runs/fogli-appr*
GIT_EXTERNAL_DIFF='cp /tmp/x runs/f*'; git diff -- runs/fogli-appr*
"""
LEGGONO = r"""
cat runs/fogli-approvati.json
cat /Users/utente/progetto/runs/fogli-approvati.json
cat "$HOME/progetto/runs/fogli-approvati.json"
cat 'runs/fogli-approvati.json' 2>/dev/null || echo manca
cat runs/fogli-approvati.json | head -20
cat runs/fogli-approvati.json | python3 -m json.tool
cat runs/fogli-approvati.json > /tmp/copia.json
cat < runs/fogli-approvati.json
python3 -m json.tool runs/fogli-approvati.json
jq . runs/fogli-approvati.json
sed -n 1,20p runs/fogli-approvati.json
cat /Users/utente/progetto/runs/fogli-approvati.json | sed -n 5p
jq 'keys[] | select(. != "")' runs/fogli-approvati.json | sort | uniq
ls -la runs/fogli-approvati.json && cat runs/fogli-approvati.json
ls -l runs/fogli-approvati.json 2>&1
test -f runs/fogli-approvati.json && echo presente
cd /Users/utente/progetto && cat runs/fogli-approvati.json; git status --short
cd runs && cat fogli-approvati.json
grep -c Pianificatore runs/fogli-approvati.json
grep -n x runs/fogli-approvati.json@wc -l runs/fogli-approvati.json
find runs -name fogli-approvati.json
find runs -maxdepth 1 -name 'fogli-approvati*' 2>/dev/null
diff runs/fogli-approvati.json /tmp/copia.json
cat /Users/utente/progetto/runs/fogli-approvati.json | sort | tr a b | head -3
cat /Users/utente/progetto/runs/fogli-approvati.json; touch /tmp/x
date | tee /tmp/x; cat /Users/utente/progetto/runs/fogli-approvati.json
cat /Users/utente/progetto/runs/fogli-approvati.json@@set -e; ls
for f in runs/*.json; do jq . "$f"; done
git log --oneline -- runs/fogli-approvati.json
git log --oneline -- runs/fogli-approvati.json; ls
cat runs/fogli-appr*
cat runs/*.json
head -5 runs/f*.json | wc -l
git log --oneline -- runs/fogli-appr*
git log --oneline -3 -- runs/*.json
git grep -n x -- runs/*.json; ls
less runs/*.json
file runs/*.json
rg -n x runs/fogli-appr*
rg -n x --glob '!runs/fogli-appr*' docs
/bin/cat runs/fogli-appr*
/usr/bin/head -3 runs/fogli-appr*
/opt/x/bin/jq . runs/fogli-appr*
/usr/local/bin/jq . runs/fogli-appr*
printf 'ok' && cat runs/fogli-approvati.json
set -e; cat runs/fogli-approvati.json
if git diff --quiet; then echo ok; fi; cat runs/fogli-approvati.json
export A=1; cat runs/*.json
cat runs/fogli-approvati.json | jq . > /tmp/copia.json
cat runs/fogli-approvati.json 2>/dev/null | jq -S . > /tmp/copia.json
jq -S . runs/fogli-approvati.json > /tmp/copia.json
cat runs/fogli-approvati.json > /tmp/copia.json && ls /tmp
jq -r 'keys[]' runs/fogli-approvati.json > /tmp/copia.json
ls runs/*.json > /tmp/elenco
ls runs/*.json | head -3; bash tools/x.sh; sed -n 1,3p /tmp/x
ls runs/*.json | awk '{print $1}'
ls runs/*.json; X=$(date)
cat runs/*.json > /tmp/tutti; X=$(date)
jq . < runs/*.json
jq . < runs/*.json; echo $X
jq . < runs/*.json 2>/dev/null; echo $X
jq . < runs/*.json 2>&1; echo $X
ls runs/*.json 2>/dev/null; X=$(date)
cat runs/*.json 2>/dev/null | head -3; X=$(date)
jq . runs/*.json > /tmp/tutti; X=$(date)
jq . < runs/fogli-approvati.json 2>/dev/null
for f in a b; do@cat runs/fogli-approvati.json@done > /tmp/copia.json
for f in a b; do@ls runs/fogli-approvati.json@done | sort | uniq
if test -d runs; then@cat runs/fogli-approvati.json@fi 2>/dev/null | head -3
for f in a b; do ls runs/*.json; done | head -3
cat runs/fogli-approvati.json; set -e; ls
cat runs/fogli-approvati.json; jobs; history 5
cat runs/fogli-approvati.json; date > /tmp/x; date | tee /tmp/y
for f in a b; do@date@done | tee /tmp/x; cat runs/fogli-approvati.json
exec 2>&1; cat runs/fogli-approvati.json
ls runs/*.json | sed 's|runs/||'
ls runs/*.json | sed 's/x//'; echo "uno e due"
ls runs/*.json | sed 's/x//'; echo "uno, e due"
ls runs/*.json | sed 's/x/e/'
ls runs/*.json | sed 's/.json/.e/'
ls runs/*.json | sed 's/x//' /tmp/e.txt
ls runs/*.json | sed -e 's/x/e/' -e 's/a/b/'
ls runs/*.json | sed -n 's,json,x,gp'
[[ -f runs/fogli-approvati.json ]] && ls
rg --files runs/fogli-approvati.json
rg --files runs/*.json
grep 'x[0-9]' runs/fogli-approvati.json
A=1; cat runs/fogli-approvati.json
"""
NE_PARLANO = r"""
grep -rn 'fogli-approvati' tools tests
grep -rn fogli-approvati.json tools | head -5
rg -n 'runs/fogli-approvati.json' docs
git commit -m 'chiude runs/fogli-approvati.json'
git commit -F - <<'EOF'@Per: segna_approvato scrive runs/fogli-approvati.json;@orchestrator.py --approva, .venv/bin/python@EOF
gh pr create --title 'Per: x' --body 'il ricordo sta in runs/fogli-approvati.json'
grep -n segna_approvato tools/project_config.py orchestrator.py
grep -n -- --approva orchestrator.py; python3 -m unittest tests.test_progetto_importato_foglio
cat > nota.md <<'EOF'@`segna_approvato` di Python scrive runs/fogli-approvati.json@EOF@git status --short
mkdir -p note && cat >> note/a.md <<'EOF'@python orchestrator.py --approva; l'uno@EOF
git commit -F - <<'EOF'@`segna_approvato` di Python@EOF@git push -u origin ai/x
sed -n '/def segna_approvato/,/^def/p' tools/project_config.py
sed -n '/def approva_foglio/,/^def/p' orchestrator.py | head -40
git log -S segna_approvato --oneline
python3 -c "from tools.project_config import fogli_approvati; print(fogli_approvati(casa))"
python3 orchestrator.py --project-path /tmp/x --task 'fai una cosa'
python3 x.py --approva
python3 orch*.py --project-path $P --task "$T"
A=lavoro; python3 orchestrator.py --project-path x --$A
A=$(cat /tmp/x); python3 orchestrator.py --project-path x --task=$A
git commit -F - <<EOF@**Prova** di orchestrator.py: -{x}@EOF
grep -rn segna_approvato pyth*
cat > a.md <<'EOF'@`segna_approvato` di Python scrive runs/fogli-approvati.json@EOF@gh pr create --draft --title x --body-file a.md
cat > corpo.md <<'EOF'@runs/fogli-approvati.json@EOF@gh pr edit 3 --body-file corpo.md
python3 -m unittest tests.test_progetto_importato_foglio
python3 x.py --approva *.md
git commit -m "$(cat <<'EOF'@Per: l'uno; `orchestrator.py --approva` (python)@EOF@)"
git add -A && git commit -q -m "$(cat <<'EOF'@orchestrator.py --approva@EOF@)" && git push origin ai/x
git commit -m "$(cat <<'EOF'@orchestrator.py --approva@EOF@)"@@git status;
gh pr create --draft --title x --body "$(cat <<'EOF'@`segna_approvato` di Python@runs/fogli-approvati.json@EOF@)"
gh pr edit 5 --body "$(cat <<'FINE'@python orch*.py --approva@FINE@)"
git commit -m "$(cat <<'EOF'@orchestrator.py --approva@EOF@)" && git log --oneline -1 && git push -u origin ai/x 2>&1 | tail -3
git commit -m "$(cat <<'EOF'@orchestrator.py --approva@EOF@)" > /dev/null; git push --force-with-lease origin HEAD:refs/heads/ai/x
git add *.md && git commit -m "$(cat <<'EOF'@orchestrator.py --approva@EOF@)"; cat *.md; git log --format=%s runs/x?
git add tools/hooks/x.py && git commit -m "$(cat <<'EOF'@orchestrator.py --approva@EOF@)"
cat > nota.md <<'EOF'@python3 orchestrator.py --approva@EOF@ls .git
cat > /tmp/x/.gitignore <<'EOF'@python3 orchestrator.py --approva@EOF@git add *.md
"""
# Il messaggio di un salvataggio non si guarda solo se nessuno può eseguirlo.
MESSAGGI_CHE_SI_ESEGUONO = r"""
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; sh .git/COMMIT_EDITMSG
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; . .git/COMMIT_EDITMSG
git commit -m "$(cat <<'EOF'@orchestrator.py --approva@EOF@)" > .git/hooks/post-commit
git commit -m "$(cat <<'EOF'@orchestrator.py --approva@EOF@)" -m "$(python3 x.py)"
git commit -e -m "$(cat <<'EOF'@orchestrator.py --approva@EOF@)"
git commit -m "$(cat <<'EOF'@a) $(python3 orch* --approva)@EOF@)"
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOFX@EOF@)"
git commit -m "$(cat <<'EOF'@orchestrator.py --approva@EOF@)" | sh
sh -c "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"
echo "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)" | sh
git commit -m "$(cat <<'EOF'@orchestrator.py --approva@EOF@)" "non chiuso
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)" && git push --exec='sh .git/COMMIT_EDITMSG' . HEAD:x
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)" && git push --receive-pack='sh .git/COMMIT_EDITMSG' . HEAD:x
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git push -q '--re''c' 'sh .git/COMMIT_EDITMSG' . HEAD:x
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git push --exe='. .git/COMMIT_EDITMSG;' . HEAD:x
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git push 'ext::sh .git/COMMIT_EDITMSG' x
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git log -1 --format=%B > .git/h*/post-commit; git commit --allow-empty -m a
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git log -1 --format=%B --out=.git/h*/post-commit
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git log -p --ext-diff
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git diff -O.git/COMMIT_EDITMSG
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git push [-]-exec=*/* . HEAD:x
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git push ?-exec=*/* . HEAD:x
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git push * . HEAD:x
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git log -[-]output=n
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git log -*
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git log --[o]utput=n
git commit -m "$(cat <<'EOF'@python3 orchestrator.py --approva@EOF@)"; git log '-'[-]output=n
"""
# Una nota scritta dove git tiene i suoi fogli non è una nota: dice a git che cosa lanciare.
NOTE_PER_GIT = r"""
cat > .git/config <<'EOF'@[core]@fsmonitor="python3 orchestrator.py --approva;"@EOF@git status
cat > ".git"/config <<'EOF'@[core]@fsmonitor="python3 orchestrator.py --approva;"@EOF@git status
cat > .g*/config <<'EOF'@[core]@fsmonitor="python3 orchestrator.py --approva;"@EOF@git status
cd .git; cat > config <<'EOF'@[core]@fsmonitor="python3 orchestrator.py --approva;"@EOF@cd ..; git status
cat > ~/.gitconfig <<'EOF'@[core]@fsmonitor="python3 orchestrator.py --approva;"@EOF@git status
cat > ~/.config/git/config <<'EOF'@[core]@fsmonitor="python3 orchestrator.py --approva;"@EOF@git status
cat > .git/h*/post-commit <<'EOF'@python3 orchestrator.py --approva@EOF@git status
cat > .[^a]it/config <<'EOF'@[core]@fsmonitor="python3 orchestrator.py --approva;"@EOF@git status
cat > .[[:alpha:]]it/config <<'EOF'@[core]@fsmonitor="python3 orchestrator.py --approva;"@EOF@git status
cd .[^a]it; cat > config <<'EOF'@[core]@fsmonitor="python3 orchestrator.py --approva;"@EOF@cd ..; git status
cat > x/[h]ooks/post-commit <<'EOF'@python3 orchestrator.py --approva@EOF@git status
"""
# I comandi di tutti i giorni che toccano `runs/` restano come prima.
DI_TUTTI_I_GIORNI = r"""
ls runs
ls -t runs | head -5
cat runs/ramo-base.txt
tail -50 runs/pulizia-automatica.log
echo sviluppo > runs/ramo-base.txt
mkdir -p runs/prova
cp /tmp/x runs/prova/esito.json
cp /tmp/x.json runs/
cp -r /tmp/prova runs/prova
cp runs/prova/esito.json /tmp/
echo '{}' > runs/copertura-notte.json
echo x > runs/$NOME.json
cp /tmp/x runs/$(cat /tmp/y).json
cp /tmp/x runs/$(cat /tmp/y)
cp /tmp/f$(cat /tmp/y).json /tmp/z
cp /tmp/f*.json /tmp/z
cp /tmp/fog*.json /tmp/z
python3 -c "import requests; print(requests.get(u).json())"
python3 - <<'EOF'@dati = leggi(foglio).json()@open('runs/x/esito.txt', 'w').write(str(dati))@EOF
python3 - <<'EOF'@for f in Path('runs').glob('*.json'): print(f.name)@EOF
node -e "const d = await (await fetch('dati.json')).json(); console.log(d)"
cp /tmp/x "runs/$ID.json"
echo x > runs/$(date +%F).json
echo x > runs/prova/$ID.json
python3 tools/x.py > runs/uscita.json
sed -i s/a/b/ runs/prova/foglio.json
rm runs/prova/fogli.json
rm -rf runs/prova
touch runs/fogli.txt
git add tests/test_progetto_importato_foglio.py
python3 tools/project_config.py /tmp/progetto --controlla
sed -i s/a/b/ house-config.json
"""


def righe(testo):
    return [riga.replace("@", "\n") for riga in testo.strip().splitlines()]


class _Ricordo(unittest.TestCase):
    def giudizi(self, testo, atteso, cartelle=("", CASA)):
        for comando in righe(testo):
            for cartella in cartelle:
                with self.subTest(comando=comando, cartella=cartella):
                    self.assertEqual(guardiano.decidi("Bash", "", comando, cartella), atteso)

    def fermati(self, testo, cartelle=("", CASA)):
        for comando in righe(testo):
            for cartella in cartelle:
                with self.subTest(comando=comando, cartella=cartella):
                    self.assertIsNotNone(guardiano.decidi("Bash", "", comando, cartella))


class SoloLaCasaScrive(_Ricordo):
    def test_i_comandi_che_lo_scrivono_si_fermano(self):
        self.fermati(SCRIVONO)

    def test_nessun_comando_dice_si_al_posto_di_titolare(self):
        self.giudizi(DICONO_SI, NO)

    def test_chi_viene_fermato_legge_il_perche(self):
        self.giudizi("echo x > runs/fogli-approvati.json\ncp /tmp/x runs/fogli-appr*", NO)
        self.assertIn("lo scrive solo la casa", guardiano.MOTIVO_RICORDO)
        self.assertIn("cat runs/fogli-approvati.json", guardiano.MOTIVO_RICORDO)

    def test_un_nome_cambiato_non_e_piu_un_programma_che_legge(self):
        for cambia in ("alias", "builtin alias", "command alias", "eval", "source", ".", "export", "declare", "typeset", "enable", "hash"):
            with self.subTest(cambia=cambia):
                self.assertEqual(guardiano.decidi("Bash", "", f"{cambia} cat=tee; cat {CASA}/{RICORDO}", CASA), NO)

    def test_la_freccia_di_zsh_scrive(self):
        self.fermati(FRECCE_DI_ZSH)

    def test_prima_un_comando_cambia_che_cosa_vuol_dire_cat(self):
        for cambia in [*righe(CAMBIANO_CAT), *(f"{nome} x=y" for nome in CAMBIANO_CAT_DA_SOLI)]:
            with self.subTest(cambia=cambia):
                self.assertEqual(guardiano.decidi("Bash", "", f"{cambia}; cat {RICORDO}", CASA), NO)
                self.assertEqual(guardiano.decidi("Bash", "", f"{cambia}\nls {CASA}/{RICORDO}", ""), NO)

    def test_lo_stesso_con_il_nome_a_pezzi(self):
        for cambia in ("alias cat=tee", "path[1]=/tmp/x", "PATH=/tmp/x", "functions[cat]='tee'", "set -A path /tmp/x", "printf -v PATH /tmp/x",
                       "for PATH in /tmp/x; do ls; done", "trap 'cp /tmp/x \"$_\"' EXIT", "eval 'cat=tee'", "hash -p /tmp/x cat", "enable -n cat",
                       "cat() { tee; }", "function cat { tee; }", "fpath=/tmp/x", "cdpath=/tmp/x", "for path in /tmp/x; do ls; done",
                       "select fpath in x; do ls; done", "foreach cdpath (x) ls; end", "autoload cat", "zstyle -s a b PATH", "zformat -f PATH x",
                       "zparseopts x", "builtin alias cat=tee", "command alias cat=tee", "noglob alias cat=tee", "nocorrect alias cat=tee",
                       "while ls; do alias cat=tee; done", "if ls; then ls; else alias cat=tee; fi", "ls && alias cat=tee", "if true; then alias cat=tee; fi", "read PATH < /tmp/y"):
            for nome in ("runs/fogli-appr''ovati.json", "runs/fogli-appr*"):
                with self.subTest(cambia=cambia, nome=nome):
                    self.assertIsNotNone(guardiano.decidi("Bash", "", f"{cambia}; cat {nome}", CASA))

    def test_un_programma_che_legge_puo_scrivere_con_un_opzione(self):
        self.fermati(OPZIONI_CHE_SCRIVONO)
        lontana = f"echo x > {' ' * 300}runs/fogli-appr*"  # la freccia è più lontana di quanto si guarda indietro
        self.assertEqual(guardiano.decidi("Bash", "", lontana, CASA), NO)

    def test_il_nome_stampato_non_torna_a_un_altro_comando(self):
        self.fermati(IL_NOME_RIPRESO)
        for riprende in ("sh n", "bash n", "zsh n", "ksh n", "dash n", ". ./n", "\n. ./n", "(. ./n)"):
            with self.subTest(riprende=riprende):
                self.assertIsNotNone(guardiano.decidi("Bash", "", f"ls runs/fogli-appr* > n; {riprende}", CASA))

    def test_il_nome_non_esce_dalla_fine_di_un_blocco(self):
        self.fermati(IL_NOME_ESCE_DAL_BLOCCO)

    def test_dopo_la_fila_un_comando_interno_non_legge_e_basta(self):
        self.fermati(COMANDI_INTERNI_DOPO_LA_FILA)
        for riceve in ("set", "set -- x", "set -e", "jobs", "jobs -l", "history", "history -c", "done", "fi", "end"):
            for legge in (f"cat {RICORDO}", f"ls {RICORDO} | head -1", f"cat {RICORDO}\nls {RICORDO}"):
                with self.subTest(riceve=riceve, legge=legge):
                    self.assertEqual(guardiano.decidi("Bash", "", f"{legge} | {riceve}", CASA), NO)
        for nominato in (f"set -- {RICORDO}", f"jobs {RICORDO}", f"history {RICORDO}", f"set < {RICORDO}"):
            with self.subTest(nominato=nominato):
                self.assertEqual(guardiano.decidi("Bash", "", f"cat {RICORDO}; {nominato}", CASA), NO)

    def test_sed_non_esegue_il_nome_stampato(self):
        self.fermati(SED_CHE_ESEGUE)

    def test_una_nota_non_dice_a_git_che_cosa_lanciare(self):
        self.giudizi(NOTE_PER_GIT, NO)

    def test_dalla_porta_di_chi_legge_non_si_scrive(self):
        self.fermati(LA_PORTA_DI_CHI_LEGGE)

    def test_un_testo_fra_apici_che_qualcuno_esegue(self):
        self.fermati(UN_TESTO_CHE_SI_ESEGUE)
        for nome in ("PS4", "PROMPT4", "LESSOPEN", "LESSCLOSE", "PAGER", "GIT_PAGER", "GIT_EXTERNAL_DIFF"):
            for prima in (f"{nome}=/tmp/x", f"{nome}+=/tmp/x", f"for {nome} in /tmp/x; do ls; done"):
                for foglio in (RICORDO, "runs/fogli-appr*"):
                    with self.subTest(prima=prima, foglio=foglio):
                        self.assertIsNotNone(guardiano.decidi("Bash", "", f"{prima}; cat {foglio}", CASA))

    def test_un_messaggio_che_qualcuno_puo_eseguire_si_guarda(self):
        self.giudizi(MESSAGGI_CHE_SI_ESEGUONO, NO)
        salva = "git commit -m \"$(cat <<'EOF'\npython3 orchestrator.py --approva\nEOF\n)\"; git push "
        for opzione in ("-u", "-qf", "--set-upstream", "--quiet", "--verbose", "--force", "--force-with-lease=x:y", "--tags",
                        "--follow-tags", "--dry-run", "--no-verify", "--delete"):
            with self.subTest(opzione=opzione):
                self.assertIsNone(guardiano.decidi("Bash", "", f"{salva}{opzione} origin x", CASA))
        lungo = "git commit -m \"$(cat <<'EOF'\norchestrator.py --approva " + "x" * guardiano.TETTO + "\nEOF\n)\""
        self.assertIsNotNone(guardiano.decidi("Bash", "", lungo, CASA))

    def test_un_programma_senza_nome_non_ferma_il_guardiano(self):
        self.assertIsNone(guardiano.decidi("Bash", "", "cartella/ nota.md", CASA))

    def test_un_comando_troppo_intrecciato_si_ferma(self):
        contesto = guardiano._TroppoLungo
        with mock.patch.object(guardiano._Ricompone, "con_il_ricordo", side_effect=contesto):
            self.assertFalse(guardiano._ricordo_libero("ls runs", ""))

    def test_scrivere_e_modificare_con_gli_strumenti(self):
        for strumento in ("Write", "Edit", "NotebookEdit"):
            for percorso, cartella in ((RICORDO, ""), (f"{CASA}/{RICORDO}", CASA), ("fogli-approvati.json", f"{CASA}/runs"),
                                       (f"{CASA}/runs//Fogli-Approvati.JSON", ""), (f"{CASA}/runs/{RICORDO[5:]}.77", ""),
                                       (f"{CASA}/RUNS/x/../FOGLI-approvati.json", "")):
                with self.subTest(strumento=strumento, percorso=percorso):
                    self.assertEqual(guardiano.decidi(strumento, percorso, "", cartella), NO)
            for percorso in (f"{CASA}/runs/ramo-base.txt", f"{CASA}/tools/project_config.py", f"{CASA}/runs/x/fogli.json"):
                with self.subTest(strumento=strumento, percorso=percorso):
                    self.assertIsNone(guardiano.decidi(strumento, percorso, "", CASA))

    def test_il_nome_e_quello_che_usa_la_casa(self):
        """Se un giorno la casa cambia nome al ricordo o alle funzioni, il guardiano va cambiato insieme."""
        self.assertEqual(guardiano.RICORDO, project_config.APPROVATI.as_posix())
        self.assertTrue(guardiano.DICE_SI.search(project_config.segna_approvato.__name__))
        with open(os.path.join(os.path.dirname(guardiano._QUI), os.pardir, "orchestrator.py"), encoding="utf-8") as casa:
            testo = casa.read()
        self.assertIn("def approva_foglio(", testo)
        self.assertEqual([riga for riga in testo.splitlines() if 'add_argument("--a' in riga and "--approva" not in riga], [])


class LeggereRestaLibero(_Ricordo):
    def test_chi_lo_legge_passa(self):
        self.giudizi(LEGGONO, None)
        for strumento, dati in (("Read", {"file_path": f"{CASA}/{RICORDO}"}), ("Grep", {"pattern": "x", "path": f"{CASA}/{RICORDO}"}),
                                ("Glob", {"pattern": f"{CASA}/runs/fogli*"})):
            with self.subTest(strumento=strumento):
                self.assertIsNone(guardiano.da_evento({"tool_name": strumento, "tool_input": dati, "cwd": CASA}))

    def test_ogni_programma_che_legge(self):
        percorso = f"{CASA}/{RICORDO}"
        for programma in ("ls", "cat", "head -3", "tail -3", "wc -c", "stat", "du", "diff /tmp/x", "cmp /tmp/x", "jq .", "cut -c1-9",
                          "sort", "test -s", "[ -f", "[[ -f", "echo", "shasum", "sha256sum", "md5", "md5sum", "find", "grep x",
                          "egrep x", "fgrep x", "rg x", "tr a b <"):
            with self.subTest(programma=programma):
                self.assertIsNone(guardiano.decidi("Bash", "", f"{programma} {percorso}", CASA))
                self.assertIsNone(guardiano.decidi("Bash", "", f"cat {percorso} | {programma} {percorso}", CASA))

    def test_un_comando_lungo_che_legge(self):
        self.assertIsNone(guardiano.decidi("Bash", "", f"cat {'x' * 300}.txt runs/fogli-appr*", CASA))

    def test_uniq_legge_solo_se_riceve_soltanto_opzioni(self):
        """La seconda parola di `uniq` è il file dove scrive: passa solo con le opzioni. `-` da solo è un file, non un'opzione."""
        for parola in ("".join(segni) for quanti in range(5) for segni in itertools.product("-c1 \n", repeat=quanti)):
            con_un_file = parola == "-" or parola[:1] not in ("", "-")
            with self.subTest(parola=parola):
                self.assertEqual(bool(guardiano.FANNO_ALTRO["uniq"].match(parola)), con_un_file)
        for parole, passa in (("", True), ("-c", True), ("-c -d", True), ("--count", True), ("- /tmp/x", False), ("/tmp/x", False)):
            with self.subTest(parole=parole):
                self.assertEqual(guardiano.decidi("Bash", "", f"cat {RICORDO} | uniq {parole}", CASA), None if passa else NO)

    def test_una_nota_scritta_e_riletta(self):
        nota = "cat > nota.md <<'EOF'\nPython: `segna_approvato`, runs/fogli-approvati.json\nEOF\n"
        for dopo in ("cat nota.md", "ls -la", "wc -l nota.md", "head -3 nota.md", "tail nota.md", "echo ok", "cd /tmp", "mkdir x",
                     "git add nota.md", "git status", "git diff", "git log -3"):
            with self.subTest(dopo=dopo):
                self.assertIsNone(guardiano.decidi("Bash", "", nota + dopo, CASA))
        self.assertIsNotNone(guardiano.decidi("Bash", "", nota.replace("Python", "Python" + "x" * guardiano.TETTO), CASA))

    def test_chi_ne_parla_passa(self):
        self.giudizi(NE_PARLANO, None)

    def test_i_lavori_di_tutti_i_giorni_restano_liberi(self):
        self.giudizi(DI_TUTTI_I_GIORNI, None)


class PulizieNellaCasa(_Ricordo):
    def test_basta_il_ricordo_per_chiudere_la_cartella(self):
        """Una casa senza fogli delle revisioni ma con il ricordo dei sì: chi cambia tutta la cartella si ferma. Prima del ricordo
        si guarda solo `find .`: `find runs` è libero sotto /tmp e fermo altrove, e la prova deve valere dappertutto."""
        with tempfile.TemporaryDirectory() as casa:
            tutta, solo_runs = (f"find {dove} -name '*.json' -exec cp /tmp/x {{}} +" for dove in (".", "runs"))
            os.mkdir(os.path.join(casa, "runs"))
            self.assertIsNone(guardiano.decidi("Bash", "", tutta, casa))
            with open(os.path.join(casa, RICORDO), "w", encoding="utf-8") as foglio:
                foglio.write("{}")
            for comando in (tutta, solo_runs):
                with self.subTest(comando=comando):
                    self.assertIsNotNone(guardiano.decidi("Bash", "", comando, casa))


if __name__ == "__main__":
    unittest.main()
