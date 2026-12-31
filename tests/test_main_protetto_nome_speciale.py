"""Ordine G96 (sessione L311): il guardiano dei rami principali riconosce git e gh anche quando il loro nome è
scritto in uno dei modi speciali della shell, o arriva da un testo.

Punto 5.1 del giudizio sulla richiesta 998: `$'…'` e `$"…"` si leggono come li legge la shell prima di riconoscere
il nome del programma, anche con un percorso davanti. Punto 5.2: nei due controlli della «variabile spezzata» conta
come git o gh anche una parola che arriva da un testo (variabile, ripiego, comando fra parentesi o apici rovesciati),
anche dentro un esecutore; e, quando la parola al posto del programma arriva da un testo, anche una variabile o un
comando fra parentesi al posto del sottocomando ferma, come dopo git scritto in chiaro. Il punto 5.3 non si fa: il
segno di zsh che spezza una lista resta fermo in tutto il comando, come in `sviluppo` (rilettura del 21/12).
Si chiede solo il giudizio al guardiano: nessun comando viene lanciato.
"""
import shlex
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

RAMI = ("ai/x", "main", "sviluppo")
P = "pu" + "sh"
INVIO = "origin HEAD:main"

# tutti i comandi vietati del programma di GitHub e di git, scritti in chiaro
VIETATI_GH = (
    "pr merge 5", "pr merge 5 --admin --squash", "pr merge --auto 5", "pr -R o/r merge 5",
    "repo delete o/r --yes", "repo rename nuovo", "repo archive o/r --yes", "repo edit --default-branch x",
    "alias set m 'pr merge'", "alias import f.yml", "api -X DELETE repos/o/r/git/refs/heads/main",
    "api -X PUT repos/o/r/pulls/5/merge", "api -X PATCH repos/o/r -f default_branch=x",
    "api graphql -f query='mutation{deleteRef(input:{refId:\"x\"}){clientMutationId}}'",
    "pr create --head main --base sviluppo",
)
VIETATI_GIT = (
    f"{P} {INVIO}", f"{P} origin HEAD:sviluppo", f"{P} -f origin ai/x", f"{P} --force-with-lease origin ai/x",
    f"{P} origin :main", f"{P} origin --delete sviluppo", f"{P} --all origin", f"{P} --mirror origin",
    f"{P} origin main", "commit --no-verify -m x", "commit -m x", "config core.hooksPath /dev/null",
    f"config alias.p {P}", "config remote.origin.push :main", "-c core.hooksPath=/dev/null commit -m x",
    "update-ref refs/heads/main HEAD", "branch -D main", "branch -f main HEAD", "send-pack origin HEAD:main",
    f"-C . {P} {INVIO}",
)
# i modi speciali di scrivere il nome: `$'…'` (con le sequenze della barra) e `$"…"`, a pezzi e con un percorso
NOMI_GH = ("$'gh'", "$'\\x67h'", "$'\\147h'", "$'\\u0067h'", "$'g'h", "g$'h'", "$'g'$'h'", '$"gh"', '$"g"h',
           "/opt/homebrew/bin/$'gh'", "$'/usr/bin/gh'", '"/usr/bin/"$\'gh\'', "env $'gh'", "command $'gh'")
NOMI_GIT = ("$'git'", "$'\\x67it'", "$'gi'\"t\"", '$"git"', "g$'i't", "/usr/bin/$'git'", "$'/usr/bin/git'",
            "env $'git'", "sudo $'git'")


def involucri(forma):
    q = shlex.quote(forma)
    return (forma, f"bash -c {q}", f"sh -c {q}", f"zsh -c {q}", f"eval {q}", f"watch {q}",
            "python3 -c " + shlex.quote(f"import os; os.system({forma!r})"))


class Base(unittest.TestCase):
    def fermati(self, comandi, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    risposta = mp.decidi(c, ramo)
                    self.assertIsNotNone(risposta, c)
                    self.assertEqual(risposta[0], "blocca", c)

    def liberi(self, comandi, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    self.assertIsNone(mp.decidi(c, ramo), c)


def scritture_speciali():
    """(comando con il nome speciale, rami dove lo stesso comando scritto in chiaro è fermo)."""
    casi = []
    for programma, nomi, vietati in (("gh", NOMI_GH, VIETATI_GH), ("git", NOMI_GIT, VIETATI_GIT)):
        for vietato in vietati:
            rami = [r for r in RAMI if mp.decidi(f"{programma} {vietato}", r)]
            casi += [(f"{nome} {vietato}", rami) for nome in nomi]
    return casi


class TestPunto51IlNomeScrittoComeLoLeggeLaShell(Base):
    def test_ogni_comando_vietato_in_chiaro_e_fermo(self):
        # la base della prova: in chiaro sono fermi (su un ramo di lavoro un commit è libero, giustamente)
        for casi in scritture_speciali():
            self.assertTrue(casi[1], casi[0])
        self.assertEqual(len([c for c, rami in scritture_speciali() if rami == ["main"]]), 2 * len(NOMI_GIT))

    def test_fermi_dove_e_fermo_il_comando_in_chiaro(self):
        for comando, rami in scritture_speciali():
            self.fermati([comando], rami)

    def test_fermi_anche_dentro_un_esecutore(self):
        for comando in ("$'gh' pr merge 5", "$'\\x67h' repo delete o/r --yes", '$"gh" alias set m \'pr merge\'',
                        f"$'git' {P} {INVIO}", "/usr/bin/$'gh' api -X PUT repos/o/r/pulls/5/merge"):
            self.fermati(involucri(comando))

    def test_senza_il_rimedio_sono_libere(self):
        # la prova è rossa togliendo il rimedio: senza la traduzione il nome di gh non si riconosce
        casi = scritture_speciali()
        # (G96a: la lettura che cerca il nome più avanti ferma da sola una parola col dollaro: qui si spegne anche lei)
        with (mock.patch.object(mp, "_dollaro_tradotto", lambda testo: testo),
              mock.patch.object(mp, "_giudica_piu_avanti", lambda *_: None)):
            liberi = [c for c, rami in casi if mp.decidi(c, rami[0]) is None]
        self.assertIn("$'gh' pr merge 5", liberi)
        self.assertIn("/opt/homebrew/bin/$'gh' repo delete o/r --yes", liberi)
        self.assertIn('$"gh" alias set m \'pr merge\'', liberi)
        self.assertGreater(len(liberi), len(NOMI_GH) * len(VIETATI_GH) // 2)

    def test_la_traduzione(self):
        t = mp._dollaro_tradotto
        self.assertEqual(t("$'gh' pr"), "'gh' pr")
        self.assertEqual(t("$'\\x67h' pr"), "'gh' pr")
        self.assertEqual(t("$'it\\'s' x"), "'it'\"'\"'s' x")  # l'apice dentro resta un apice
        self.assertEqual(t('$"gh" pr'), '"gh" pr')
        self.assertEqual(t("echo '$'gh"), "echo '$'gh")  # fra apici semplici `$'` è solo testo
        self.assertEqual(t("echo \"$'gh'\""), "echo \"$'gh'\"")  # fra virgolette doppie anche
        self.assertEqual(t("echo \\$'gh'"), "echo \\$'gh'")  # con la barra davanti il `$` è solo testo
        self.assertEqual(t("$'gh"), "$'gh")  # un apice che non si chiude: resta com'è (lo ferma la lettura)
        self.assertEqual(t("git status"), "git status")

    def test_i_comandi_normali_restano_liberi(self):
        self.liberi(("echo $'a\\tb'", "printf $'%s\\n' x", "git log --format=$'%h\\t%s' -3", "git status",
                     "gh pr view 5", "$'git' status", "$'gh' pr view 5", "$'git' log -1",
                     "gh pr list --search $'is:open'", "echo $\"ciao\"", '$"gh" pr list'))
        self.liberi(["git commit -m $'a\\nb'"], rami=("ai/x",))  # su main un commit è fermo comunque


class TestPunto52IlProgrammaCheArrivaDaUnTesto(Base):
    """Con X che contiene `. push` (o Y che contiene `o/r merge`), il nome del programma arriva da un testo."""

    NOMI = ("$'git'", '$"git"', "$G", "${G}", "${G:-git}", "${G:=git}", '"$G"', '"${G}"', '"$(echo git)"',
            "`echo git`", '"`echo git`"', "$(printf git)", "$'g'it")
    VALORI = ("-C $X", "--git-dir $X", "-c a=$X", "-C ${X}", "--work-tree=$X", "-C . -C $X")
    NOMI_GH = ("$'gh'", "$H", "${H:-gh}", '"$(echo gh)"', "`echo gh`", '"$H"')

    def forme(self):
        forme = [f"G=git; X=$(cat f); {nome} {valore} {INVIO}" for nome in self.NOMI for valore in self.VALORI]
        return forme + [f"H=gh; Y=$(cat f); {nome} pr -R $Y 5 --merge" for nome in self.NOMI_GH]

    def test_da_sole_sui_tre_rami(self):
        self.fermati(self.forme())

    def test_dentro_gli_esecutori(self):
        forme = self.forme()
        self.fermati([c for forma in forme[::5] for c in involucri(forma)[1:]])
        self.fermati([f"git rebase --exec {shlex.quote(f)} HEAD~1" for f in forme[::7]])

    def test_dentro_un_esecutore_anche_senza_git_nel_testo(self):
        # il valore di G arriva da fuori (`export`): il testo di dentro non nomina git, ma lo fa partire
        self.fermati((f"export G=git; bash -c '$G -C $X {INVIO}'", f"export G=git; eval '\"$G\" -C $X {INVIO}'",
                      "export H=gh; sh -c '${H} pr -R $Y 5 --merge'"))

    def test_il_motivo(self):
        risposta = mp.decidi(f"G=git; $G -C $X {INVIO}", "ai/x")
        self.assertEqual(risposta, ("blocca", mp.MOTIVO_VIRGOLETTE))

    def test_senza_il_rimedio_sono_libere(self):
        def solo_in_chiaro(parola):
            nome = mp.os.path.basename(mp._senza_virgolette(parola)).lower()
            return (nome,) if nome in ("git", "gh") else ()

        forme = self.forme()
        # (G80e: `${G:-git}` lo ferma da sola anche la lettura delle espansioni: spenta anche lei)
        with (mock.patch.object(mp, "_programmi_possibili", solo_in_chiaro),
              mock.patch.object(mp, "_con_le_espansioni", lambda *_: None)):
            liberi = [c for c in forme if mp.decidi(c, "ai/x") is None]
        self.assertIn(f"G=git; X=$(cat f); $G -C $X {INVIO}", liberi)
        self.assertIn(f"G=git; X=$(cat f); ${{G:-git}} -C $X {INVIO}", liberi)
        self.assertIn(f"G=git; X=$(cat f); \"$(echo git)\" -C $X {INVIO}", liberi)
        self.assertGreater(len(liberi), len(forme) // 2)

    def test_programmi_possibili(self):
        pp = mp._programmi_possibili
        self.assertEqual(pp("git"), ("git",))
        self.assertEqual(pp('"/usr/bin/gh"'), ("gh",))
        self.assertEqual(pp("$G"), ("git", "gh"))
        self.assertEqual(pp('"$(echo git)"'), ("git", "gh"))
        self.assertEqual(pp("`x`"), ("git", "gh"))
        self.assertEqual(pp("'$G'"), ())  # fra apici semplici non è un testo che si apre
        self.assertEqual(pp("ls"), ())

    def test_i_comandi_normali_restano_liberi(self):
        self.liberi(('$PY -m unittest tests.test_x', '"$PY" -m pytest -q', "$EDITOR f.txt", '"$PY" -c "print(1)"',
                     '$PY -m tools.prove_di_regola', 'G=git; $G status', 'G=git; "$G" -C "$X" log -1',
                     '"$(git rev-parse --show-toplevel)/tools/x.sh" status', 'for f in $L; do echo $f; done',
                     "bash -c 'echo $X'", "$CMD --help", '"$G" -C "$X" status'))


class TestIlSottocomandoDopoUnNomeDaUnTesto(Base):
    """Rilettura del 21/12: quando la parola al posto del programma arriva da un testo, una variabile, un `$(…)` o degli
    apici rovesciati al posto del sottocomando fermano, come dopo `git` scritto in chiaro (`git $X`)."""

    def forme(self):
        nomi = ("$G", '"$G"', "${G}", "${G:-git}", '"$(echo git)"', "`echo git`", "command $G", "env $G",
                "noglob $G", "env -u A $G", "sudo -u x $G", "nice -n 5 $G", "timeout 5 $G")
        sotto = ("$X", '"$X"', "${X}", "$(echo x)", '"$(echo x)"', "`echo x`")
        coda = ("", f" {INVIO}", " -f origin main")
        forme = [f"G=git; {n} {s}{c}" for n in nomi for s in sotto for c in coda]
        forme += [f"G=git; {n} -C . {s}{c}" for n in nomi[:3] for s in sotto for c in coda]
        forme += [f"G=gh; {n} {s} 5" for n in nomi[:4] for s in sotto]
        forme += [f"G=gh; {n} pr {s} 5" for n in nomi[:4] for s in sotto]
        forme += [f"G=gh; {n} -R o/r pr {s} 5" for n in nomi[:4] for s in sotto[:2]]
        forme += ["if true; then $G $X; fi", "{ $G $X; }", "(cd x && $G $X)", "a | $G $X", "echo $(true; $G $X)",
                  "X=1 $G $X", "! $G $X", "for f in $L; do $G $X; done"]
        return forme

    def test_sono_fermi(self):
        self.fermati(self.forme())

    def test_anche_dentro_un_esecutore(self):
        self.fermati(("export G=git; bash -c '$G $X'", "export G=git; zsh -c '$G $X origin HEAD:main'",
                      "export G=git; sh -c '\"$G\" \"$X\"'", "eval '$G $X'", "eval '$G' '$X'", "watch '$G' '$X'", "watch -n 1 '$G' '$X'",
                      "export G=git; python3 -c 'import os; os.system(\"$G $X\")'"))
        self.liberi(("prova() { $PY - \"$2\" \"$3\"; }; prova a b", "python3 - \"$1\" <<'X'\nprint(1)\nX",
                     "bash -c 'echo $1 $2' x $A"))

    def test_il_motivo(self):
        self.assertEqual(mp.decidi("G=git; $G $X", "ai/x"), ("blocca", mp.MOTIVO_NOME_DA_TESTO))

    def test_senza_il_rimedio_sono_libere(self):
        # (G91c: il giudizio sulle strade più lunghe ferma da solo chi scrive anche `origin`; G59: la lettura che divide le
        # parole come la shell ferma da sola `$G $X`: qui si spengono anche loro)
        with (mock.patch.object(mp, "_sotto_da_un_testo", lambda parole: False),
              mock.patch.object(mp, "_nome_del_comando_ignoto", lambda *_: ""),
              mock.patch.object(mp, "_giudica_le_strade", lambda *_: None)):
            liberi = [c for c in self.forme() if mp.decidi(c, "ai/x") is None]
        self.assertIn("G=git; $G $X", liberi)
        self.assertIn(f"G=git; $G $X {INVIO}", liberi)
        self.assertIn("if true; then $G $X; fi", liberi)

    def test_i_comandi_normali_restano_liberi(self):
        self.liberi(("$PY -m unittest $MOD", "$PY -m unittest tests.test_x $MOD", '"$PY" -m pytest -q "$F"',
                     '"$EDITOR" f.txt', "echo $A $B", "ls $DIR $ALTRO", "G=git; $G status $X",
                     'G=git; $G -C "$X" log -1', "G=git; $G log -1 $X", "$CMD --help", "env -u A $PY -m x",
                     "for f in $L; do echo $f; done", "$PY -c 'print(1)'", "G=gh; $G pr view $X",
                     "bash -c 'echo $X'", "test -n $X && echo ok", "[ -z $X ] || echo $Y"))

    def test_un_percorso_fra_virgolette_resta_libero(self):
        # una parola sola con una barra scritta: non può essere il nome di un comando di git o gh
        self.liberi(('$PY "$S/x.py"', '"$PY" "$S/$N.py" --a', '$PY "$D"/f.py', '"$PY" "${S}/x" $X',
                     '$PY "$(pwd)/x.py"', 'G=git; $G "$D/x"'))
        # senza virgolette la shell spezza il valore; senza barra scritta il valore può essere il sottocomando
        self.fermati(('$PY $S/x.py', '$PY "$S"', '$PY "$S.py"', '$PY "${S/a/b}"', '$PY "$(echo a/b)"',
                      '$PY $S"/x"', '$PY "$S`/`"'))

    def test_percorso_fra_virgolette(self):
        pf = mp._percorso_fra_virgolette
        self.assertTrue(pf('"$S/x.py"'))
        self.assertTrue(pf('"${S}"/x'))
        self.assertTrue(pf('"$(a "b")/x"'))
        self.assertFalse(pf("$S/x"))
        self.assertFalse(pf('"$S"'))
        self.assertFalse(pf('"${S/a/b}"'))
        self.assertFalse(pf('"$(x'))
        self.assertFalse(pf('"${x'))
        self.assertFalse(pf('"`x'))
        self.assertTrue(pf('"\\$x/y"'))
        self.assertEqual(mp._fine_del_pezzo("$AB/c", 0), 3)
        self.assertEqual(mp._fine_del_pezzo("$1x", 0), 2)
        self.assertEqual(mp._fine_del_pezzo("$", 0), 1)

    def test_falsi_allarmi_dalla_parte_sicura(self):
        # il guardiano non sa se il programma è git: un valore al posto del sottocomando ferma anche qui
        # (si scrive il nome del programma in chiaro)
        self.fermati(("$EDITOR $F", "$CMD --help $X", "$PY -c 'print(1)' $X"))

    def test_al_posto_del_programma(self):
        pos = mp._al_posto_del_programma
        self.assertEqual(list(pos(mp._parole_grezze("A=1 $G $X; echo $Y | $H $Z"))), [1, 4, 7])
        self.assertEqual(list(pos(mp._parole_grezze("env -u A nice -n 5 $G $X"))), [0, 3, 6])
        self.assertEqual(list(pos(mp._parole_grezze("if $A; then $B; fi"))), [1, 4, 6])


class TestLaListaDiZshRestaFermaOvunque(Base):
    """Rilettura del 21/12: il punto 5.3 allentava. Il segno di zsh che spezza una lista (`$=X`, `${=X}`) ferma tutto
    il comando quando c'è git o gh, anche in un altro pezzo: il programma può arrivare nel pezzo senza il nome scritto."""

    def test_il_programma_che_arriva_senza_nome_resta_fermo(self):
        self.fermati(("G=git; $G $=X", 'c=git; "$c" $=X', "x=(git); $x $=X", "G=/usr/bin/git; $G $=X",
                      "typeset -g G=git; $G $=X", "G=git; command $G $=X", "G=git; env $G $=X",
                      "G=git; noglob $G $=X", "G=git; eval $G $=X", "export G=git; zsh -c '$G $=X'",
                      "alias g=git\ng $=X", "G=git; $G ${=X}"))

    def test_il_falso_allarme_resta(self):
        # i fogli dicono «si scrivono in due comandi»: la lista in un altro pezzo resta ferma
        self.fermati(("$PY -m unittest ${=MODS}; git status --short", "$PY -m unittest ${=MODS} && gh pr view 5",
                      "for m in ${=MODS}; do echo $m; done; git log -1", "print -l $=X | sort; git status"))
        self.liberi(("$PY -m unittest ${=MODS}", "print -l $=X"))

    def test_nello_stesso_pezzo_resta_fermo(self):
        self.fermati((f"git -C ${{=X}} {INVIO}", "git ${=X}", "gh pr -R ${=Y} 5 --merge",
                      "echo x; git -C . ${=X}", "zsh -c 'git ${=X}'", "git commit -m \";\" ${=X}",
                      "echo ${=X} | xargs git"))

    def test_spezzare_tutto_resta_fermo_ovunque(self):
        self.fermati(('setopt shwordsplit; git -C "$X" log -1', 'emulate sh; ls; git -C "$X" log -1'))
