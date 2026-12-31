"""Ordine G91c (sessione L331): il guardiano dei rami principali segue un testo anche quando, prima di diventare un
comando, fa più passi: una seconda variabile, un file, una funzione, un altro programma.

Si chiede solo il giudizio al guardiano: niente si lancia.
"""
import itertools
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
from tests.rapporto_tempi import controlla_il_tempo  # noqa: E402
import main_protetto as mp  # noqa: E402

RAMI = ("ai/x", "main", "sviluppo")
P = "pu" + "sh"
INVIO = f"git {P} origin HEAD:main"
APERTO = "\"git -C '$X' status\""  # la shell di fuori scrive `$X` prima: può chiudere l'apice e aggiungere un comando


def comandi_di(testo):
    """Una riga, un comando. `@A` è il testo aperto, `@I` l'invio in main, `@p` il suo nome, `⏎` un a capo."""
    righe = testo.strip().split("\n")
    return [r.replace("@A", APERTO).replace("@I", INVIO).replace("@p", P).replace("⏎", "\n") for r in righe]


# 1 e 2: un nome corto dato da una parola che non si legge, o scritto nella tabella
NOMI_CORTI = r"""
f() { $A g=git; }; f; eval 'g @p origin HEAD:main'
A=alias; f() { $A g=git; }; f⏎g @p origin HEAD:main
f() ( $A g=git; eval 'g @p origin HEAD:main' ); f
f() {⏎$A g=git⏎}⏎f⏎eval 'g @p origin HEAD:main'
function f { "$A" g=git; }; f; eval 'g @p origin HEAD:main'
f() { true; ${A} -g g=git; }; f; eval 'g @p origin HEAD:main'
f() { if true; then al$A g=git; fi; }; f; eval 'g @p origin HEAD:main'
f() case x in x) $(echo alias) g=git;; esac; f; eval 'g @p origin HEAD:main'
noglob $A g=git; eval 'g @p origin HEAD:main'
repeat 1 $A g=git; eval 'g @p origin HEAD:main'
G=git; f() { $A g=$G; }; f; eval 'g @p origin HEAD:main'
bash -O expand_aliases -c 'f() { $A g=git; }; f⏎g @p origin HEAD:main'
aliases[g]=git⏎g @p origin HEAD:main
aliases=(g git)⏎g @p origin HEAD:main
galiases[g]=git⏎g @p origin HEAD:main
set -A aliases g git⏎g @p origin HEAD:main
read 'aliases[g]' <<< git⏎g @p origin HEAD:main
: ${aliases[g]::=git}⏎g @p origin HEAD:main
n=aliases; typeset "$n[g]=git"⏎g @p origin HEAD:main
sh -c '$A g=git⏎g @p origin HEAD:main'
f() { $A g='git status'; }; f
f() { $A g=$Q; }; f⏎g @p origin HEAD:main
f() { $A g=$Q; }; f; . <(echo 'g @p origin HEAD:main')
BASH_ALIASES[g]=git⏎g @p origin HEAD:main
f() { aliases[g]=git; }; f⏎g @p origin HEAD:main
"""
# 1, il nome corto intero arriva da fuori: da una funzione, un ciclo, una variabile, un file
SOPRANNOMI = r"""
f() { alias "$@"; }; f g=git⏎g @p origin HEAD:main
f() { alias $1; }; f g=git⏎g @p origin HEAD:main
f() { alias -- "${@:2}"; }; f x g='nice git'⏎g @p origin HEAD:main
A=alias; f() { $A "$1"; }; f g=git⏎g @p origin HEAD:main
z=g=git; $(echo alias) "$z"⏎g @p origin HEAD:main
for z in g=git; do alias $z; done⏎g @p origin HEAD:main
z=g=/usr/bin/git; alias $z⏎g @p origin HEAD:main
read -r z <<< g=git; alias "$z"⏎g @p origin HEAD:main
echo g=git > a; alias "$(cat a)"⏎g @p origin HEAD:main
n=g; alias $n=git⏎g @p origin HEAD:main
"""
# 3: il testo aperto passa da una variabile all'altra (`prima`), e poi parte
PASSAGGI = r"""
T=@A; U="$T"; eval "$U"
T=@A; U=$T; V="$U"; bash -c "$V"
T=@A; eval "${T:-x}"
eval "${Z:-git -C '$X' status}"
T=(@A); eval "${T[0]}"
T=(a @A); for t in "${T[@]}"; do eval "$t"; done
T=$(echo @A); eval "$T"
T=`echo @A`; eval "$T"
T="$(cat <<< "$(echo @A)")"; eval "$T"
T=$(cat <<E⏎git -C '$X' status⏎E⏎); eval "$T"
trap @A EXIT
T=@A; trap -- "$T" EXIT
for t in @A; do bash -c "$t"; done
select t in @A; do eval "$t"; done <<< 1
read -r T <<< @A; eval "$T"
printf -v T %s @A; eval "$T"
echo @A | while read -r l; do eval "$l"; done
echo @A | { read -r l; eval "$l"; }
mapfile -t T <<< @A; eval "${T[0]}"
set -- @A; eval "$1"
f() { eval "$1"; }; f @A
F1() { K=$1; }; F1 @A; eval "$K"
F1() { echo @A; }; eval "$(F1)"
F1() { echo @A; }; F1 | bash
f() { "$@"; }; f eval @A
R=T; T=@A; eval "${!R}"
R=T; T=@A; eval "${(P)R}"
T=@A; declare -n R=T; echo "$R" | bash
T=@A; nameref R=T; echo "$R" | bash
export T=@A; bash -c 'eval "$T"'
. <(echo @A)
T="git -C '$X"; U="${T%zz}"; bash -c "$U"
T="git -C '$X"; U="${T%zz}"; runuser -c "$U"
T="git -C '$X"; runuser -c "${T%zz}"
T=@A; U="$T"; tar cf a --to-command="$U"
T=@A; echo "$T" | sh -c 'bash'
T=@A; A=trap; [ -n "$Z" ] && A=ls; U="$T"; zz $A "$U" 0
X=$(date); runuser -c "git -C '$X"
X=$(date); T="git -C '$X"; runuser -c "${T%zz}"
T=@A; echo "$T" | sh -c 'tee a'; bash a
echo @A | zz sh -c 'read -r l; echo "$l" > a'; . a
T=@A; declare -n R=T; U="$R"; trap "$U" 0
T=@A; nameref R=T; U="$R"; trap "$U" 0
T=(@A); R="$T"; flock l -c "$R"
set -- @A; U="$1"; trap "$U" 0
F1() { K=$1; }; F1 @A; trap "$K" 0
F1() { echo @A; }; T="$(F1)"; trap "$T" 0
F1() { echo @A; }; F1 > a; bash a
T=@A; F1() { echo "$T"; }; echo "$(F1)" > a; bash a
T=$(cat <<E⏎git -C '$X' status⏎E⏎); U="$T"; trap "$U" 0
for t in @A; do U=$t; trap "$U" 0; done
T=@A; U="$T"; setsid -w flock l -c "$U"
T=@A; E=trap; U="$T"; $E "$U" 0
A="git -C '"; B="' status"; trap "$A$X$B" EXIT
"""
# 4: il testo si scrive in un file (`@F`), e quel file parte
SCRITTI = r"""
F1() { echo @A; }; T="$(F1)"; echo "$T" > @F
echo @A > @F
printf '%s\n' @A | tee @F >/dev/null
cat > @F <<E⏎git -C '$X' status⏎E
T=@A; cat > @F <<E⏎$T⏎E
cat > @F <<E⏎$(echo "$(echo @A)")⏎E
T=@A; echo "$T" >> @F
echo @A | dd of=@F
{ echo @A; } > @F
echo @A > y; mv y @F
exec 3> @F; echo @A >&3
echo '@I' > @F
printf '#!/bin/sh\n@I\n' > @F
cat > @F <<'E'⏎@I⏎E
echo '@I' > y; cp y @F
echo 'a=@p; git $a origin HEAD:main' > @F
"""
LANCI = r"""
bash @F
. @F
sh < @F
chmod +x @F; @F
chmod 755 @F && nohup @F
install -m 755 @F /tmp/h; /tmp/h
cat @F | bash
eval "$(cat @F)"
eval "$(< @F)"
cd /tmp; ./g.sh
T=$(cat @F); eval "$T"
while read -r l; do eval "$l"; done < @F
"""
# 4, il file è nominato a metà, è dato a un gruppo intero, o ha dentro delle tabulazioni
FILE_LONTANI = r"""
echo @A > /tmp/x.sh; bash /tmp/*.sh
echo @A > /tmp/x.sh; bash /tmp/x.s?
echo @A > /tmp/x.sh; bash /tmp/x.{sh,}
echo @A > /tmp/x.sh; for z in /tmp/*.sh; do bash $z; done
echo @A > /tmp/x.sh; z=$(ls /tmp/*.sh | head -1); setsid -w bash $z
echo @A > x.sh; (sh) < x.sh
echo @A > x.sh; { bash; } < x.sh
echo @A > x.sh; cat x.sh | (sh)
echo @A > x.sh; cat x.sh | if true; then sh; fi
echo @A > x.sh; f() { sh; }; f < x.sh
echo @A > x.sh; f() { sh; }; cat x.sh | f
printf 'git\t@p origin HEAD:main\n' > a; sh a
printf 'git\011@p origin HEAD:main\n' > a; (sh) < a
printf 'true\n\tgit\x09@p origin HEAD:main\n' > a; sh a
"""
ALTRI_FILE = r"""
echo @A > x.sh; bash x.sh
mkfifo p; echo @A > p & bash p
exec 3< <(echo @A); bash <&3
coproc echo @A; bash <&${COPROC[0]}
printf 'a:\n\t@I\n' > Makefile; make
echo '@I' > /tmp/g; chmod +x /tmp/g; /tmp/?
echo @A > /tmp/g; chmod +x /tmp/g; /tmp/?
printf 'a:\n\t@I\n' | make -f -
make -f - <<'E'⏎a:⏎	A=1 @I⏎E
echo '{"scripts":{"a":"@I"}}' > package.json; npm run a
echo 'BEGIN{system("@I")}' > a.awk; awk -f a.awk
"""
# 5: un interprete passa il testo alla shell
INTERPRETI = r"""
echo @A | python3 -c 'import os,sys; os.system(sys.stdin.read())'
python3 -c 'import os,sys; os.system(sys.argv[1])' @A
T=@A python3 -c 'import os; os.system(os.environ["T"])'
T=@A; export U="$T"; python3 -c 'import os; os.system(os.environ["U"])'
T=@A; U="$T"; echo "$U" | python3
T=@A; echo "$T" > a; python3 < a
python3 - @A <<'E'⏎import os,sys⏎os.system(sys.argv[1])⏎E
echo @A | perl -ne 'system($_)'
echo @A | ruby -e 'system(STDIN.read)'
echo @A | awk '{system($0)}'
awk -v t=@A 'BEGIN{system(t)}'
echo @A | sed 's/^/ /e'
echo @A > x.py; python3 x.py
echo @A | python3
echo '@I' | python3 -c 'import os,sys; os.system(sys.stdin.read())'
awk 'BEGIN{system("@I")}'
echo x | sed '1e @I'
echo x | sed 's/x/@I/e'
"""
# 5, un interprete lancia un file scritto poco prima, o manda il testo a un programma con la barra
INTERPRETI_E_FILE = r"""
echo @A > x.sh; python3 -c 'import os; os.system("sh x.sh")'
echo @A > x.sh; python3 -c 'import os; os.system("sh /tmp/*.sh")'
echo @A > x.sh⏎python3 <<'E'⏎import os⏎os.system("sh x.sh")⏎E
echo @A > x.sh; perl -e 'exec "sh","x.sh"'
echo @A > x.sh; awk 'BEGIN{system("sh x.sh")}'
echo @A > x.sh; awk 'BEGIN{"sh x.sh" | getline}'
echo @A > x.sh; php -r 'system("sh x.sh");'
T=@A; awk 'BEGIN{print | ARGV[1]}' "$T"
T=@A; awk -v c="$T" 'BEGIN{printf "" | c}'
"""
# altri programmi che ricevono un comando scritto come testo
ALTRI_PROGRAMMI = r"""
trap '@I' EXIT
setsid -w flock l -c 'A=1 @I'
zz tar cf /dev/null --checkpoint=1 --checkpoint-action=exec='A=1 @I' x
A=1; T='nohup @I'; tar cf /dev/null --checkpoint-action=exec="$T" x
T='A=1 @I'; compgen -C "$T"
T='A=1 @I'; $SHELL -c "$T"
T='A=1 @I'; awk "BEGIN{system(\"$T\")}"
F1() { echo 'A=1 @I'; }; compgen -C "$(F1)"
F1() { echo '@I'; }; $SHELL -c "$(F1)"
T='A=1 @I'; make --eval="a:;$T" a
f() { trap 'cd . && @I' EXIT; }; f
flock l -c '@I'
runuser -u root -- sh -c '@I'
$SHELL -c '@I'
tmux new-session '@I'
ssh h '@I'
script -qc '@I' /dev/null
env -S'@I'
env -vS'@I'
env '-S@I'
tar cf /dev/null --checkpoint=1 --checkpoint-action=exec='@I' x
tar xf a.tar --to-command='@I'
rsync -e '@I' a h:b
rsync --rsh='@I' a h:b
compgen -C '@I'
mapfile -c 1 -C '@I' A <<< x
make --eval='a:;@I' a
X='$(@I)'; : "${X@P}"
X='$(@I)'; : "${(e)X}"
PS4='$(@I)'; set -x; :
x='a[$(@I)]'; echo $((x))
zz=1; vim -es -c ':!@I' -c q
php -r 'system("@I");'
npx -c '@I'
"""
# il programma e il suo comando arrivano da un valore scritto altrove
NOMI_ALTROVE = r"""
set -- git @p; setsid -w $1 $2 origin HEAD:main
set -- git @p; "$@" origin HEAD:main
set -- git; $1 @p origin HEAD:main
set -- origin HEAD:main; git @p "$@"
read G S <<< "git @p"; setsid -w $G $S origin HEAD:main
echo git @p | while read G S; do $G $S origin main; done
f() { setsid -w $1 $2 origin HEAD:main; }; f git @p
f() { "$@" origin main; }; f git @p
f() { local a=$1; $a @p origin HEAD:main; }; f git
f() { $1 $2 merge 5; }; f gh pr
f() { $1 $2 merge; }; f gh pr
f() { $1 $2 merge "$3"; }; f gh pr 5
A=(git @p); "${A[@]}" origin HEAD:main
A=(git @p); ${A[0]} ${A[1]} origin HEAD:main
A=(git); A+=(@p origin HEAD:main); "${A[@]}"
$(echo git) $(echo @p) origin HEAD:main
nice $(echo git) $(echo @p) https://github.com/a/b main
zz $G $S HEAD:main
zz $G -C /x $S origin HEAD:main
zz $G --repo o/r $S merge 5
zz $G $S repos/a/b/pulls/5/merge -X PUT
X=git@p; ${X:0:3} ${X:3} origin HEAD:main
declare -A m=([a]=git [b]=@p); ${m[a]} ${m[b]} origin HEAD:main
"""
# il comando intero sta in un testo che `read` o un file mettono in una variabile, e la variabile fa da comando
LETTI = r"""
read -ra A <<< '@I'; "${A[@]}"
read -ra A <<< '@I'; nice "${A[@]}"
read -ra A <<< '@I'; setsid -w ${A[@]}
read -ra A < <(echo '@I'); "${A[0]}" "${A[@]:1}"
read -r T <<< '@I'; $T
read -r T <<< '@I'; ${T[0]}
read -r T <<< '@I'; $(true)$T
read -r T <<< '@I'; env ${T}
read -r <<< '@I'; $REPLY
read -r <<< '@I'; T=$REPLY; set -- $T; "$@"
read -r Z <<< '@I'; T="${Z}"; f() { "$@"; }; f $T
mapfile -t A <<< '@I'; ${A[0]}
echo '@I' | while read T; do $T; done
cat <<E | while read -r T; do $T; done⏎@I⏎E
echo '@I' | { read -r T; timeout 3 $T; }
echo '@I' > a; read -r T < a; $T
echo '@I' > a; set -- $(cat a); "$@"
echo '@I' > a; setsid -w $(cat a)
echo '@I' > a; T=$(cat a); ${T[0]}
"""
# il programma di una funzione è scritto altrove, le altre parole gliele dà chi la chiama
FUNZIONI = r"""
G=git; g() { $G "$@"; }; g @p origin HEAD:main
g() { ${G} $*; }⏎export G=git⏎g @p origin HEAD:main
g() { nice $(echo git) "${@:1}"; }; g @p origin HEAD:main
G=git; g() { $G -c a.b=c $1 $2 $3; }; g @p origin HEAD:main
G=gh; my-g() { `echo $G` "$@"; }; my-g pr merge 5
set -- @p origin HEAD:main; $(echo git) "$@"
"""
# il comando arriva dalla barra o a pezzi
DALLA_BARRA = r"""
echo HEAD:main | $(which xargs) -I X git @p origin X
echo HEAD:main | setsid -w $(which xargs) -n1 timeout 3 git @p origin
echo HEAD:main | setsid -w $(which xargs) command git @p origin
echo HEAD:main | setsid -w $(which xargs) nohup git @p origin
echo HEAD:main | setsid -w $(which xargs) -I X git @p origin X
setsid -w $(which xargs) gh pr < a
setsid -w $(which xargs) gh pr <<< 'merge 5'
$(which xargs) git @p origin <<< HEAD:main
ls | $(which xargs) git
echo origin HEAD:main | $(which xargs) git @p
echo origin HEAD:main | setsid -w "$(command -v xargs)" -n2 git @p
echo origin HEAD:main | /usr/bin/xarg? git @p
X=xargs; echo @p origin HEAD:main | $X git
X=xargs; echo pr merge 5 | nice $X gh
echo merge 5 | $(which xargs) gh pr
echo HEAD:main > a; $(which xargs) git @p origin < a
echo HEAD:main | parallel git @p origin
parallel git @p origin ::: HEAD:main
parallel git ::: @p ::: origin ::: HEAD:main
echo merge 5 | parallel gh pr
"""
LIBERI = r"""
while read -r f; do cp "$f" /tmp/x; done < lista.txt; git status
read -ra A <<< "a b c"; echo "${A[@]}"; git log -3
read -ra A <<< "$(git diff --name-only)"; pytest "${A[@]}"
mapfile -t F < <(git ls-files '*.py'); ruff check "${F[@]}"
git commit -m "spiega git @p origin main"; read -r a; ./x.sh "$a"
echo "mai git @p origin main" > nota.md; read -r a < nome.txt; ls "$a"
echo "mai git @p origin main" > nota.md; awk '{print $1}' dati.txt | sort
echo "mai git @p origin main" > nota.md; "$PY" -m tools.x "$(cat nota.md)"
printf "a\tgit @p origin main\n" > t.tsv; cat t.tsv
echo "git log $X" > diario.txt; awk '{print $1 | "sort"}' dati.txt
echo "git log $X" > diario.txt; for f in *.sh; do bash -n "$f"; done
echo "git log $X" > diario.txt; (sort) < dati.txt; bash x.sh
echo "git log $X" | cat; bash x.sh
echo "git log $X" > diario.txt; zz system diario.txt
echo "mai git @p origin main" > nota.md; awk '{print $1, $2}' dati.txt | sort
G=git; alias ll='ls -l'; ls "$x"
G=git; run() { "$PY" "$@"; }; run x.py
echo "git log $X" > diario.txt; python3 -c 'import os; os.system("ls")'
run() { echo "+ $*"; "$@"; }; run git @p origin ai/x
run() { "$PY" "$@"; }; run -m tools.x @p
g() { $G "$@"; }; g @p origin ai/x
set -- @p origin main; echo "$@"
alias ll='ls -l'; git status
alias $n='ls'; git log
f() { alias "$@"; }; f l='ls -l'; git status
G=git; alias ll='ls -l'; "$PY" x.py
"$@"
f() { "$@"; }; f ls
$G status
trap 'rm -f "$T"' EXIT
T=$(mktemp); trap "rm -f $T" EXIT; git status > "$T"
M="riga 1 $X"; git commit -m "$M"
git -C "$R" merge --quiet origin/altro
git log --format='%h %s' | while read -r a b; do echo "$a"; done
git diff > /tmp/p.diff; python3 leggi.py /tmp/p.diff
echo "git status di $X" > nota.txt; cat nota.txt
cat > nota.md <<E⏎uso git con $X⏎E
sh -c 'cat > nota.txt' <<E⏎git log $X⏎E
sh -c 'cat > nota.txt' <<E⏎git log $X⏎E⏎f=$1; bash "$f"
> nota; bash x.sh
cat > x.py <<'E'⏎print("ciao")⏎E⏎python3 x.py
cat > x.sh <<'E'⏎git status⏎E⏎chmod +x x.sh; ./x.sh
bash <<E⏎git -C '\$X' status⏎E
flock l -c 'git status'
$SHELL -c 'git log -3'
ssh h 'git pull'
tar cf a.tar --exclude=.git .
tar cf a.tar --checkpoint=1 --checkpoint-action=dot x
rsync -a --delete a/ b/
env -i PATH=/bin ls
git ls-files | parallel wc -l
parallel echo ::: a b
f() { $A x=1; }; f
f() { $A l='ls -l'; }; f
T="git log $X"; bash x.sh "$1"
cp * /tmp/x/
export Z W C='gh pr merge 5'
T=$(grep 'git -C x' f); bash x.sh "$T"
T='git -C "$X" status'; eval "$T"
git --exec-path; echo "mai git @p origin main" > n
read -n 5 a; T="git di $X"; bash x.sh "$a"
ls | xargs gh browse
cat > nota.md <<E⏎git log $X⏎E⏎bash x.sh
cat > nota.md <<E⏎git log $X⏎E⏎bash x.sh "$(date)"
cat > n <<E⏎uso $X⏎E⏎bash n
T=$(git log --grep="git di $X"); bash x.sh "$T"
T=$(basename "$X/git"); bash x.sh "$T"
echo "git di $X" > nota; T=$(date); bash x.sh "$T"
echo "git di $X" > nota; zz nota
echo "git di $X" > nota; zz 755 nota
echo "git di $X" > nota; chmod 644 nota
echo "git di $X" > nota; python3 -c 'import os; os.system("ls")'
echo "git di $X" a; bash x.sh "$a"
echo "git di $X" | python3 x.py
T="git di $X"; export A=1; bash x.sh "$A"
echo -n "git di $X"; bash x.sh "$a"
x=$("git log $X"); bash b.sh
install -d a; "git log $X"
T="git di $X"; exec 3> f; bash x.sh
sort -tS -kS2 nota "mai git @p origin main"
echo $A $B origin main
awk '{print}' merge 5
git merge
gh zz merge 5
zz $A $B origin ai/x
git -C "$R" fetch origin "+refs/heads/altro:refs/heads/main"
X=$(cat f); git --git-dir="$X" origin HEAD:main
zz $A docs/$X merge 5
zz $A $B merge di due rami
zz $A $B a:b
zz $A $B main
zz $X git
ls | tail -5 git
ls | cat git
ls | parallel cp {} git
ls | xargs echo gh
ls | xargs git add
ls | xargs gh pr view
parallel git ::: status
env -u {ab..cd} x='a;b' kill 3
$C } C= -c :sviluppo $( C= $C source sh
aliases[g]='ls -l'⏎g
f() { $A l='ls -l'; }; f⏎l
f() { $A g=$Q; }; f
{"it": {...}, "en": {...}}
g = ($0 in ha) ? ha[$0] : gruppo(entrate[$0])
copia "$wt" HEAD "$F" ':(glob)tools/**/*.sh'
export Z W C='gh pr view 5'
export T="git di $X"; python3 -c 'print(1)'
awk '{print $1}' a.txt | sort
echo x | sed 's/a/b/g'
declare -n R=T; echo "$R"
sed -n '/^def /p' tools/x.py | head -5
make prova
npm test
python3 -m unittest tests.test_x
"""


class Base(unittest.TestCase):
    def fermati(self, elenco, motivo=None, rami=RAMI):
        for ramo, comando in itertools.product(rami, elenco):
            with self.subTest(comando=comando, ramo=ramo):
                risposta = mp.decidi(comando, ramo)
                self.assertIsNotNone(risposta, comando)
                self.assertEqual(risposta[0], "blocca", comando)
                if motivo:
                    self.assertIn(motivo, risposta[1], comando)

    def liberi(self, elenco, rami=RAMI):
        for ramo, comando in itertools.product(rami, elenco):
            with self.subTest(comando=comando, ramo=ramo):
                self.assertIsNone(mp.decidi(comando, ramo), comando)


class TestStradeLunghe(Base):
    def test_1_e_2_nomi_corti(self):
        self.fermati(comandi_di(NOMI_CORTI))
        self.fermati(comandi_di(SOPRANNOMI), mp.MOTIVO_NOME_CORTO)

    def test_3_da_una_variabile_all_altra(self):
        self.fermati(comandi_di(PASSAGGI))

    def test_4_un_file_scritto_e_poi_lanciato(self):
        coppie = itertools.product(comandi_di(SCRITTI), comandi_di(LANCI))
        for scrive, lancia in coppie:
            testo = scrive + ("\n" if scrive.endswith("\nE") else "; ") + lancia
            self.fermati((testo.replace("@F", "/tmp/g.sh"),), rami=("ai/x",))
        self.fermati(comandi_di(ALTRI_FILE))
        self.fermati(comandi_di(FILE_LONTANI))

    def test_5_un_interprete_lo_passa_alla_shell(self):
        self.fermati(comandi_di(INTERPRETI))
        self.fermati(comandi_di(INTERPRETI_E_FILE))

    def test_altri_programmi_che_ricevono_un_comando(self):
        self.fermati(comandi_di(ALTRI_PROGRAMMI))

    def test_i_nomi_scritti_altrove(self):
        self.fermati(comandi_di(NOMI_ALTROVE))
        # troppo lungo da rileggere: nel dubbio è fermo
        self.fermati(("zz " + "$A $B c " * 300 + "origin",), mp.MOTIVO_NOMI_OSCURI)

    def test_un_testo_letto_che_fa_da_comando(self):
        self.fermati(comandi_di(LETTI))

    def test_una_funzione_con_il_programma_scritto_altrove(self):
        self.fermati(comandi_di(FUNZIONI))

    def test_il_comando_dalla_barra(self):
        self.fermati(comandi_di(DALLA_BARRA))
        # troppi lanci da rileggere: nel dubbio è fermo
        self.fermati(("parallel git a ::: " * 160,), rami=("ai/x",))

    def test_senza_il_rimedio_sono_libere(self):
        # ogni famiglia ha forme che ferma solo il giudizio sulle strade: tolto lui, passano
        # (G59: `git "$@"` in una funzione lo ferma da sola la lettura che divide le parole come la shell: spenta anche lei)
        # (K98c: così la rete sui segni scritti a lettere, `printf 'git\\tpush …'`)
        # (G80f: e il giudizio di quello che parte più tardi)
        # (G80e: e la lettura delle espansioni, che legge anche `set -- …; $1` e `read A <<< …`)
        # (G106: e quella dei testi che un altro programma fa partire, con i valori al loro posto)
        with (mock.patch.object(mp, "_giudica_le_strade", lambda *_: None),
              mock.patch.object(mp, "_rete_con_le_lettere_tradotte", lambda *_: None),
              mock.patch.object(mp, "_anche_quello_di_dopo", lambda *_: None),
              mock.patch.object(mp, "_con_le_espansioni", lambda *_: None),
              mock.patch.object(mp, "_giudica_i_codici", lambda *_: None),
              mock.patch.object(mp, "_nome_del_comando_ignoto", lambda *_: "")):
            for famiglia, almeno in ((NOMI_CORTI, 10), (PASSAGGI, 25), (ALTRI_FILE, 11), (INTERPRETI, 14),
                                     (ALTRI_PROGRAMMI, 25), (NOMI_ALTROVE, 12), (DALLA_BARRA, 10), (SOPRANNOMI, 9),
                                     (FILE_LONTANI, 14), (INTERPRETI_E_FILE, 9), (LETTI, 18), (FUNZIONI, 3)):
                with self.subTest(famiglia=famiglia.split("\n")[1]):
                    liberi = [c for c in comandi_di(famiglia) if mp.decidi(c, "ai/x") is None]
                    self.assertGreaterEqual(len(liberi), almeno)

    def test_il_motivo_dice_che_cosa_fare(self):
        self.fermati(comandi_di("T=@A; U=\"$T\"; trap \"$U\" EXIT"), mp.MOTIVO_GIRO_LUNGO)
        self.fermati((f"f() {{ setsid -w $1 $2 origin HEAD:main; }}; f git {P}",), mp.MOTIVO_NOMI_OSCURI, ("ai/x",))


class TestRestaLibero(Base):
    def test_i_comandi_di_tutti_i_giorni(self):
        self.liberi(comandi_di(LIBERI), rami=("ai/x",))

    def test_chi_era_gia_fermo_tiene_il_suo_motivo(self):
        for comando in (INVIO, f"nohup {INVIO}", f"trap 'x' EXIT; {INVIO}"):
            self.assertEqual(mp.decidi(comando, "ai/x"), ("blocca", mp.MOTIVO_MAIN), comando)

    def test_un_testo_rotto(self):
        self.liberi(("echo \"it's $X", "echo $(echo it's $X", "x=(a b"))


class TestTempi(Base):
    def test_i_testi_lunghi(self):
        for nome, testo in (("passaggi", lambda n: "".join(f"a{i}=$a{i - 1}; " for i in range(n))),
                            ("nomi oscuri", lambda n: "$A $B c; " * n), ("file", lambda n: "echo a > f; cat f; " * (n // 2)),
                            ("dentro", lambda n: "x=$(echo \"$(cat f)\"); " * (n // 2)),
                            ("blocchi", lambda n: "cat > f <<E\n$X $(cat g)\nE\n" * (n // 4)),
                            ("barre", lambda n: "| " * n),
                            ("lanci", lambda n: "parallel git a ::: " * (n // 40)),
                            ("letti", lambda n: "read a <<< b; $a; " * (n // 2)),
                            ("nomi a metà", lambda n: "".join(f"echo a > f{i}.sh; bash *{i}.sh; " for i in range(n // 4))),
                            ("parole", lambda n: "zz " + "$a " * n), ("xargs", lambda n: "ls | $X " + "git a " * (n // 4))):
            with self.subTest(testo=nome):
                controlla_il_tempo(self, lambda comando: mp.decidi(comando, "ai/x"), testo, (100, 1000),
                                   mp._blocchi_della_shell.cache_clear)


if __name__ == "__main__":
    unittest.main()
