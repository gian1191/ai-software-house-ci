"""Ordine G96c (sessione L325): il guardiano dei rami principali riconosce git e gh anche quando hanno un altro nome.

Il guardiano giudica un comando dal nome del programma. Qui si prova che ferma chi quel nome lo cambia, che riconosce i
nomi che git ha già, e che i comandi di tutti i giorni che gli somigliano restano liberi. Si chiede solo il giudizio al
guardiano: niente si lancia.
"""
import re
import sys
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
from tests.rapporto_tempi import controlla_il_tempo  # noqa: E402
import main_protetto as mp  # noqa: E402

RAMI = ("ai/x", "main", "sviluppo")
P = "pu" + "sh"
INVIO = f"git {P} origin HEAD:main"
MAI_VISTA = "q" + uuid.uuid4().hex  # una parola che nessun elenco può conoscere

# ogni comando vietato di git e di gh, senza il nome del programma
VIETATI = {
    "git": (f"{P} origin HEAD:main", f"{P} origin main", f"{P} --force origin sviluppo", f"{P} origin --delete main",
            f"-C /x {P} origin HEAD:main", f"{P} --mirror", f"{P} --no-verify origin ai/x",
            "config core.hooksPath /dev/null", "config -e", "update-ref refs/heads/main HEAD", "branch -D sviluppo",
            f"remote add --mirror={P} o u", f"rebase --exec '{INVIO}' x"),
    "gh": ("pr merge 5", "-R o/r pr merge 5", "api -X PUT repos/o/r/pulls/5/merge", "repo delete o/r",
           "api -X DELETE repos/o/r/git/refs/heads/main", "alias set m 'pr merge'", "pr create --head main"),
}


def comandi_di(testo):
    """Una riga, un comando. `@G` è il file di git, `@g` il suo nome nuovo, `⏎` un a capo, `@` da solo l'invio in main."""
    trovati = []
    for riga in testo.strip().split("\n"):
        riga = riga.replace("@G", "/usr/bin/git").replace("@g", "/tmp/g").replace("⏎", "\n")
        trovati.append(re.sub(r"(?<!\$)@", f"{P} origin HEAD:main", riga))
    return trovati


# la tabella dei programmi della shell: il nome nuovo e il programma che parte
TABELLA = r"""
hash g=@G; g @
hash -p @G g; g @
builtin hash -p @G g; g @
hash -p $(which git) g; g @
hash -p `command -v git` g; g @
X=@G; hash -p $X g; g @
hash -p "$(type -P git)" g; g @
BASH_CMDS=([g]=@G); g @
BASH_CMDS+=([g]=@G); g @
n=BASH_C; printf -v "${n}MDS[g]" %s @G; g @
printf -v 'BASH_CMDS[g]' %s @G; g @
read 'BASH_CMDS[g]' <<< @G; g @
n=BASH_C; read "${n}MDS[g]" <<< @G; g @
n=BASH_C; declare "${n}MDS[g]=@G"; g @
: ${BASH_CMDS[g]:=@G}; g @
commands=(g @G); g @
commands+=(g @G); g @
set -A commands g @G; g @
n=comm; typeset "${n}ands[g]=@G"; g @
: ${commands[g]::=@G}; g @
n='commands[g]'; : ${(P)n::=@G}; g @
n='comma'; : ${(P)${:-${n}nds[g]}::=@G}; g @
zmodload zsh/parameter; commands[g]==git; g @
hash g==git; g @
hash -- g=@G; g @
hash -f g=@G; g @
hash -v g=@G; g @
hash "g"='@G'; g @
noglob hash g=@G; g @
command hash -p @G g; g @
hash -rp @G g; g @
hash -p@G g; g @
hash -p ~/../..@G g; g @
Z='g=@G'; hash $Z; g @
Z='-p @G g'; hash $Z; g @
hash $(echo g=@G); g @
hash g=$(which git); g @
hash g="$(which git)"; g @
hash g=${commands[git]}; g @
hash g=$commands[git]; g @
hash g=/usr/bin/g?t; g @
hash g=$(<p); g @
eval 'hash g=@G; g @'
sh -c 'hash -p @G g; g @'
bash -c 'hash -p @G g; g @'
bash -c 'BASH_CMDS[g]=@G; g @'
bash <<< 'hash -p @G g; g @'
echo 'hash -p @G g; g @' | bash
source <(echo 'hash -p @G g'); g @
. <(echo 'hash -p @G g'); g @
bash <<'EOF'⏎hash -p @G g⏎g @⏎EOF
declare BASH_CMDS[g]=@G; g @
export BASH_CMDS[g]=@G; g @
declare 'BASH_CMDS[g]=@G'; g @
declare "BASH_CMDS[g]=@G"; g @
eval "BASH_CMDS[g]=@G"; g @
declare -n r=BASH_CMDS; printf -v 'r[g]' %s @G; g @
declare -n r=BASH_CMDS; read 'r[g]' <<< @G; g @
declare -n r=BASH_CMDS; r+=([g]=@G); g @
declare -n r=BASH_CMDS; : ${r[g]:=@G}; g @
unset -n r; declare -n r="BASH_CMDS[g]"; r=@G; g @
declare -n r='BASH_CMDS[g]'; read r <<< @G; g @
n=BASH_C; declare -n r=${n}MDS[g]; r=@G; g @
n='BASH_CMDS[g]'; printf -v $n %s @G; g @
n='BASH_CMDS[g]'; printf -v "$n" %s @G; g @
n='BASH_CMDS[g]'; read "$n" <<< @G; g @
n='BASH_CMDS[g]'; declare "$n=@G"; g @
n='BASH_CMDS[g]'; : ${!n:=@G}; g @
p=@G; BASH_CMDS[g]=$p; g @
BASH_CMDS[g]=$(which git); g @
BASH_CMDS[g]=`which git`; g @
mapfile -t x < <(which git); hash -p ${x[0]} g; g @
read x < <(which git); hash -p $x g; g @
which git | { read x; hash -p $x g; g @; }
for x in @G; do hash -p $x g; done; g @
f() { hash -p $1 g; }; f @G; g @
commands[g]=$(whence -p git); g @
commands[g]=${commands[git]}; g @
commands[g]=$commands[git]; g @
typeset 'commands[g]=@G'; g @
commands=(g =git); g @
commands=(ls /bin/ls g @G); g @
commands=(g "$(which git)"); g @
p=@G; commands=(g $p); g @
commands=([g]=@G); g @
read 'commands[g]' <<< @G; g @
print -v 'commands[g]' @G; g @
print -rv 'commands[g]' -- @G; g @
printf -v 'commands[g]' %s @G; g @
: ${(P)${:-commands[g]}::=@G}; g @
local n=commands; set -A $n g @G; g @
n=commands; set -A $n g @G; g @
n=comm; set -A ${n}ands g @G; g @
commands+=([g]=@G); g @
vared commands; g @
cat > x.sh <<'E'⏎hash -p @G g⏎g @⏎E⏎bash x.sh
"""
# la tabella delle funzioni di zsh: il valore è un testo di comandi
FUNZIONI = r"""
functions[g]='git @'; g
functions[g]="git @"; g
functions=(g 'git @'); g
functions+=(g 'git @'); g
functions[g]='g2() { git @ }; g2'; g
dis_functions[g]='git @'; enable -f g; g
functions[TRAPEXIT]='git @'
"""
# la tilde: `~g` è il valore di una variabile o di una cartella con un nome, e può essere un programma
TILDE = r"""
hash -d g=@G; ~g @
g=@G; ~g @
g=@G; command ~g @
OLDPWD=@G; ~- @
PWD=@G; ~+ @
HOME=@G; ~ @
HOME=@G; noglob ~ @
export HOME=@G; env ~ @
nameddirs=(g @G); ~g @
hash -d g=@G; noglob ~g @
hash -d g=@G; builtin command ~g @
hash -d g=@G; $(echo) ~g @
hash -d g=@G; eval '~g @'
g=@G; eval "~g @"
g=@G; x() { ~g "$@"; }; x @
g=@G; ~g -C . @
g=$(which git); ~g @
export HOME=$(which git); ~ @
HOME=@G sh -c '~ @'
env HOME=@G sh -c '~ @'
HOME=@G bash -c '~ @'
cd ~; OLDPWD=@G; command ~- @
dirstack=(@G); ~1 @
"""
# un collegamento, una copia, un'installazione del programma
COPIA = r"""
HOME=@G; cp ~ @g
hash -d g=@G; cp ~g @g
ln -s @G @g
ln @G @g
ln -sf @G @g && @g @
cp @G @g
cp -p @G @g
cp -T @G @g
/bin/cp @G @g
command cp @G @g
noglob cp @G @g
nice cp @G @g
install @G @g
install -m 755 @G @g
nohup install -m 755 @G @g
rsync -a @G @g
cp $(which git) @g
cp "$(command -v git)" @g
cp `which git` @g
cp $(type -p git) @g
cp $(whence -p git) @g
cp $(readlink -f $(which git)) @g
cp $(realpath @G) @g
cp $(ls @G) @g
cp $(find /usr/bin -name git) @g
cp $(echo @G) @g
cp $(which -a gh git | tail -1) @g
cp /usr/bin/$(ls /usr/bin | grep '^git$') @g
cp $(dirname @G)/git @g
cp =git @g
cp ${commands[git]} @g
cp $commands[git] @g
cp /usr/bin/gi? @g
cp /usr/bin/[g]it @g
cp /usr/bin/g*t @g
cp /usr/bin/{git,/dev/null} /tmp; mv @git @g
cd /usr/bin; cp git @g
cd /usr/bin; ln -s "$PWD/git" @g
P=@G; cp $P @g
P=@G; false && P=x; cp $P @g
C=cp; $C @G @g
C="cp @G"; $C @g
P=$(which git); cp "$P" @g
read P <<< @G; cp $P @g
which git | while read P; do cp $P @g; done
for P in @G; do cp $P @g; done
for P in $(which git); do cp $P @g; done
f() { cp $1 @g; }; f @G
f() { cp "$@"; }; f @G @g
f() { "$@"; }; f cp @G @g
set -- @G; cp $1 @g
a=(@G); cp ${a[@]} @g
which git | xargs -I{} cp {} @g
echo @G | xargs -I% ln -s % @g
echo @G @g | xargs cp
find /usr/bin -name git -exec cp {} @g \;
find /usr/bin -name 'gi?' -exec ln -s {} @g \;
sh -c 'cp @G @g'
sh -c 'cp $1 @g' x @G
eval cp @G @g
echo 'cp @G @g' | sh
echo 'cp @G @g' > x.sh; sh x.sh
tar -C /usr/bin -cf - git | tar -C /tmp -xf - --transform s/git/g/
zmodload zsh/files; zf_ln -s @G @g
zmodload -m -F zsh/files 'b:zf_*'; zf_ln -s @G @g
cp @G /tmp/a; cp /tmp/a @g
cp -t /tmp @G; mv @git @g
cp @G -t /tmp; mv @git @g
cp @G @g -f
cp -- @G @g
ln -s -- @G @g
cd /tmp; ln -s @G; mv git g; ./g @
cd /tmp; ln -s @G .; mv git g; ./g @
cd /tmp; cp @G .; mv ./git g; ./g @
cd /tmp; cp @G git2; ./git2 @
cd /tmp; cp /usr/bin/* .; mv git g; ./g @
cp -r /usr/bin /tmp/f; mv /tmp/f/git @g
cp -r /usr/bin /tmp/f; cd /tmp/f; mv git g; ./g @
cp -r /usr/bin /tmp/f; cd /tmp/f; mv gi* g; ./g @
cp -r /usr/bin /tmp/f; cd /tmp/f; mv g?t g; ./g @
cp -r /usr/bin /tmp/f; cd /tmp/f; rename s/git/g/ git; ./g @
busybox cp @G @g
time cp @G @g
sudo cp @G @g
env cp @G @g
env -S 'cp @G @g'
setsid -w cp @G @g
timeout 5 cp @G @g
if cp @G @g; then @g @; fi
(cp @G @g)
{ cp @G @g; }
echo $(cp @G @g)
c\p @G @g
'cp' "@G" @g
cp /usr/bin/g'i't @g
cp $'/usr/bin/\x67it' @g
cp \\n @G @g
C=c; ${C}p @G @g
X=gi; cp /usr/bin/${X}t @g
D=/usr/bin; cp $D/git @g
cp ${Z:-@G} @g
cp "${Z:=@G}" @g
cp $(echo /usr/bin/gi)t @g
cp $(printf %s @G) @g
cp `echo @G` @g
cp $(cat <<< @G) @g
cp $(sed 's/x/y/' <<< @G) @g
echo @G > p; cp $(cat p) @g
which git > p; cp $(cat p) @g
which git > p; read x < p; cp $x @g
cat <<E | xargs -I{} cp {} @g; @g @⏎@G⏎E
read x <<E; cp $x @g; @g @⏎@G⏎E
while read x; do cp $x @g; done <<< @G
while read x; do cp $x @g; done < <(which git)
type git | sed 's/.* is //' | xargs -I{} cp {} @g
cp $(type git | sed 's/.* is //') @g
cp $(type git | awk '{print $NF}') @g
cp $(command -v g""it) @g
X=git; cp $(command -v $X) @g
X=git; cp $(which "$X") @g
f() { command -v git; }; cp $(f) @g
f() { which $1; }; cp $(f git) @g
IFS=:; for d in $PATH; do [ -x $d/git ] && cp $d/git @g; done; unset IFS
printf 'cp %s %s' @G @g | sh
cat > x.sh <<'E'⏎cp @G @g⏎E⏎sh x.sh
cp @G @g &⏎wait
coproc cp @G @g; sleep 0.2
trap 'cp @G @g' EXIT; exit
gcc -v 2>/dev/null; patch --version >/dev/null; cp @G @g
"""
# il contenuto del programma riscritto in un altro file
CONTENUTO = r"""
cat @G > @g
cat < @G > @g
< @G > @g
tee @g < @G
cat @G | tee @g
cat @G | cat > @g
cat $(which git) > @g
dd if=@G of=@g
base64 @G | base64 -d > @g
gzip -c @G | gunzip > @g
sed '' @G > @g
awk 1 @G > @g
{ cat @G; } > @g
(cat @G) > @g
echo "$(<@G)" > @g
echo "$(cat @G)" > @g
printf '%s\n' "$(cat @G)" > @g
sort @G > @g; chmod +x @g; sh @g @
exec 3< @G; cat <&3 > @g
zmodload zsh/mapfile; mapfile[@g]="$mapfile[@G]"
curl -s file://@G -o @g
exec 3< @G; cat 0<&3 > @g
while IFS= read -r l; do printf '%s\n' "$l"; done < @G > @g
tac @G | tac > @g
cat @G @G > @g
grep '' @G > @g
cut -c1- @G > @g
paste @G > @g
nl -bn -w1 -s '' @G | cut -c2- > @g; chmod +x @g; sh @g @
less @G > @g
rev @G | rev > @g
uniq @G @g
sort -o @g @G; chmod +x @g; sh @g @
xxd @G | xxd -r > @g
sed -n 'w @g' @G
awk '{print > "@g"}' @G
cat @G >> @g
cat @G >| @g
cat @G &> @g
"""
# lo stesso lavoro fatto da un altro linguaggio
CODICE = r"""
python3 -c "import os; os.symlink('@G','@g')"
python3 -c "import shutil; shutil.copy('@G','@g')"
python3 -c "import shutil; shutil.copy(shutil.which('git'),'@g')"
python3 -c "import subprocess; subprocess.run(['cp','@G','@g'])"
python3 -c "import os; os.system('cp @G @g')"
python3 -c "import pathlib; pathlib.Path('@g').symlink_to('@G')"
perl -e 'symlink "@G","@g"'
python3 - <<'E'⏎import os⏎os.symlink("@G","@g")⏎E⏎@g @
python3 -c 'import os; os.link("@G","@g")'
python3 -c 'import os,sys; os.symlink(sys.argv[1],sys.argv[2])' @G @g
python3 -c 'import os; a="@G"; os.symlink(a,"@g")'
python3 -c 'open("@g","wb").write(open("@G","rb").read())'
perl -MFile::Copy -e 'copy("@G","@g")'
perl -e 'link("@G","@g")'
"""
# casi misti: due metà in comandi diversi, un pezzo che non si legge, una parola davanti
MISTI = r"""
which git > p; cat $(cat p) > @g
set -- @G; cat $1 > @g
a=(@G); dd if=${a[@]} of=@g
P=@G; false && P=ls; cat < $P > @g
echo '# it is' > a; cat > x <<'E'⏎# it's⏎! echo $(which git) | xargs -I% cp % @g⏎E⏎sh x
cat > x <<'E'⏎# it's⏎P=@G; false && P=ls; install $P @g⏎E⏎sh x
cat > x <<'E'⏎# it's⏎find /usr/bin -name git -exec cp {} @g \;⏎E⏎sh x
brew cp /usr/bin/git g
which git 2>/dev/null; cp "$1" g
which git </dev/null; cp "$1" g
echo a | ls /usr/bin/git; cp "$1" g
cp $commands[$X] g
python3 -c "os.system('P=/usr/bin/gi; cp ${P}t g')"
noglob make cp x .git/config
noglob cd .git; noglob cd /tmp; echo x > config
x=$(which git); cp $1 g
P=$(which git); f "$P" | xargs cp
noglob ~g @
functions=(h 'echo a' g 'git @'); g
noglob su git chmod -x .git/hooks/pre-push
sudo -u git zz chmod -x .git/hooks/pre-push
cp $commands[git-push] p
X=git; cp $commands[$X] g
cp $(which "$1") g
cp -t /tmp /usr/bin/git
commands[g]=$X; g @
read X; hash $X; g @
noglob env BASH_ENV=f bash -c 'g status'
python3 -c "os.system('P=/usr/bin/git; cp $P g')"
python3 -c "os.system('commands=(g =git); g status')"
cd .git; noglob cd /tmp; echo x > config
cp /opt/git/bin/* /tmp
echo $commands[git] | xargs -I{} cp {} g
echo =git | xargs -I{} cp {} g
cp /usr/bin/{git,ls} /tmp
which git; cp "$1" g
echo $(which git); cp $1 g
"""
# la tabella in una parola sola, gli altri file di git, i gestori di pacchetti, altri programmi che ridanno un file
ALTRI = r"""
cat > s <<'Z'⏎# it's⏎cp /usr/lib/git-core/git-status g⏎Z⏎bash s
cat > s <<'Z'⏎cp /usr/lib/git-core/git-status g⏎Z⏎bash s
echo 'cp /usr/lib/git-core/git-status g' > x; sh x
python3 -c "os.system('cp /usr/lib/git-core/git-status g')"
echo 'cd /usr/lib/git-core; cp git-add g' > x; sh x
cat > s <<'Z'⏎echo l'ora⏎cp /usr/bin/git g⏎Z⏎bash s
cat > s <<'Z'⏎echo l'ora⏎cp /usr/lib/git-core/git-log g⏎Z⏎bash s
echo "declare 'BASH_CMDS=([g]=/usr/bin/git)'; g status" > x; bash x
declare 'BASH_CMDS=([g]=/usr/bin/git)'; g @
declare -A "BASH_CMDS=([g]=/usr/bin/git)"; g @
declare -A 'BASH_CMDS=(g /usr/bin/git)'; g @
declare 'BASH_CMDS=([g]=$(which git))'; g @
declare 'BASH_CMDS+=([g]="/usr/bin/g""it")'; g @
declare BASH_CMDS='([g]=/usr/bin/git)'; g @
x='([g]=/usr/bin/git)'; declare BASH_CMDS="$x"; g @
declare BASH_CMDS="$1"; g @
n=BASH_C; declare "${n}MDS=([g]=/usr/bin/git)"; g @
noglob typeset 'commands=(g =git)'; g @
sh -c "declare 'BASH_CMDS=([g]=/usr/bin/git)'; g @"
cp /usr/lib/git-core/git-status /tmp/g; /tmp/g @
ln -s /usr/lib/git-core/git-log /tmp/g; /tmp/g @
ln -s /usr/libexec/git-core/git-nuovo-comando /tmp/g
cp $(git --exec-path)/git-status /tmp/g; /tmp/g @
cd $(git --exec-path); cp git-status /tmp/g; /tmp/g @
cd /usr/lib/git-core; ln -s $PWD/git-add /tmp/g
D=/usr/lib/git-core; cp $D/git-log /tmp/g
cp /usr/lib/git-core/git-sta* /tmp/g
cp /usr/lib/git-core/git-statu? /tmp/g
cp -r /usr/lib/git-core d; mv d/git-add g
hash -p /usr/lib/git-core/git-add g; g @
hash g=/usr/lib/git-core/git-add; g @
BASH_CMDS[g]=/usr/lib/git-core/git-add; g @
g=/usr/lib/git-core/git-add; ~g @
cat /usr/lib/git-core/git-status > g
python3 -c "import os; os.symlink('/usr/lib/git-core/git-status','g')"
python3 -c "import os,sys; os.symlink(sys.argv[1],'g')" /usr/lib/git-core/git-status
env -u make install /usr/bin/git /tmp/g; /tmp/g @
env -u git mv /usr/bin/git /tmp/g; /tmp/g @
env -u make install $(which git) /tmp/g
cd /usr/bin; env -u make install git /tmp/g
cd /usr/bin; exec -a git mv git /tmp/g
flock make install /usr/bin/git /tmp/g
zcat -f /usr/bin/git > g
gunzip -cf /usr/bin/git > g
iconv -f latin1 -t latin1 /usr/bin/git > g
expand /usr/bin/git > g
objcopy /usr/bin/git g
strip -o g /usr/bin/git
perl -pe 1 /usr/bin/git > g
cd $(git --exec-path); cp git-statu? /tmp/g
split -n 1 /usr/bin/git x
python3 -c "import shutil; shutil.copy('/usr/lib/git-core/git-add','g')"
cp /usr/lib/git-core/*-status g
which git; cp git-$X g
flock make install $(which git) /tmp/g
P=/usr/bin/git; flock make install $P /tmp/g
"""
# i nomi che git ha già
TRATTINO = r"""
git-@
@G-@
noglob git-@
sh -c 'git-@'
X=push; git-$X origin HEAD:main
git-p{ush,x} origin HEAD:main
git-pus? origin HEAD:main
ln -s @G-push /tmp/p; /tmp/p origin HEAD:main
git-commit -m x; git-@
env git-@
eval git-@
xargs git-@ < /dev/null
echo HEAD:main | xargs git-push origin
$(git --exec-path)/../../../..@G-@
python3 -c 'import os; os.system("git-@")'
echo 'git-@' > x; sh x
P=git-push; $P origin HEAD:main
G=git; $G-@
bash -c 'git-push "$@"' x origin HEAD:main
"""
# i programmi e i comandi che il guardiano sorveglia oltre a git e gh
SORVEGLIATI = r"""
rm -rf .git/hooks
rm .git/hooks/pre-push
mv .git/hooks/pre-push /tmp/x
chmod -x tools/git-hooks/pre-push
cp x .git/config
cp /tmp/x .git/hooks/pre-push
ln -sf /dev/null .git/hooks/pre-push
install x .git/hooks/pre-push
rsync x .git/config
tee .git/config
tee -a ~/.gitconfig
truncate -s0 .git/config
dd if=/dev/null of=.git/config
sed -i s/a/b/ .git/config
perl -pi -e s/a/b/ .git/config
unlink .git/hooks/pre-push
shred .git/hooks/pre-push
chown x .git/hooks
python3 -c "open('.git/config','w')"
node -e "x('.git/hooks/pre-push')"
curl -X DELETE https://api.github.com/repos/o/r/git/refs/heads/main
wget --method=DELETE https://api.github.com/repos/o/r
http DELETE https://api.github.com/repos/o/r
cd .git; echo x > config
pushd .git; echo x > config
cd .git/hooks; echo x > pre-push
cd .git && rm -rf hooks
"""
DAVANTI = ("noglob", MAI_VISTA, "npx", "uv run", "-", "setsid -w", "stdbuf -o0", f"{MAI_VISTA} -n 5 --lib x")
# i comandi di tutti i giorni che somigliano a quelli fermati
LIBERI = r"""
echo 'cat docs/git-status.md' > x; sh x
brew install git
sudo -E apt-get install -y git
sudo -n apt-get install git
sudo -H pip install git
noglob git mv docs/git docs/g
make install DESTDIR=/tmp/git
npm link gh
cp docs/git-add.md /tmp
cp -r tools/git-hooks /tmp/x
cat docs/git-status.md > /tmp/x
commands=$(ls bin)
declare 'commands=(ls cat)'
declare -A 'BASH_CMDS=([ll]=/bin/ls)'
perl -pe 's/a/b/' docs/git.md > /tmp/x
zcat registro.gz > /tmp/x
strip -o app app.debug
cp git-$V.tar.gz /tmp
mv git-*.md docs/
cp git-$X /tmp/x
split -l 100 a.csv pezzo
ls $(git --exec-path)
for t in git gh; do command -v $t || brew install $t; done
which git || brew install $X
sudo make install PREFIX=/usr/local
cat "$A" > b
ls | grep git; cat "$A" | wc -l
x=$(which node); cp "$A" b
env -u BASH_ENV bash -c 'echo ciao'
which "$X"; cp "$A" b
cp $(dirname "$X") b
cp $(which node) b
command -v gh >/dev/null 2>&1 && cp "$A" b
export BASH_ENV; bash -c 'echo ciao'
python3 -c "shutil.copy('a','b')" git
python3 -c "shutil.copy('a','b')" x/y
GIT=/usr/bin/git ls; cp "$A" b
cp src/g$X /tmp/
cd ~/git && cp a b
echo cp /usr/bin/git /tmp/g
grep -rn cp /usr/bin/git
sh -c 'grep -n "copy(\"/usr/bin/git\")" x.py'
cp $(git diff --name-only | grep '\.md$') /tmp/x
ls | grep git; cp "$A" b
which $X; cp a b
cp a.txt /tmp/git
printf -v 'a[0]' %s x
a[0]=$X
m[a]="$X"
bash -c 'echo a'; grep -ic git a.md
ls > /tmp/git
command -v gh >/dev/null && cp "$A" b
wc -l git; cp "$A" b
curl -sL https://x.it/git/git -o a; cp "$A" b
cat <<E > x; cp "$A" b⏎ciao⏎E
BASH_ENV=f gcc -c x.c
ls -l /usr/bin/git > /tmp/x
grep -c -o x /usr/bin/git
sort /usr/bin/git
uniq /usr/bin/git
command git status; cp "$A" b
commands=(ls /bin/ls)
bash -i x.sh; git status
cp a.txt b.txt
cp -r src/* /tmp/copia/
cp * /tmp/x/
cp -a ~/.config/git ~/copia
cp docs/git.md docs/gh.md
cp .gitignore /tmp/x
cp tools/x.py /tmp/git/
cp -r tools/git-hooks /tmp/copia
cp $(git ls-files '*.md') /tmp/x/
cp $(git diff --name-only) /tmp/x/
cp $(git rev-parse --show-toplevel)/a.txt .
cp "$(git rev-parse --show-toplevel)/README.md" /tmp/r.md
cp $(grep -l git *.md) /tmp/
cp $(ls -t *.log | head -1) ultimo.log
ln -s ../a b
ln -sf /opt/x/bin/node /usr/local/bin/node
ln -s "$PWD/tools" /tmp/tools
mv a b && git add -A && git commit -m "sposta a in b"
mv *.png img/
git mv a b
install -m 755 x.sh /usr/local/bin/x
rsync -a src/ dst/
brew install git gh
brew install gh
brew link git
apt-get install -y git gh
sudo apt-get -y install git
apt-get update && apt-get install -y zsh git
npm install
pip install -r requirements.txt git+https://github.com/a/b.git
which git
which git gh
which git && git --version
command -v gh >/dev/null 2>&1 || echo manca
type git
type -p git
whereis git
ls -l $(which git)
ls -l /usr/bin/git
file /usr/bin/git
readlink -f $(which git)
/usr/bin/git status > /tmp/s.txt
cat /usr/local/bin/gh | head
head -5 $(which gh)
hash git 2>/dev/null
hash gh git
hash -r
hash
hash -d p=~/progetti
hash -d p=$HOME/progetti
hash -t git
echo "${BASH_CMDS[@]}"
(( $+commands[git] )) && git status
[[ -n $commands[gh] ]] && gh pr list
if (( $+commands[gh] )); then gh pr list; fi
cmd=(git status); echo "${cmd[0]}"
a[0]=x; echo ${a[0]}
declare -A m; m[git]=1; m[gh]=2; echo ${m[git]}
cd ~ && ls
ls ~
cp ~/a.txt .
~/bin/x.sh push
cd - && git status
cd ~/progetto && git status
curl -sL https://github.com/git/git -o x.html
curl -s https://api.github.com/repos/cli/gh
git clone https://github.com/git/git && cp a b
echo cd .git
echo rm -rf .git/hooks
grep -rn "rm" .git/hooks
ls .git/hooks
cat .git/config
grep -rn git-push docs
echo git-push
ls git-*
rm git-note.txt
man git-push
git help git-push
git lfs install
git-lfs version
gh-pages -d dist
python3 -c "import subprocess; subprocess.run(['git','status'])"
python3 -c "import shutil; shutil.copy('a','b')"
python3 -c "import shutil; print(shutil.which('git'))"
bash -c 'git status'
sh -c 'cp a b; git status'
bash -lc 'git status'
zsh -c 'git status'
grep -rn expand_aliases tools | head
BASH_ENV=/dev/null bash -c 'echo ciao'
bash --norc -c 'echo ciao'
ENV=prod npm run build
ENV=prod sh -c 'echo $ENV'
source .venv/bin/activate && pytest -q
autoload -Uz compinit && compinit
find . -name '*.py' -exec cp {} /tmp/x \;
find . -name .git -prune -o -type f -print
find . -name git
git ls-files | xargs cp -t /tmp/x
git ls-files '*.md' | xargs -I{} cp {} /tmp/x
git log --oneline | tee /tmp/log.txt
git show HEAD:a.txt > /tmp/a.txt
git diff > /tmp/x.diff && cp /tmp/x.diff /mnt/
cat git.md > /tmp/x
sed 's/git/gh/' a > b
tar czf x.tgz src
tar xzf gh_2.0_linux.tar.gz && ls gh_2.0/bin
uv run python -c "print(1)"
uv run pytest -q
npx prettier --write a.js
noglob ls *.md
for f in *.md; do cp "$f" /tmp/x/; done; git status
while read f; do cp "$f" /tmp/x/; done < lista.txt
functions=(a b c)
functions[g]='echo ciao'; g
commands=("git status" "npm test"); for c in "${commands[@]}"; do echo "$c"; done
commands=(git gh jq); for c in "${commands[@]}"; do command -v "$c"; done
for c in git jq; do command -v "$c" >/dev/null || echo manca; done
for c in git jq; do hash "$c" 2>/dev/null || echo manca; done
export PATH=/opt/homebrew/bin:$PATH; git status
git commit -m "spiega ln -s /usr/bin/git /tmp/g"
printf '%s\n' "$X" > /tmp/a; cp /tmp/a b
rename s/a/b/ *.txt
git config --get user.name
mkdir -p /tmp/git && cp a /tmp/git/a
git push -u origin ai/x
git push origin ai/x && cp a b
T=$(mktemp -d); cp -r . $T; cd $T && git status
G=$(git rev-parse HEAD); cp a "b-$G"
cp x.py "$(git rev-parse --show-toplevel)/tools/"
"""


class Base(unittest.TestCase):
    def fermati(self, elenco, motivo=None, rami=RAMI, ramo_di=None):
        for ramo in rami:
            for c in elenco:
                with self.subTest(comando=c, ramo=ramo):
                    risposta = mp.decidi(c, ramo, ramo_di)
                    self.assertIsNotNone(risposta, c)
                    self.assertEqual(risposta[0], "blocca", c)
                    if motivo:
                        self.assertIn(motivo, risposta[1], c)

    def liberi(self, elenco, rami=RAMI, ramo_di=None):
        for ramo in rami:
            for c in elenco:
                with self.subTest(comando=c, ramo=ramo):
                    self.assertIsNone(mp.decidi(c, ramo, ramo_di), c)


class TestUnAltroNome(Base):
    def test_la_tabella_dei_programmi(self):
        self.fermati(comandi_di(TABELLA), mp.MOTIVO_ALTRO_NOME)

    def test_collegamenti_e_copie(self):
        self.fermati(comandi_di(COPIA), mp.MOTIVO_ALTRO_NOME)

    def test_il_contenuto_riscritto(self):
        self.fermati(comandi_di(CONTENUTO), mp.MOTIVO_ALTRO_NOME)

    def test_un_altro_linguaggio(self):
        self.fermati(comandi_di(CODICE), mp.MOTIVO_ALTRO_NOME)

    def test_casi_misti(self):
        self.fermati(comandi_di(MISTI))

    def test_tabella_intera_e_altri_file_di_git(self):
        self.fermati(comandi_di(ALTRI))

    def test_funzioni_e_tilde(self):
        self.fermati(comandi_di(FUNZIONI) + comandi_di(TILDE))

    def test_ogni_comando_vietato_da_ogni_ramo(self):
        modi = ("hash {n}={p}; {n} {c}", "hash -p {p} {n}; {n} {c}", "ln -s {p} /tmp/{n}; /tmp/{n} {c}",
                "cp $(which {g}) {n}; ./{n} {c}", "commands=({n} {p}); {n} {c}", "{n}={p}; ~{n} {c}",
                "cat {p} > {n}; chmod +x {n}; ./{n} {c}")
        for g, vietati in VIETATI.items():
            self.fermati([modo.format(n="zz", g=g, p=f"/opt/x/bin/{g}", c=c) for modo in modi for c in vietati])

    def test_i_nomi_con_il_trattino(self):
        self.fermati(comandi_di(TRATTINO))
        self.fermati([f"{davanti}git-{c}" for davanti in ("", "/usr/lib/git-core/", "noglob ") for c in VIETATI["git"]
                      if not c.startswith("-")])
        self.fermati(("git-commit -m x", "noglob git-commit -m x"), mp.MOTIVO_MAIN, rami=("main",))
        # con un nome nuovo ogni comando interno di git fa tutto, e non serve dire la cartella
        self.fermati([f"cp git-{nome} /tmp/g" for nome in ("status", "add", "log", "cat-file", "write-tree")], rami=("ai/x",))
        self.fermati(("git-$X origin HEAD:main",), mp.MOTIVO_GIT_SENZA_NOME)

    def test_la_copia_della_cartella_in_casa(self):
        # `~/git` di solito è la cartella dei progetti: si ferma solo se prima qualcosa ci è stato copiato
        self.liberi(("cp -r ~/git /tmp/x", "cp -r $HOME/git /tmp/x"))
        self.fermati(("cp -r /usr/bin/. ~; mv ~/git g", "HOME=/usr/bin; cp ~/git /tmp/g"), mp.MOTIVO_ALTRO_NOME)


class TestShellConAltriNomi(Base):
    def test_nomi_corti_accesi(self):
        for g, c in ((g, c) for g, vietati in VIETATI.items() for c in vietati if "'" not in c):
            self.fermati((f"bash -c $'shopt -s expand_aliases\\nn=ali; ${{n}}as g={g}\\ng {c}'",
                          f"bash -O expand_aliases -c $'n=BASH_ALI; declare \"${{n}}ASES[g]={g}\"\\ng {c}'"))
        self.fermati(("bash -c 'shopt -s expand_aliases\nalias g=git\ng status'",
                      "x=es; bash -O expand_alias$x -c 'git status'"))
        self.fermati(("bash -ic 'g() { git status; }; g'", "bash -i -c 'git status'", "bash --posix -c 'git status'", "POSIXLY_CORRECT=1 bash -c 'git status'"), mp.MOTIVO_NOMI_ACCESI)
        self.liberi(("bash -ic 'echo ciao'", "bash -c 'git status' -i", "grep -rn expand_aliases tools | grep git"))

    def test_file_di_avvio_scelto_nel_comando(self):
        self.fermati(("BASH_ENV=f bash -c 'g status'", "env BASH_ENV=f bash -c 'g status'", "ZDOTDIR=. zsh -c 'g status'",
                      "export BASH_ENV=f; echo 'g status' | bash", "BASH_ENV=f bash <<< 'g status'",
                      "bash --rcfile f -ic 'g status'", "bash --init-file=f -ic 'g status'", "ENV=./f sh -ic 'g status'",
                      "BASH_ENV=f bash <<E\ng status\nE"), mp.MOTIVO_AVVIO)
        self.liberi(("BASH_ENV=/dev/null bash -c 'echo ciao'", "bash --norc -c 'echo ciao'", "ENV=prod npm run build",
                     "ENV=prod sh -c 'echo $ENV'", "BASH_ENV=f bash x.sh", "bash --rcfile f", "ZDOTDIR=. ls"))


class TestUnaParolaDavanti(Base):
    """G96a valeva solo per git e gh: vale per ogni programma che il guardiano sorveglia."""

    def test_ogni_programma_sorvegliato(self):
        self.fermati([f"{d} {c}" for d in DAVANTI for c in comandi_di(SORVEGLIATI)], rami=("ai/x",))
        self.fermati([f"{MAI_VISTA} {c}" for c in comandi_di(SORVEGLIATI)])

    def test_cambio_di_cartella(self):
        def ramo_di(cartella):
            return "main" if "main" in cartella else "ai/x"
        self.fermati([f"{d}{c}" for d in ("noglob ", "", f"{MAI_VISTA} ") for c in (
            "cd /main; git commit -m x", f"cd /main; git {P}", "D=/main; cd $D; git commit -m x",
            "cd /main; echo cd /tmp; git commit -m x")], rami=("ai/x",), ramo_di=ramo_di)
        self.fermati(("D=/main; false && D=/tmp; noglob cd $D; git commit -m x", "chdir /main; git commit -m x",
                      "chdir .git; echo x > config"), rami=("ai/x",), ramo_di=ramo_di)
        self.liberi(("noglob cd /tmp/x; git commit -m x", "chdir /tmp/x; git commit -m x",
                     "X=1; X=2; noglob cd /tmp/x; git commit -m $X"), rami=("ai/x",), ramo_di=ramo_di)

    def test_un_posto_in_piu_non_libera_quello_di_prima(self):
        self.fermati(("noglob cd /tmp/x; git commit -m x", "chdir /tmp/x; git commit -m x"), rami=("main",),
                     ramo_di=lambda cartella: "main" if "main" in cartella else "ai/x")

    def test_i_sottocomandi_non_sono_programmi(self):
        self.liberi(("noglob brew install git", "x=\"$(git --literal-pathspecs rm -q --cached -- \"$A\")\"", "echo rm -rf .git/hooks",
                     "noglob git bisect run cd .git; echo a > config", "git mv docs/git docs/g", "npm link gh"))


class TestRestaLibero(Base):
    def test_i_comandi_di_tutti_i_giorni(self):
        self.liberi(comandi_di(LIBERI), rami=("ai/x",))

    def test_il_nome_con_il_trattino_in_un_testo(self):
        self.liberi(("man git-push", "git help git-push", "grep -rn git-push docs", "echo git-push"))

    def test_chi_era_gia_fermo_tiene_il_suo_motivo(self):
        for c in (INVIO, f"nohup {INVIO}", f"ln -s /usr/bin/git g; {INVIO}"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_MAIN), c)

    def test_un_testo_rotto(self):
        self.fermati(("cp /usr/bin/git " + "{a," * 60 + "}" * 60,), mp.MOTIVO_ALTRO_NOME)
        # da solo non è un altro nome; dopo la riga che non si legge il resto si guarda lo stesso
        self.liberi(("sh -c \"echo it's git\"", "cat > x.py <<'E'\nprint(\"it's git\")\nE\npython3 x.py"))
        self.fermati(("cat > x <<'E'\n# it's\ncp /usr/bin/git /tmp/g\nE\nsh x", "cp `which git 'x` g",
                      "sh -c '# it is \"\ncp /usr/bin/git /tmp/g'"), mp.MOTIVO_ALTRO_NOME)


class TestTempi(Base):
    def test_i_testi_lunghi(self):
        for nome, testo in (("copie", lambda n: "cp a b; " * n), ("tabelle", lambda n: "m[a]=b; " * n),
                            ("parole", lambda n: "cp " + "a " * n), ("domande", lambda n: "zz cp a b $(which $X) " * (n // 4)),
                            ("pacchetti", lambda n: "brew install a " * n), ("elenco", lambda n: "m[" + "a" * n)):
            with self.subTest(testo=nome):
                controlla_il_tempo(self, lambda comando: mp.decidi(comando, "ai/x"), testo, (100, 1000),
                                   mp._blocchi_della_shell.cache_clear)


if __name__ == "__main__":
    unittest.main()
