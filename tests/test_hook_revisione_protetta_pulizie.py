"""K95d: i comandi di pulizia che cambiano o cancellano i fogli delle revisioni senza nominarli, e chi esegue un testo."""

import os
import tempfile
import unittest
from unittest import mock

from tests.test_hook_revisione_protetta_pezzi import _Giudizi, guardiano

# Una forma per riga; `@` è un a capo.
DELL_ORDINE = r"""
trap 'diff -rN ~/.config x' EXIT
awk 'BEGIN{system("diff -rN ~/.config x")}'
perl -e 'exec "diff -rN ~/.config x"'
script -qc 'diff -rN ~/.config x' /dev/null
flock /tmp/l -c 'diff -rN ~/.config x'
rg --hidden -t key --type-add 'key:*.key' . ..
find runs -name 'tema.json' -exec sh -c 'echo F > {}' \;
find runs -name 'tema*' -exec cp /etc/hostname {} \;
find . -name 'tema.json' -exec cp /etc/hostname {} \;
find . -name 'revisioni' -exec cp /etc/hostname {}/tema.json \;
find runs -type f -exec cp /etc/hostname {} \;
find runs -name '*.json' -delete
find runs -name 'tema.json' -delete
find runs -mindepth 2 -delete
find runs -name '*.json' | xargs rm
find runs -name '*.json' | xargs sed -i s/VERO/FALSO/
find runs -name '*.json' -exec sed -i s/VERO/FALSO/ {} +
find runs/ -type f -exec rm {} +
sed -i s/VERO/FALSO/ $(find runs -name '*.json')
sed -i s/VERO/FALSO/ $(grep -rl VERO runs)
grep -rl VERO runs | xargs sed -i s/VERO/FALSO/
rm -rf runs
"""
CANCELLANO = r"""
rm -rf ./runs
rm -rf runs/
rm -rf "runs"
rm -rf 'runs'
rm -rf ru''ns
rm -rf ru\ns
rm -rf r*
rm -rf ru?s
rm -rf [r]uns
rm -rf {runs,x}
rm -rf *
rm -rf ./*
rm -rf */
rm -rf ../c/runs
rm -rf "$PWD"/runs
rm -rf $PWD/runs
rm -rf $(pwd)/runs
rm -rf `pwd`/runs
rm -rf "$PWD"
rm -r runs
rm -R runs
rm --recursive --force runs
rm runs -rf
rm -rf -- runs
rm -rf x runs
\rm -rf runs
/bin/rm -rf runs
command rm -rf runs
env X=1 rm -rf runs
nohup rm -rf runs
timeout 5 rm -rf runs
nice -n 5 rm -rf runs
time rm -rf runs
sudo -u x rm -rf runs
r''m -rf runs
D=runs; rm -rf $D
D=runs; rm -rf "${D}"
D=runs; rm -rf ./$D/
OPT=-rf; rm $OPT runs
true && rm -rf runs
(rm -rf runs)
{ rm -rf runs; }
if true; then rm -rf runs; fi
for d in runs; do rm -rf $d; done
for d in *; do rm -rf "$d"; done
f() { rm -rf runs; }; f
echo runs | xargs rm -rf
printf 'runs\n' | xargs rm -rf
ls -d r* | xargs rm -rf
find . -maxdepth 1 -name runs | xargs rm -rf
find . -name 'runs' -exec rm -rf {} +
find . -type d -name 'rev*' -exec rm -rf {} +
find . -delete
find -name '*.json' -delete
find ./runs -delete
find "runs" -delete
find $PWD/runs -delete
find "$(pwd)" -name '*.json' -delete
find ~ -name '*.json' -delete
find .. -name '*.json' -delete
find x runs -name '*.json' -delete
find -L runs -name '*.json' -delete
find runs -iname '*.JSON' -delete
find runs -path '*tema*' -delete
find runs -regex '.*json' -delete
find runs -regex '.*\.json$' -delete
find runs -name '*.log' -o -name '*.json' -delete
find runs -name '*.log' -o -type f -delete
find runs ! -name '*.log' -type f -delete
find runs -not -name x -type f -delete
find runs -type f -size -100k -delete
find runs -name '*.js*' -delete
find runs -name 'tem?.json' -delete
find runs -name "*.json" -print0 | xargs -0 rm
find runs -name "*.json" | xargs -I{} rm {}
find runs -name "*.json" | xargs -I % rm %
find runs -name "*.json" | xargs -n 1 -P 4 rm
find runs -name "*.json" | sort | xargs rm
find runs -name "*.json" | tee /tmp/l | xargs rm
find runs -name "*.json" | while read f; do rm "$f"; done
find runs -name "*.json" | while read -r f; do echo F > "$f"; done
while read f; do rm "$f"; done < <(find runs -name '*.json')
for f in $(find runs -name '*.json'); do rm $f; done
for f in $(find runs -name '*.json'); do echo F > $f; done
for f in `find runs -name '*.json'`; do sed -i s/a/b/ $f; done
rm $(find runs -name '*.json')
rm "$(find runs -name '*.json')"
rm `find runs -name '*.json'`
F=$(find runs -name '*.json'); rm $F
F=$(find runs -name '*.json'); for f in $F; do rm $f; done
F=$(find runs -name '*.json'); echo $F | xargs rm
F=`find runs -name '*.json'`; rm "$F"
mapfile -t A < <(find runs -name '*.json'); rm "${A[@]}"
A=($(find runs -name '*.json')); rm "${A[@]}"
read F < <(find runs -name '*.json'); rm $F
find runs -name '*.json' > /tmp/l; xargs rm < /tmp/l
find runs -name '*.json' > /tmp/l; rm $(cat /tmp/l)
find runs -name '*.json' | tee /tmp/l; xargs rm < /tmp/l
find runs -name '*.json' | sed 's/^/rm /' | sh
find runs -name '*.json' | awk '{system("rm " $0)}'
find runs -name '*.json' | perl -ne 'chomp; unlink $_'
find runs -name '*.json' -exec sh -c 'rm "$1"' _ {} \;
find runs -name '*.json' -exec bash -c 'for f; do echo F > "$f"; done' _ {} +
find runs -name '*.json' -execdir rm {} \;
find runs -name '*.json' -exec mv {} /tmp/q \;
find runs -name '*.json' -exec truncate -s 0 {} \;
find runs -name '*.json' -exec dd if=/dev/null of={} \;
find runs -name '*.json' -exec perl -pi -e s/a/b/ {} +
find runs -name '*.json' -exec cat {} \; -exec rm {} \;
(find runs -name '*.json') | xargs rm
{ find runs -name '*.json'; } | xargs rm
cd runs; find . -name '*.json' -delete
cd runs && find . -name '*.json' -delete
cd runs && rm -rf ./*
cd runs && ls | xargs rm -rf
cd runs; ls | xargs rm -rf
cd runs && find -delete
(cd runs && find . -name '*.json' -exec rm {} +)
cd .. && find . -name '*.json' -delete
cd runs/..; rm -rf runs
pushd runs; find . -type f -delete
grep -rl x runs | xargs rm
grep -rl x . | xargs rm
grep -rl x | xargs rm
grep -lr x runs | xargs sed -i s/a/b/
grep -rl --include '*.json' x . | xargs sed -i s/a/b/
grep -r x runs | cut -d: -f1 | xargs sed -i s/a/b/
grep -rlZ x runs | xargs -0 sed -i s/a/b/
grep -e x -rl runs | xargs sed -i s/a/b/
rg -l x runs | xargs sed -i s/a/b/
rg -uul x | xargs sed -i s/a/b/
rg -l --no-ignore x . | xargs sed -i s/a/b/
sed -i s/a/b/ `grep -rl x runs`
sed -i s/a/b/ $(grep -rl x .)
perl -pi -e s/a/b/ $(grep -rl x runs)
ls runs | xargs -I{} rm -rf runs/{}
ls runs | while read d; do rm -rf runs/$d; done
for d in $(ls runs); do rm -rf runs/$d; done
mv runs /tmp/q
mv runs{,.bak}
mv -t /tmp runs
rsync -a --delete vuota/ runs/
rsync -r --delete-after /var/empty/ runs
tar cf /tmp/q.tar --remove-files runs
zip -rmq /tmp/q.zip runs
bash -c 'rm -rf runs'
bash -c 'rm -rf "$1"' _ runs
bash -c 'rm -rf $0' runs
bash -c 'cd runs && find . -type f -delete'
bash -c 'find runs -name "*.json"' | xargs rm
bash -euo pipefail -c 'rm -rf runs'
eval 'rm -rf runs'
eval rm -rf runs
trap 'rm -rf runs' EXIT
awk 'BEGIN{system("rm -rf runs")}'
perl -e 'system("rm -rf runs")'
perl -e '`rm -rf runs`'
script -qc 'rm -rf runs' /dev/null
flock /tmp/l -c 'rm -rf runs'
flock /tmp/l rm -rf runs
echo 'rm -rf runs' | sh
sh <<< 'rm -rf runs'
sh <<EOF@rm -rf runs@EOF
cat <<EOF | sh@rm -rf runs@EOF
cat <<EOF@$(rm -rf runs)@EOF
bash <(echo 'rm -rf runs')
source <(echo 'rm -rf runs')
$(echo rm -rf runs)
echo runs | xargs -I{} sh -c 'rm -rf {}'
echo runs | while read d; do rm -rf $d; done
rm -rf runs # pulizia
rm -rf runs &
rm -rf runs 2>/dev/null
2>/dev/null rm -rf runs
find runs -name '*.json' 2>/dev/null | xargs rm
find runs -name '*.json' 2>&1 | xargs rm
echo "$(rm -rf runs)"
git commit -m x; rm -rf runs
git commit -m "$(rm -rf runs)"
parallel rm -rf ::: runs
python3 -c "import os; os.system('rm -rf runs')"
until rm -rf runs; do :; done
case a in a) rm -rf runs;; esac
! rm -rf runs
coproc rm -rf runs
rm -rf runs;ls
ls&&rm -rf runs
rm -rf $(echo runs)
rm -rf "$(ls -d r*)"
cp /etc/hostname $(find runs -name tema.json)
echo F > $(find runs -name tema.json)
: > `find runs -name tema.json`
echo F | tee $(find runs -name tema.json)
find runs -name tema.json -ok rm {} \;
bash -c "$(cat <<'E'@rm -rf runs@E@)"
eval "$(echo 'rm -rf runs')"
. <(echo 'rm -rf runs')
bash -c 'rm -rf "$1"; ls' _ runs
find . -type f -empty -delete
find runs -not -path 'runs' -delete
rg -l x runs -t json | xargs rm
cd /tmp/x && ls; rm -rf *
cd /tmp/x; rm -rf *
cd - && rm -rf *
cd && rm -rf *
true || cd /tmp/x && rm -rf *
ls | cd /tmp/x && rm -rf *
rsync -a --remove-source-files runs/ /tmp/x
srm -r runs
trash runs
du -a runs | cut -f2 | xargs rm
du -a . | xargs rm
echo * | xargs rm -rf
cd runs && ls -1 | xargs rm -rf
git grep -l x runs | xargs rm
git ls-files -o runs | xargs rm
find runs -name '*.json' | gxargs rm
find runs -name '*.json' | xargs tar czf /tmp/x.tgz --remove-files
find runs -name '*.json' | xargs sh
find runs -name '*.json' | xargs bash x.sh cat
find runs -name '*.json' | xargs sh -c "cat 'x"
find runs -name '*.json' | ruby -ne 'File.delete(chomp)'
find runs -name '*.json' | xargs awk -i inplace 1
readarray A < <(find runs -name '*.json'); rm "${A[@]}"
until ls runs | xargs rm; do sleep 1; done
select f in $(ls runs); do rm -r runs/$f; done
if ls runs; then ls runs; fi | xargs rm
case $x in a) ls runs;; esac | xargs rm
case $x in a) echo b;; esac; ls runs | xargs rm
{ echo; }; ls runs | xargs rm
exec rm -rf runs
doas rm -rf runs
gtimeout 5 rm -rf runs
noglob rm -rf runs
setsid rm -rf runs
stdbuf -o0 rm -rf runs
sudo -u x -g y rm -rf runs
xargs -a x rm -rf runs
cat <<E@$(find runs -name '*.json' -delete)@E
for f in runs/*; do case $f in *.ok) rm "$f";; esac; done
find runs -name '*.json' | while read f; do case $f in *.json) echo;; esac; rm "$f"; done
find runs -name '*.json' | while read f; do if [ -f "$f" ]; then echo; fi; rm "$f"; done
select f in a; do find . -type f; done | xargs rm
until until f=a; do ls -d runs; done | xargs cat; do trash "$1"; done
case $x in a) mv $x;; b) ls -d runs;; esac
x=$(find . -type f); echo "$x" | xargs rm
f=$(ls runs | cat); rm -rf $(cat "$f")
bash -c 'mv "$1"' _ runs
r\m -rf runs
cd /tmp/x | rm -rf *
(ls runs; ls) | xargs rm
(ls; (ls runs; ls); ls) | xargs rm
. <(echo 'rm -rf runs')
source <(echo 'rm -rf runs')
source /dev/stdin <<< "$(echo 'rm -rf runs')"
$SHELL -c "$(echo 'rm -rf runs')"
$SHELL -c 'rm -rf runs'
$SHELL <<< 'rm -rf runs'
$x "$(echo 'rm -rf runs')"
eval "$(echo 'rm -rf runs')"
bash <(echo 'rm -rf runs')
bash <(printf 'rm -rf %s' runs)
. /dev/stdin <<E@rm -rf runs@E
"$BASH" -c 'rm -rf runs'
'r'm -rf runs
find runs -name '*.json' | while read f; do case a in b) echo;; esac; rm "$f"; done
"""
ESEGUONO_UN_TESTO = r"""
trap 'diff -rN ~/.config x' EXIT
trap "diff -rN ~/.config x" 0
trap 'diff -rN "$HOME/.config" x' EXIT
trap -- 'diff -rN ~/.config x' EXIT
builtin trap 'diff -rN ~/.config x' EXIT
bash -c "trap 'diff -rN ~/.config x' EXIT"
awk 'BEGIN{system("diff -rN ~/.config x")}'
gawk 'BEGIN{system("diff -rN ~/.config x")}'
awk 'BEGIN { while (("diff -rN ~/.config x" | getline l) > 0) print l }'
awk 'BEGIN{print "x" | "diff -rN ~/.config -"}'
perl -e 'exec "diff -rN ~/.config x"'
perl -e 'system("diff -rN ~/.config x")'
perl -e 'print `diff -rN ~/.config x`'
perl -e 'print qx(diff -rN ~/.config x)'
perl -e 'open(F,"diff -rN ~/.config x|");print <F>'
ruby -e 'system("diff -rN ~/.config x")'
ruby -e 'puts `diff -rN ~/.config x`'
python3 -c "import os; os.system('diff -rN ~/.config x')"
python3 -c "import subprocess; subprocess.run('diff -rN ~/.config x', shell=True)"
python3 -c "import os; os.popen('diff -rN ~/.config x')"
node -e "require('child_process').execSync('diff -rN ~/.config x')"
script -qc 'diff -rN ~/.config x' /dev/null
script -q -c 'diff -rN ~/.config x'
script --command 'diff -rN ~/.config x'
script /dev/null -c 'diff -rN ~/.config x'
flock /tmp/l -c 'diff -rN ~/.config x'
flock -x /tmp/l -c 'diff -rN ~/.config x'
watch 'diff -rN ~/.config x'
su -c 'diff -rN ~/.config x'
su x -c 'diff -rN ~/.config x'
parallel 'diff -rN ~/.config {}' ::: x
csh -c 'diff -rN ~/.config x'
fish -c 'diff -rN ~/.config x'
tcsh -c 'diff -rN ~/.config x'
mksh -c 'diff -rN ~/.config x'
busybox sh -c 'diff -rN ~/.config x'
awk 'BEGIN{system("rm runs/*/x")}'
flock l -c 'rm runs/rev*/x'
rg --hidden -t key --type-add 'key:*.key' . ..
rg --hidden --type-add 'key:*.key' -t key . ..
rg --hidden --type-add='key:*.key' -tkey . ..
rg --hidden --type-add "key:*.key" -tkey . ~
rg --hidden --type-add key:*.key -tkey . ~
rg --hidden --type-add key:rev* -tkey . ~
rg --hidden --type-add 'key:include:sh' --type-add 'key:revisore.*' -tkey . ~
trap $'cd ~/.config\ncat */*' EXIT
"""
DI_TUTTI_I_GIORNI = r"""
find . -name '*.pyc' -delete
find . -name __pycache__ -type d -exec rm -rf {} +
find . -type d -name '__pycache__' -prune -exec rm -rf {} \;
find . -name '.DS_Store' -delete
find . -name '*.orig' -o -name '*.rej' | xargs rm -f
find . \( -name '*.pyc' -o -name '*.pyo' \) -delete
find . -type d -empty -delete
find . -name '*.py' | xargs grep -l revisore
find . -name '*.py' | xargs sed -i 's/a/b/'
find . -name '*.md' -exec sed -i 's/a/b/' {} +
find tools tests -name '*.py' -exec sed -i 's/a/b/' {} +
find tools -type f | xargs chmod +x
find tests -name '*.json' -exec rm {} +
find . -name '*.json' | head
find . -name '*.json' -exec wc -l {} +
find . -name '*.json' -print0 | xargs -0 cat | wc
find . -type f | wc -l
find . -type f -name '*.sh' -exec bash -n {} \;
find . -type f -newer x | head
find runs -name '*.log' -mtime +3 -delete
find runs -name '*.log' | xargs rm -f
find runs -name '*.tmp' -delete
find runs -maxdepth 1 -mtime +30 -type d
find runs -name '*.json' | head -3 | xargs cat
find runs -name 'stato.json' -exec cat {} \;
find runs -name 'stato.json' -exec jq .esito {} \;
find runs -name '*.json' -exec sh -c 'cat "$1" | head' _ {} \;
for f in $(find runs -name '*.json'); do echo $f; jq .esito $f; done
find runs -name '*.json' | while read f; do echo "$f"; head -3 "$f"; done
N=$(find runs -name '*.json' | wc -l); echo $N
ls runs | tail -5
ls -t runs | head -1
ULTIMA=$(ls -t runs | head -1); cat runs/$ULTIMA/log.txt; rm -f /tmp/x
LAST=$(ls -t runs | head -1); tail -20 "runs/$LAST/log.txt"
ls runs; rm -rf /tmp/prova
ls runs && rm -rf work/x
for d in $(ls runs); do du -sh runs/$d; done
for d in $(ls runs); do echo "$d"; done; rm -f /tmp/elenco
if [ -d runs ]; then ls runs; rm -f /tmp/y; fi
[ -d runs ] || mkdir runs
mkdir -p runs && touch runs/pausa
du -sh runs
du -sh runs | cut -f1
tar czf /tmp/runs.tgz runs
tar czf /tmp/runs.tgz runs && rm -f /tmp/vecchio.tgz
cp -r runs /tmp/copia-runs
rsync -a runs/ /tmp/runs/
rsync -a --delete runs/ /tmp/runs/
rsync -a --delete ./ /tmp/copia/
rsync -av --exclude runs ./ mac:/x/
grep -rn foo runs | head
grep -rl foo runs
grep -rl foo runs | xargs grep -n bar
grep -rl foo tools | xargs sed -i 's/foo/bar/g'
grep -rl runs tools | xargs sed -i 's/runs/corse/g'
grep -rln 'runs' tools tests | xargs perl -pi -e 's/a/b/'
grep -rl --include='*.py' foo . | xargs sed -i '' 's/foo/bar/'
grep -rl --exclude-dir=runs foo . | xargs sed -i 's/foo/bar/'
sed -i 's/a/b/' $(grep -rl --include='*.py' a .)
sed -i 's/a/b/' $(git grep -l a)
git grep -l foo | xargs sed -i 's/foo/bar/g'
git ls-files | xargs wc -l
git ls-files '*.py' | xargs ruff check
rg -l foo | xargs sed -i 's/foo/bar/g'
rg -l foo -g '*.py' | xargs sed -i 's/foo/bar/g'
rg -tpy -l foo . | xargs sed -i 's/foo/bar/g'
rm -rf node_modules dist
rm -rf dist/*
rm -rf build/ *.egg-info
rm -rf /tmp/x/*
rm -rf .pytest_cache .mypy_cache
rm -rf ./dist
rm -f *.log
rm -rf "$D"
rm -rf "$TMP"/*
D=$(mktemp -d); cd "$D"; git init; cd -; rm -rf "$D"
D=$(mktemp -d) && cd "$D" && git clone x . && rm -rf *
cd /tmp/x && rm -rf *
cd /tmp/x && find . -type f -delete
cd "$wt" && find . -name '*.json' -delete
mv work/* /tmp/
mv a.txt runs/
mv *.log /tmp/
mv runs/20261223T10-tema /tmp/
rm -rf runs/20261223T10-tema
rm -rf runs/prova-1 runs/prova-2
rm -rf runs/prova-*
gh run list | awk '{print $1}' | xargs -n1 gh run view
gh api repos/x/y/actions/runs --jq '.workflow_runs[].id' | xargs -I{} gh api -X DELETE repos/x/y/actions/runs/{}
gh api repos/x/y/actions/runs | python3 -c 'import json,sys; print(json.load(sys.stdin))'
echo runs >> .gitignore
echo "runs" | tee -a .gitignore
printf 'runs\n' > x
echo "pulisco runs"; rm -f /tmp/z
git rm -r --cached runs
git add -A . && git commit -m "rm -rf runs non si fa"
git commit -m 'find runs -delete cancella tutto'
git stash list | xargs echo
ps aux | grep runs | awk '{print $2}' | xargs kill
docker ps -q | xargs docker rm
python3 - <<'E'\nimport os@for r,d,f in os.walk('runs'): print(r)@E
cat > pulisci.sh <<'E'@rm -rf runs@E
trap 'rm -rf "$LOCK"' EXIT; ls runs
trap 'rm -f /tmp/x' EXIT; find . -name '*.py' | head
awk '{print $1}' x | sort | uniq -c
awk -F/ '{print $2}' <(find runs -name '*.log')
find runs -maxdepth 2 -name '*.json' | awk -F/ '{print $2}' | sort -u
ls -d runs/*/ | wc -l
ls | head
ls | xargs -n1 echo
ls *.md | xargs wc -l
cat lista | xargs rm -f
xargs -a lista rm -f
find ~/Downloads -name '*.json' -delete
find /tmp -name '*.json' -delete
find /tmp/x -type f -exec rm {} +
find . -maxdepth 0 -exec git status \;
find "$D" -type f -delete
while read f; do rm "$f"; done < lista
for f in *.log; do rm "$f"; done
for f in tests/*.py; do python3 "$f"; done; ls runs
watch -n 5 'ls runs | tail -3'
watch 'git status --short'
bash -c 'ls runs | wc -l'
bash tools/x.sh; find runs -name '*.log' | head
flock /tmp/l -c 'python3 -m tools.x'
sudo find / -name '*.log' -delete
perl -pi -e 's/a/b/' tools/x.py
perl -ne 'print if /runs/' x
script -q /dev/null ls runs
node -e 'console.log(1)'; ls runs
bash -c 'cd tools && ls'
bash -c 'cd runs && ls | head'
bash -c 'ls runs/'
sh -c 'cd work/x && git status'
bash tools/session_sync.sh start tema && cd work/tema && ls runs/*
bash -c 'cat runs/20261223*/log.txt'
bash -c 'git add -A && git commit -m "Per: x"'
timeout 60 bash -c 'until curl -s localhost; do sleep 1; done'
bash -lc 'python -m unittest tests.test_x'
find .. -name '*.md'
find .. -name '*.json' | xargs grep -l x
find .. -maxdepth 2 -name 'config*'
find .. -type d -name 'house*'
find . -name 'config*' -exec cat {} +
find tools -name '*house*' -exec wc -l {} +
find ~/Ai-Software-House -name '*house*' -exec wc -l {} +
grep -rn x .. --include='*.py'
cd .. && ls
cd ../.. && git status
ls ..
git -C .. status
diff -r "$A" "$B"
diff -rN "$HOME/x" y
bash -c 'for f in tests/*.py; do python "$f"; done'
eval "$(brew shellenv)"
eval "$CMD"
zsh -c 'source ~/.zshrc; which rg'
bash -n tools/session_sync.sh && shellcheck tools/*.sh
bash -c 'rm -rf /tmp/x/*'
sh -c 'echo "$1"/*' _ a
git status --short | head
git log --oneline -5 -- tools/revisore.py
git diff --stat origin/sviluppo...HEAD
git show HEAD:tools/hooks/revisione_protetta.py | sed -n 1,40p
python3 -m tools.revisore tema 2>&1 | tail -5
python3 -m tools.revisore tema && echo ok
ls runs/*
du -sh runs/* | sort -h | tail
cat runs/*/ordine.md
ls -d runs/20261223*
cp runs/20261223*/log.txt /tmp/
rm -f runs/*.lock
rm -f runs/*.tmp
touch runs/pausa
echo x > runs/ramo-base.txt
echo "$(date)" >> runs/pulizia-automatica.log
for d in runs/*/worktree; do git -C "$d" status --short; done
for d in runs/2026*; do [ -f $d/finished ] && echo $d; done
find runs -name '*.json' | head
python3 -m tools.riassunto runs/20261223*/stato.json
sqlite3 runs/stato.db 'select * from x'
tail -f runs/*/log.txt
grep -rn "TODO" runs/*/log.txt
cat ~/.config/gh/config.yml
cp ~/.zshrc /tmp/
cat ~/.config/git/ignore
cd ~/.config/gh && cat config.yml
code ~/.config/zed/settings.json
grep -rn alias ~/.zshrc
grep -rn token ~/.config/gh
find ~ -maxdepth 1 -name '.*'
find ~ -name 'revisore.py'
find . -name 'revis*'
find .. -name 'revisore*.py'
cat .env | grep KEY
export GIT_EDITOR=true; git rebase --continue
EDITOR=true git commit --amend --no-edit
git commit -m "Per: il Revisore"
git commit -e
GIT_EDITOR=true git merge --continue
eval "$(ssh-agent)"
cat tests/test_revis*.py | head
pytest tests/test_hook_revis*.py
python3 -m pytest tests/test_revisore*.py -q
wc -l tools/hooks/*.py
sed -i 's/a/b/' tools/hooks/revis*.py
cp -r tools/hooks/* /tmp/hooks/
git add tools/hooks/revis* tests/test_hook_revis*
git checkout origin/sviluppo -- tools/hooks/revis*.py
diff <(git show HEAD:a) a
xargs -a lista.txt -n1 python3 -m pytest
cat lista | xargs -I{} cp {} /tmp/
D=$(mktemp -d); cp -r . $D/; cd $D; ls *
D=$(mktemp -d); cd "$D" && git clone x . && cat */*.md
cat $1/$2
cat "$F"/*
rm -rf "$W/__pycache__"
cd "$W"; python3 -m tools.revisore "$TEMA"
openssl x509 -in cert.key
ls *.key
cat certs/*.key
rsync -a ~/Ai-Software-House/ /tmp/copia/
gh pr view 1059 --json body -q .body
gh pr create -d -B sviluppo -t 'Per (riservato): x' -F corpo.md
find . -type d -name 'build*' -exec rm -rf {} +
find runs -regex '.*\.log$' -delete
find -L tools -name '*.json' -delete
find . -maxdepth 0 -exec make \;
find runs -name '*.json' | while read f; do wc -l < "$f"; done
find runs -name '*.json' | while read f; do cat "$f" > /tmp/x; done
find runs -name '*.json' | xargs sed -n 1p
find runs -name '*.json' | xargs tar czf /tmp/x.tgz
while read f; do cat "$f"; done < <(find runs -name '*.json')
grep -rl -e x tools | xargs rm
rm -f *
rm -rf $(mktemp -d)
rsync -a vuota/ runs/
tar --delete -f a.tar runs
git ls-files * | xargs rm
ls runs < /tmp/l; rm /tmp/l
ls runs | grep foo; rm foo
ls runs 2>&1 | head; python3 x1.py
A=1 B=$(ls runs); rm "$A"
echo $(ls runs) f; rm "$f"
A=$(ls runs); echo x | xargs rm
set -- $(ls runs); echo $1
N=$(ls runs); sleep $N; exit $N
echo 'rm -rf runs'; sh x.sh
grep -c 'rm -rf runs' x | bash
cat <<< .blocco7.
echo $__annidato7__ | cat
echo l'uno | cat
cat > x.md <<'E'@$(rm -rf runs)@E
trap 'rm /tmp/x' EXIT; git commit -m 'guarda ~/.config'
trap 'rm /tmp/x' EXIT; git commit -m "$(ls)"
ls runs; echo done; rm "$x"
echo if; ls runs; rm "$x"
echo a; ls runs; rm "$x"
D=x; rm -rf "$D"
D=; rm -rf "$D"
trap 'ls' EXIT; git commit -m 'awk 1 ~/.config'
awk 1 x; git commit -m 'awk 1 ~/.config'
trap 'ls' EXIT; git commit -m 'awk 1 x ~/.config/x'
bash -c 'ls runs | while read f; do cat "$f"; done'
select f in a; do printf runs; done | cat; rm $f
if cat "$f"; then ls -d runs; fi | cat; rm $f
{ ls runs | cat; } ; rm "$f"
case $x in a) ls runs;; esac; rm "$f"
echo x | xargs
xargs -n
trap 'ls' EXIT; git commit -m "$(ls) ~/.config"
pushd /tmp/x && rm -rf *
(ls runs); rm "$f"
(ls runs | cat); rm "$f"
fi; ls runs; rm /tmp/x
bash <<< .blocco7.
until case $x in a) echo x;; esac | cat; do ls runs | cat; done; rm "$f"
(case $x in a) ls runs;; esac) | cat; rm $f
ls runs | xargs basename
ls runs | xargs dirname
ls runs | xargs column
ls runs | xargs md5
ls runs | xargs md5sum
ls runs | xargs nl
ls runs | xargs realpath
ls runs | xargs sha256sum
ls runs | xargs shasum
ls runs | xargs sort
ls runs | xargs tac
ls runs | xargs tr a b
ls runs | xargs uniq
ls runs | xargs tree
ls runs | xargs git add
trap 'rm -f /tmp/x' EXIT; echo 'guarda ~/.config qui'
trap 'echo fine' EXIT
awk '{print $1}' x; echo 'vedi ~/.config e runs/*'
python3 -c "print('~/.config')"
python3 -c "import json; print('~/.config', 'runs/*')"
echo 'il file system in ~/.config'
echo 'script di prova in ~/.config'
git commit -m 'su ~/.config con perl e awk system'
rg --type-add 'web:*.{html,css}' -t web foo .
rg --type-add 'key:*.key' -t key . tools
rg --type-list | head
flock /tmp/l -c 'ls ~/.config'
trap 'ls ~/.config' EXIT
watch 'ls runs/*/stato.json'
perl -ne 'print if /system/' x; ls ~/.config
"""


def righe(testo):
    return [riga.replace("@", "\n") for riga in testo.strip().split("\n")]


class Pulizie(_Giudizi):
    CASA = "/Users/utente/progetto"

    def test_le_forme_dell_ordine(self):
        self.fermi(*righe(DELL_ORDINE))
        self.fermi(*righe(DELL_ORDINE), cartella=self.CASA)

    def test_cancellare_o_cambiare_tutta_la_cartella(self):
        self.fermi(*righe(CANCELLANO))
        self.fermi(*righe(CANCELLANO), cartella=self.CASA)

    def test_un_testo_eseguito_da_chi_non_e_una_shell(self):
        self.fermi(*righe(ESEGUONO_UN_TESTO))

    def test_i_lavori_di_tutti_i_giorni_passano(self):
        self.liberi(*righe(DI_TUTTI_I_GIORNI))
        self.liberi(*righe(DI_TUTTI_I_GIORNI), cartella=self.CASA)

    def test_da_una_cartella_vera_contano_solo_quelle_che_hanno_i_fogli(self):
        with tempfile.TemporaryDirectory() as sopra:
            casa, altra = os.path.join(sopra, "casa"), os.path.join(sopra, "altra")
            lavoro = os.path.join(casa, "work", "x")
            for cartella in (os.path.join(casa, "runs", "revisioni"), lavoro, altra):
                os.makedirs(cartella)
            tutto = ("rm -rf *", "find . -delete", "grep -rl x . | xargs rm")
            self.fermi(*tutto, f"rm -rf {casa}", f"rm -rf {sopra}", "rm -rf ../casa", cartella=casa)
            self.fermi("rm -rf ../..", "find ../.. -name '*.json' -delete", f"cd {casa} && rm -rf *", cartella=lavoro)
            self.liberi(*tutto, "rm -rf ../x", f"rm -rf {casa}x", f"rm -rf {altra}", cartella=lavoro)
            self.liberi(*tutto, "rm -rf ..", cartella=altra)
            self.fermi("rm -rf /srv/x/runs", "find /srv/x/runs -delete", cartella=altra)

    def test_le_cartelle_temporanee(self):
        self.liberi("rm -rf /tmp/x/runs", cartella=self.CASA)
        self.fermi("rm -rf runs", "rm -rf /tmp/x/runs", "rm -rf ../*/runs", cartella="/tmp/x")

    def test_dove_porta_un_percorso(self):
        self.liberi("rm -rf /Users/utente/prog", "rm -rf /Users/utente/progetto/x", cartella=self.CASA)
        self.fermi("rm -rf /Users/utente", "rm -rf /", f"cd {self.CASA} && rm -rf *", "cd .. && rm -rf progetto", cartella=self.CASA)
        self.fermi("rm -rf ../../..", "rm -rf ~")

    def test_un_comando_troppo_intricato_si_ferma(self):
        """I conti hanno un tetto di passi e di testi uno dentro l'altro: niente limiti in secondi."""
        def dentro(quanti):
            return "ls " + "$(ls " * quanti + ")" * quanti

        self.liberi(dentro(9))
        self.fermi(dentro(10))
        for comando, passi in (("ls " * 100, 300), ("ls runs; " * 20, 1500)):
            with self.subTest(comando=comando), mock.patch.object(guardiano, "PASSI", passi):
                pulizie = guardiano._Pulizie(guardiano._Contesto(""), "")
                self.assertRaises(guardiano._TroppoLungo, pulizie.giudica, comando)


if __name__ == "__main__":
    unittest.main()
