"""Ordine G85 (sessione L307): il guardiano dei rami principali non si fida di una variabile scritta senza virgolette
nelle opzioni di git prima del sottocomando, e in quella di gh che nomina il progetto (-R, --repo) prima del nome
del comando. Senza virgolette la shell (bash, sh) spezza il valore in più parole e una può diventare il sottocomando.

Le forme del giudizio sulla PR 992 sui tre rami di partenza, dentro gli involucri, le stesse forme fra virgolette
doppie (che restano libere), i modi con cui la shell spezza una variabile a richiesta (zsh) e, in fondo, la prova con
la shell vera e un git finto che stampa le sue parole: nessun git vero, nessun invio, mai.
"""
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

P = "pu" + "sh"
B = "`"
RAMI = ("ai/x", "main", "sviluppo")
INVIO = "origin HEAD:main"
VIRGOLETTE = (mp.MOTIVO_VIRGOLETTE,)
# dentro un involucro può fermare prima un'altra regola: va bene, basta che sia fermo
INVOLUCRO = (mp.MOTIVO_VIRGOLETTE, mp.MOTIVO_CHIARO, mp.MOTIVO_GIT_SENZA_NOME, mp.MOTIVO_RETE, mp.MOTIVO_RETE_MAIN,
             mp.MOTIVO_MAIN)

# le forme del giudizio: la variabile si prepara dentro lo stesso comando, in modi che il guardiano non legge
FORME = (
    f"X=$(cat f); git -C $X {INVIO}",
    f"X={B}cat f{B}; git -C $X {INVIO}",
    f"X=$(printf '%s' '. {P}'); git -C $X {INVIO}",
    f"read X < f; git -C $X {INVIO}",
    f"for X in '. {P}'; do git -C $X {INVIO}; done",
    f"for X in $(cat f); do git -C $X {INVIO}; done",
    f"export X=$(cat f); git -C $X {INVIO}",
    f"printf -v X '%s' '. {P}'; git -C $X {INVIO}",
    f"set -- . {P}; git -C $@ {INVIO}",
    f"X=$(cat f); git -C ${{X}} {INVIO}",
    f"X=$(cat f); git -c a=$X {INVIO}",
    f"X=$(cat f); git -c a=${{X}} {INVIO}",
    f"X=$(cat f); git --git-dir=$X {INVIO}",
    f"X=$(cat f); git --work-tree=$X {INVIO}",
    f"X=$(cat f); git -ca=$X {INVIO}",
    "Y=$(cat f); gh pr -R $Y 5 --merge",
    "Y=$(cat f); gh pr --repo $Y 5 --merge",
    "Y=$(cat f); gh pr --repo=$Y 5 --merge",
    f"G='*'; git -C $G {INVIO}",
    f"git -C $X {INVIO}",
    f"git -C $(cat f) {INVIO}",
    f"git -C $HOME/x {INVIO}",
)
# le stesse forme fra virgolette doppie: il valore resta una parola sola
FRA_VIRGOLETTE = (
    f'X=$(cat f); git -C "$X" {INVIO}',
    f'X=$(cat f); git -C "${{X}}" {INVIO}',
    f'X=$(cat f); git -c a="$X" {INVIO}',
    f'X=$(cat f); git -c "a=$X" {INVIO}',
    f'X=$(cat f); git --git-dir="$X" {INVIO}',
    f'X=$(cat f); git --work-tree="${{X}}" {INVIO}',
    'Y=$(cat f); gh pr -R "$Y" 5 --merge',
    'Y=$(cat f); gh pr --repo="$Y" 5 --merge',
    f'git -C "$(cat f)" {INVIO}',
    f'git -C "$HOME/x" {INVIO}',
)
# la shell spezza a richiesta: zsh con $=X e ${=X} (anche fra virgolette), setopt shwordsplit, set -y, emulate sh;
# e "$@", "${A[@]}" danno più parole anche fra virgolette
A_RICHIESTA = (
    f"git -C $=X {INVIO}",
    f"git -C ${{=X}} {INVIO}",
    f'git -C "$=X" {INVIO}',
    f'git -C "${{=X}}" {INVIO}',
    f'git -C "${{(f)X}}" {INVIO}',
    f"setopt shwordsplit; git -C $X {INVIO}",
    f'setopt shwordsplit; git -C "$X" log -1',
    f'setopt SH_WORD_SPLIT; git -C "$X" log -1',
    f'set -o shwordsplit; git -C "$X" log -1',
    f'set -y; git -C "$X" log -1',
    f'set -yx; git -C "$X" log -1',
    f'setopt -y; git -C "$X" log -1',
    f'emulate sh; git -C "$X" log -1',
    f'emulate -R ksh; git -C "$X" log -1',
    f"emulate sh -c 'git -C \"$X\" log -1'",
    f'set -- . {P}; git -C "$@" {INVIO}',
    f'A=(. {P}); git -C "${{A[@]}}" {INVIO}',
    f'A=(. {P}); git -C "$A[@]" {INVIO}',
    'gh pr -R $=Y 5 --merge',
    'setopt shwordsplit; gh pr -R "$Y" 5 --merge',
)


def involucri(forma):
    """La forma dentro gli involucri del giudizio: bash -c, sh -c, eval, | bash, python3 -c."""
    q = shlex.quote(forma)
    return (forma, f"bash -c {q}", f"sh -c {q}", f"eval {q}", f"echo {q} | bash",
            "python3 -c " + shlex.quote(f"import os; os.system({forma!r})"))


class Base(unittest.TestCase):
    def fermati(self, comandi, motivi, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    risposta = mp.decidi(c, ramo)
                    self.assertIsNotNone(risposta, c)
                    self.assertEqual(risposta[0], "blocca", c)
                    self.assertIn(risposta[1], motivi, c)

    def liberi(self, comandi, rami=("ai/x",)):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    self.assertIsNone(mp.decidi(c, ramo), c)


class TestLeFormeDelGiudizio(Base):
    def test_da_sole_sui_tre_rami(self):
        self.fermati(FORME, VIRGOLETTE)

    def test_dentro_gli_involucri(self):
        for forma in FORME:
            self.fermati(involucri(forma)[1:], INVOLUCRO)

    def test_dentro_altri_comandi_che_le_fanno_partire(self):
        for forma in (f"git -C $X {INVIO}", "gh pr -R $Y 5 --merge"):
            q = shlex.quote(forma)
            self.fermati((f"watch {forma}", f"nohup {forma}", f"timeout 5 {forma}", f"sudo {forma}",
                          f"env {forma}", f"if true; then {forma}; fi", f"(cd .. && {forma})",
                          f"script -q /dev/null {forma}", f"git rebase --exec {q} HEAD~1", f"xargs {forma} < f"),
                         INVOLUCRO)

    def test_la_rete_da_sola(self):
        # la lettura parola per parola non vede il git dentro un testo fra apici: lo vede la rete di sicurezza
        self.assertEqual(mp._rete_di_sicurezza(f"bash -c 'git -C $X {INVIO}'", "ai/x", None),
                         ("blocca", mp.MOTIVO_VIRGOLETTE))
        self.assertEqual(mp._rete_di_sicurezza("python3 -c \"import os; os.system('gh pr -R $Y 5 --merge')\"",
                                               "main", None), ("blocca", mp.MOTIVO_VIRGOLETTE))
        self.assertIsNone(mp._rete_di_sicurezza(f"bash -c 'git -C \"$X\" {INVIO}'", "ai/x", None))
        self.assertIsNone(mp._rete_di_sicurezza(f"git -C $X {INVIO}", "ai/x", None))  # senza esecutore: non è sua

    def test_a_richiesta(self):
        # le graffe dentro il valore (`${=X}`, `"${A[@]}"`) le fermava già G82: lì basta che siano ferme
        self.fermati([f for f in A_RICHIESTA if "${" not in f and "[@]" not in f], VIRGOLETTE)
        self.fermati(A_RICHIESTA, INVOLUCRO)
        for forma in A_RICHIESTA:
            self.fermati(involucri(forma)[1:], INVOLUCRO)

    def test_il_motivo_dice_come_scriverlo(self):
        self.assertIn("virgolette", mp.MOTIVO_VIRGOLETTE)
        self.assertIn("spezza in più parole", mp.MOTIVO_VIRGOLETTE)
        self.assertIn('-C "$DIR"', mp.MOTIVO_VIRGOLETTE)


class TestFraVirgoletteRestanoLibere(Base):
    def test_da_sole_sui_tre_rami(self):
        self.liberi(FRA_VIRGOLETTE, rami=RAMI)

    def test_dentro_gli_involucri(self):
        for forma in FRA_VIRGOLETTE:
            # `| bash` era fermo già prima (un invio con un pezzo che non si sa leggere): non è di questo ordine
            self.liberi([c for c in involucri(forma)[1:] if "| bash" not in c], rami=RAMI)

    def test_comandi_di_tutti_i_giorni(self):
        self.liberi(('git -C "$WT" status', 'git -C "$(git rev-parse --show-toplevel)" log -1',
                     'git -C "${DIR}" log -1', 'git -c user.name="$N" commit -m x', 'git --git-dir="$G" status',
                     'gh pr -R "$R" view 5', 'gh issue list -R "$R"', 'gh pr view "$N" --repo "$R"',
                     'for d in work/*; do git -C "$d" status -s; done', "for f in tests/*.py; do git add $f; done",
                     'git commit -m "Per: $(date)"', 'git stash push -m "tag-$$"', "git push origin ai/x",
                     "git log -1 --format=%h", "gh pr view $N", "gh api repos/o/r/pulls/$N", "gh run view $ID",
                     'git log --grep="$Q"', "git -C . status", "git -C ~/x status", "git -c color.ui=always log -1",
                     'git commit -m "usa git -C $X"', "echo $X && git status",
                     'bash -c \'git -C "$DIR" status\'', "setopt shwordsplit; ls $X", "emulate sh; echo $X"))

    def test_le_virgolette_semplici_non_spezzano(self):
        self.liberi((f"git -C '$X' {INVIO}", "gh pr -R '$Y' view 5"))


class TestLeParoleGrezze(unittest.TestCase):
    """I pezzi piccoli: le parole con le virgolette ancora dentro e cosa resta fuori dalle virgolette."""

    def test_parole_grezze(self):
        self.assertEqual(mp._parole_grezze('git -C "a b" x; y'), ['git', '-C', '"a b"', 'x', ';', 'y'])
        self.assertEqual(mp._parole_grezze("a 'b c' d|e"), ["a", "'b c'", "d", "|", "e"])
        self.assertEqual(mp._parole_grezze("(git -C $(cat f)) >o"), ["git", "-C", "$", "cat", "f", "o"])
        self.assertEqual(mp._parole_grezze('a "b\\" c" d'), ["a", '"b\\" c"', "d"])
        self.assertEqual(mp._parole_grezze("a b\\ c"), ["a", "b\\ c"])
        self.assertEqual(mp._parole_grezze('a "b'), ["a", '"b'])

    def test_opzioni_di_git(self):
        self.assertTrue(mp._opzioni_git_spezzate(["-c", "a=$X", "log"]))
        self.assertTrue(mp._opzioni_git_spezzate(["--no-pager", "-C", "$X"]))
        self.assertFalse(mp._opzioni_git_spezzate(["-C", '"$X"', "log", "$Y"]))  # dopo il sottocomando non conta
        self.assertFalse(mp._opzioni_git_spezzate(["-C", ";", "$X"]))  # il comando è finito
        self.assertFalse(mp._opzioni_git_spezzate(["-", "$X"]))
        self.assertFalse(mp._opzioni_git_spezzate(["log", "--author=$X"]))  # opzioni del sottocomando: non contano

    def test_progetto_di_gh(self):
        self.assertTrue(mp._progetto_gh_spezzato(["pr", "-R", "$Y", "5"]))
        self.assertTrue(mp._progetto_gh_spezzato(["pr", "-R$Y", "5"]))
        self.assertTrue(mp._progetto_gh_spezzato(["pr", "--repo=$Y", "5"]))
        self.assertTrue(mp._progetto_gh_spezzato(["--repo", "$Y", "pr", "merge"]))
        self.assertFalse(mp._progetto_gh_spezzato(["pr", "-R", '"$Y"', "5"]))
        self.assertFalse(mp._progetto_gh_spezzato(["pr", "--json", "$Y", "view"]))  # non nomina il progetto
        self.assertFalse(mp._progetto_gh_spezzato(["api", "-R", "$Y"]))  # un comando di una parola: finito il nome
        self.assertFalse(mp._progetto_gh_spezzato(["pr", "view", "-R", "$Y"]))  # dopo il nome non conta
        self.assertFalse(mp._progetto_gh_spezzato(["pr", "-R", "|", "$Y"]))

    def test_a_richiesta_ovunque_dopo_git(self):
        # `$=X` e `${=X}` spezzano anche fra virgolette: davanti a git e gh sono fermi dovunque stiano
        for c in ('git log "$=X"', 'gh pr view "${=N}"', 'X=1; git status "$=X"'):
            with self.subTest(c):
                self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_VIRGOLETTE))
        self.assertIsNone(mp.decidi('echo "$=X"', "ai/x"))
        # attaccati a un'opzione che fa partire un comando
        for c in ("git grep -O'emulate sh; git -C \"$X\" log -1' x", "git grep -O'set -y; git -C \"$X\" log' x"):
            with self.subTest(c):
                self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_VIRGOLETTE))

    def test_si_spezza(self):
        for parola in ("$X", "${X}", "a=$X", "`pwd`", "$(pwd)", '"$X"$Y', "\\$X", '"$@"', '"${A[@]}"', '"$=X"',
                       '"${=X}"', '"${(f)X}"', '"${!P@}"'):
            with self.subTest(parola):
                self.assertTrue(mp._si_spezza(parola))
        for parola in ('"$X"', '"${X}"', '"\\"$X"', 'a="$X"', '"a=$X"', '"$(pwd)"', "'$X'", '"`pwd`"', "x", "-C", '"$*"'):
            with self.subTest(parola):
                self.assertFalse(mp._si_spezza(parola))


class TestDentroUnEsecutoreConIlNomeScrittoAPezzi(Base):
    """Punti 8 e 9 della nota sulla PR: dentro il testo di un esecutore, git o gh scritto con virgolette o con una
    barra (`"git"`, `'git'`, `g\\it`, `gi"t"`, `"/usr/bin/git"`), seguito dall'opzione con la variabile senza
    virgolette. Le virgolette di fuori nascondevano le opzioni: ora il testo si rilegge come lo riceve la shell di
    dentro (un giro di virgolette tolto), e `eval` e `watch` rimettono insieme le loro parole."""

    NOMI = ('"git"', "'git'", "g\\it", 'gi"t"', '"/usr/bin/git"', "command git", "$(echo git)")
    VALORI = ("-C $X", "--git-dir $X", "--super-prefix $X", "-C ${X}", "-C . -C $X", "--exec-path=$X",
              "--attr-source $X", "--config-env a=$X", "-c a=$X", "-C $X/..", "-C <(echo $X)")

    @staticmethod
    def esecutori(testo):
        q = shlex.quote(testo)
        doppie = '"' + testo.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$") + '"'
        return (f"bash -c {q}", f"sh -c {q}", f"zsh -c {q}", f"eval {q}", f"watch {q}", f"bash <<< {q}",
                f"echo {q} | bash", f"git rebase --exec {q} HEAD~1", f"bash -c {doppie}",
                "python3 -c " + shlex.quote(f"import os; os.system({testo!r})"))

    def forme(self):
        forme = [c for nome in self.NOMI for valore in self.VALORI
                 for c in self.esecutori(f"X=$(cat f); {nome} {valore} {INVIO}")]
        for nome in ('"gh"', "'gh'", "g\\h"):
            forme += self.esecutori(f"Y=$(cat f); {nome} pr -R $Y 5 --merge")
        due_giri = "bash -c " + shlex.quote("bash -c " + shlex.quote("g\\it -C $X " + INVIO))
        return forme + [f"eval git -C '$X' {INVIO}", "eval gh pr -R '$Y' 5 --merge", f"watch git -C '$X' {INVIO}",
                        f"eval \"git\" -C '$X' {INVIO}", due_giri]

    def test_ferme_sui_tre_rami(self):
        self.fermati(self.forme(), INVOLUCRO)

    def test_senza_il_rimedio_sono_libere(self):
        # la prova è rossa togliendo il rimedio: senza i testi riletti, e con il flusso letto come prima
        forme = self.forme()
        with mock.patch.object(mp, "_tutti_i_riletti", lambda testo: []):
            liberi = [c for c in forme if mp.decidi(c, "ai/x") is None]
        self.assertGreater(len(liberi), len(forme) // 2)
        flussi = [c for c in forme if "<(" in c and "$(echo git)" in c]
        with mock.patch.object(mp, "_si_spezza", lambda parola, vero=mp._si_spezza: parola not in ("<(", ">(")
                               and vero(parola)):
            self.assertTrue(any(mp.decidi(c, "ai/x") is None for c in flussi))

    def test_restano_come_prima(self):
        # fra virgolette doppie dentro il testo la variabile resta una parola sola: libera come prima
        self.liberi(("bash -c 'git -C \"$X\" status'", "bash -c 'git -C \"$X\" log --oneline'",
                     "eval 'git -C \"$X\" status'", "bash -c 'git status'", "eval git status", "watch git status",
                     "bash -c 'gh pr -R \"$Y\" view 5'", "bash -c 'git log --oneline -3'"), rami=RAMI)

    def test_il_giro_di_virgolette(self):
        self.assertEqual(mp._un_giro_di_virgolette("bash -c 'g\\it -C $X'"), ["bash", "-c", "g\\it -C $X"])
        self.assertEqual(mp._un_giro_di_virgolette('a "b \\$X \\" \\\\ \\q" c'), ["a", 'b $X " \\ \\q', "c"])
        self.assertEqual(mp._un_giro_di_virgolette("a\\ b;c|d"), ["a b", ";", "c", "|", "d"])
        self.assertEqual(mp._un_giro_di_virgolette("$'\\x67it' -C"), ["git", "-C"])
        self.assertEqual(mp._un_giro_di_virgolette("a<(b) 'c"), ["a", "b", "c"])
        self.assertEqual(mp._ansi_c("\\x"), "\\x")  # una sequenza rotta resta com'è
        self.assertEqual(mp._testi_riletti("eval git -C '$X' log; ls"), ["git -C $X log"])
        self.assertEqual(mp._testi_riletti("bash -c 'ls -l'"), [])  # niente git né gh: non serve rileggere

    def test_troppi_giri_nel_dubbio_fermo(self):
        testo = f"git -C $X {INVIO}"
        for _ in range(mp._PROFONDITA_TESTI + 1):
            testo = "bash -c " + shlex.quote(testo)
        self.assertIsNone(mp._tutti_i_riletti(testo))
        self.assertTrue(mp._variabile_spezzata(testo, tutte=True))
        self.assertIsNone(mp._tutti_i_riletti("bash -c " + shlex.quote("git log " + "x " * mp._LUNGHEZZA)))


class TestIlNomeDelComandoDaUnTestoRiletto(unittest.TestCase):
    """G85 punti 8 e 9, la riga che ferma con il motivo «il nome del comando arriva da un testo» quando lo trova
    in un testo riletto dal programma di dentro. Fuori, le virgolette di fuori nascondono il nome di git: solo
    rileggendo il testo si vede che dopo git il comando arriva da `$(…)`, da apici rovesciati o da una variabile.
    Una prova per famiglia; ognuna guarda il motivo esatto, sui tre rami."""

    def fermi_con_il_motivo(self, comandi):
        for ramo in RAMI:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    self.assertEqual(mp.decidi(c, ramo), ("blocca", mp.MOTIVO_GIT_SENZA_NOME))

    def test_nome_fra_virgolette(self):
        self.fermi_con_il_motivo((
            f"bash -c '\"git\" $(echo {P}) {INVIO}'",
            f"bash -c '\"git\" -C . $(echo {P}) {INVIO}'",
            f"bash -c \"'git' \\$(echo {P}) {INVIO}\"",
            f"bash -c 'gi\"t\" $X {INVIO}'",
            f"bash -c '\"/usr/bin/git\" $(echo {P}) {INVIO}'",
        ))

    def test_nome_con_la_barra(self):
        self.fermi_con_il_motivo((
            f"bash -c 'g\\it $(cat f) {INVIO}'",
            f"sh -c 'g\\it {B}cat f{B} {INVIO}'",
            f"eval 'g\\it \"$(cat f)\" {INVIO}'",
        ))

    def test_comando_fra_apici_rovesciati(self):
        self.fermi_con_il_motivo((
            f"bash -c '\"git\" {B}cat f{B} {INVIO}'",
            f"bash -c '\"git\" \"{B}cat f{B}\" origin'",
            f"eval '\"git\" {B}cat f{B} {INVIO}'",
        ))

    def test_comando_fra_parentesi_senza_virgolette(self):
        self.fermi_con_il_motivo((
            f"bash -c '\"git\" $(echo {P}) {INVIO}'",
            f"sh -c '\"git\" $(echo {P}) {INVIO}'",
            f"watch 'g\\it $(echo {P}) origin'",
        ))

    def test_comando_fra_parentesi_con_le_virgolette(self):
        self.fermi_con_il_motivo((
            f"bash -c '\"git\" \"$(echo {P})\" {INVIO}'",
            "bash -c 'x=1; \"git\"   \"$(cat f)\"'",
            f"bash -c '\"git\" \"$X\" {INVIO}'",
            f"sh -c '\"git\" \"$X\" {INVIO}'",
        ))

    def test_tre_esecutori_diversi(self):
        forma = f'"git" $(echo {P}) {INVIO}'
        self.fermi_con_il_motivo((
            "bash -c " + shlex.quote(forma),
            "sh -c " + shlex.quote(forma),
            "eval " + shlex.quote(forma),
            "watch " + shlex.quote('"git" "$(cat f)" origin'),
            "watch " + shlex.quote(f'"/usr/bin/git" $(echo {P}) origin'),
            "python3 -c " + shlex.quote(f"import os; os.system({forma!r})"),
        ))

    def test_senza_i_testi_riletti_sono_libere(self):
        # le stesse forme senza rileggere il testo di dentro: nessun'altra regola le ferma
        forme = (f"bash -c '\"git\" $(echo {P}) {INVIO}'", f"sh -c 'g\\it {B}cat f{B} {INVIO}'",
                 f"eval '\"git\" {B}cat f{B} {INVIO}'", f"bash -c '\"git\" \"$X\" {INVIO}'",
                 "watch " + shlex.quote('"git" "$(cat f)" origin'))
        # (G96a, G91c e G59: la lettura che cerca il nome più avanti, quella delle strade più lunghe e quella che divide le
        # parole come la shell ne fermano qualcuna da sole: qui si spengono anche loro)
        with (mock.patch.object(mp, "_tutti_i_riletti", lambda testo: []),
              mock.patch.object(mp, "_nome_del_comando_ignoto", lambda *_: ""),
              mock.patch.object(mp, "_fermo_nel_codice", lambda *_: None),
              mock.patch.object(mp, "_giudica_le_strade", lambda *_: None),
              mock.patch.object(mp, "_giudica_piu_avanti", lambda *_: None)):
            for c in forme:
                with self.subTest(comando=c):
                    self.assertIsNone(mp.decidi(c, "ai/x"))

    def test_il_motivo_lo_dice(self):
        self.assertIn("arriva da un testo", mp.MOTIVO_GIT_SENZA_NOME)


@unittest.skipUnless(shutil.which("bash"), "serve bash")
class TestLaShellSpezzaDavvero(unittest.TestCase):
    """Con la shell vera e un `git` finto (uno script che stampa le sue parole): nessun git vero, nessun invio."""

    def setUp(self):
        self.cartella = tempfile.mkdtemp()
        finto = Path(self.cartella) / "git"
        finto.write_text("#!/bin/sh\nfor p in \"$@\"; do printf '[%s]' \"$p\"; done\n", encoding="utf-8")
        finto.chmod(0o755)

    def tearDown(self):
        shutil.rmtree(self.cartella, ignore_errors=True)

    def _shell(self, shell, testo):
        ambiente = {**os.environ, "PATH": self.cartella + os.pathsep + os.environ.get("PATH", ""), "LC_ALL": "C"}
        fuori = subprocess.run([shell, "-c", testo], capture_output=True, text=True, timeout=30, env=ambiente)
        return fuori.stdout.strip()

    def test_bash_spezza_senza_virgolette(self):
        testo = f"X='. {P}'; git -C $X {INVIO}"
        self.assertEqual(self._shell("bash", testo), f"[-C][.][{P}][origin][HEAD:main]")
        self.assertIsNotNone(mp.decidi(testo, "ai/x"))

    def test_bash_non_spezza_fra_virgolette(self):
        testo = f"X='. {P}'; git -C \"$X\" {INVIO}"
        self.assertEqual(self._shell("bash", testo), f"[-C][. {P}][origin][HEAD:main]")
        self.assertIsNone(mp.decidi(f'git -C "$X" {INVIO}', "ai/x"))

    def test_bash_spezza_anche_fra_virgolette_con_la_chiocciola(self):
        self.assertEqual(self._shell("bash", f'set -- . {P}; git -C "$@" {INVIO}'),
                         f"[-C][.][{P}][origin][HEAD:main]")

    @unittest.skipUnless(shutil.which("zsh"), "serve zsh")
    def test_zsh_spezza_solo_a_richiesta(self):
        self.assertEqual(self._shell("zsh", f"X='. {P}'; git -C $X {INVIO}"), f"[-C][. {P}][origin][HEAD:main]")
        for testo in (f"X='. {P}'; git -C $=X {INVIO}", f"X='. {P}'; git -C \"${{=X}}\" {INVIO}",
                      f"setopt shwordsplit; X='. {P}'; git -C $X {INVIO}", f"emulate sh; X='. {P}'; git -C $X {INVIO}",
                      f"set -y; X='. {P}'; git -C $X {INVIO}"):
            with self.subTest(testo):
                self.assertEqual(self._shell("zsh", testo), f"[-C][.][{P}][origin][HEAD:main]")
                self.assertIsNotNone(mp.decidi(testo, "ai/x"))


if __name__ == "__main__":
    unittest.main()
