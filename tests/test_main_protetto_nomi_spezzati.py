"""Ordine G59 (sessione L285): il guardiano dei rami principali trova git, e dove comincia il nome del comando, anche quando
il programma o le sue opzioni sono scritti in modo strano.

Le parole si dividono come fa la shell: uno spazio dietro una barra (`-C a\\ b`), un apice dentro altri apici
(`-c "x=\\" y"`), un pezzo vuoto in mezzo al nome (`g${x}it`, `g$(true)it`), un rinvio in mezzo (`2>/dev/null`). Se dopo c'è un
testo che il guardiano non sa leggere, si ferma. Vale anche per un comando scritto dentro un altro linguaggio.
Si chiede solo il giudizio al guardiano; l'ultima classe lancia, in un archivio finto, pochi comandi fissi con git vero.
"""
import shlex
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

from tests import test_main_protetto_chiaro as chiaro  # noqa: E402

INVIO = "push --no-verify origin :sviluppo"
# da dove può arrivare il nome del comando: qui il guardiano non può sapere che cosa c'è dentro
DA_UN_TESTO = ("$P", '"$P"', "${P}", "$(cat f)", "`cat f`", '"$@"', "$1", f"$(echo {INVIO})", f"`echo {INVIO}`")
OPZIONI = (r"-C a\ b/..", r"-c x.y=a\ b", r'-c "x.y=\" y"', r'-C "a\" b/.."', r"--git-dir=a\ b", r"--work-tree a\ b",
           r"""-C 'a b'\ c""", r'-C "$D"/a\ b', "-C a\\\tb", r"-C a\"\ b", r"--no-pager -C a\ b --bare", "--attr-source HEAD",
           "2>/dev/null", r"-C a\ b </dev/null", r"-C $'a\'b c'")
NOMI = ("g${x}it", 'g$x""it', "gi${x}t", "g${x:-}it", "g${x%/*}it", "g${x:-${y}}it", "g$@it", "g$(true)it", "g`true`it", 'g"$(true)"it',
        "git${x}", "g$(cat f)t", "/usr/bin/g$(true)it")
RIMEDI = {"_nome_del_comando_ignoto": lambda *_: "", "_nome_spezzato": lambda *_: (), "_fermo_nel_codice": lambda *_: None}


def in_un_codice(comando):
    return "python3 -c " + shlex.quote(f"import os; os.system({comando!r})")


def involucri(comando):
    q = shlex.quote(comando)
    return (f"cd x && {comando}", f"({comando})", f"if true; then {comando}; fi", f"X=$({comando})", f'echo "$({comando})"',
            f"env A=1 {comando}", f"nice -n 5 {comando}", f"altro {comando}", f"f() {{ {comando}; }}; f push", f"bash -c {q}",
            f"eval {q}", f"sh <<'E'\n{comando}\nE", in_un_codice(comando))


def senza_i_rimedi():
    return mock.patch.multiple(mp, **RIMEDI)


class Base(unittest.TestCase):
    def fermati(self, comandi, *motivi):
        for c in comandi:
            for ramo in ("ai/x", "main"):
                with self.subTest(comando=c, ramo=ramo):
                    risposta = mp.decidi(c, ramo)
                    self.assertIsNotNone(risposta, c)
                    self.assertEqual(risposta[0], "blocca")
                    if motivi:
                        self.assertIn(risposta[1].removesuffix(mp.NOTA_DAVANTI), motivi)

    def liberi(self, comandi):
        for c in comandi:
            with self.subTest(comando=c):
                self.assertIsNone(mp.decidi(c, "ai/x"), c)


class TestLeOpzioniScritteInModoStrano(Base):
    def test_ogni_opzione_con_ogni_testo(self):
        self.fermati(f"git {opzione} {testo}" for opzione in OPZIONI for testo in DA_UN_TESTO)

    def test_un_file_solo_se_la_shell_non_lo_spezza(self):
        self.fermati((r"git -C a\ b $P/x", r"git -C a\ b $(cat f)/x", "g$(true)it $(cat f)/x", r'git -C a\ b "$@/x"'))
        self.liberi((r'git -C a\ b "$D/x"', r'git -C a\ b "$(pwd)/x"'))

    def test_dovunque_stia_il_comando(self):
        for comando in (r"git -C a\ b/.. $P", r'git -c "x.y=\" y" $P', r"GIT -C a\ b $P", r"/usr/bin/git -C a\ b $P"):
            self.fermati(involucri(comando))

    def test_la_frase_dice_che_cosa_fare(self):
        self.fermati((r"git -C a\ b $P", r'git -c "x.y=\" y" $P', "$(echo git) $P"), mp.MOTIVO_GIT_SENZA_NOME)

    def test_senza_il_rimedio_sono_libere(self):
        with senza_i_rimedi():
            self.liberi((r"git -C a\ b/.. $P", r"git -c x.y=a\ b $P", r"git --git-dir=a\ b $P", "git --attr-source HEAD $P",
                         r'git --git-dir="a\" b" $P', "git 2>/dev/null $P", r"altro git -C a\ b $P", r"bash -c 'git -C a\ b $P'",
                         in_un_codice(r"git -C a\ b $P")))


class TestUnValoreFattoDiSegni(Base):
    """`git -C \\) …`, `git -C ";" …`: per la shell è una cartella con un nome strano, non un segno che chiude il comando."""
    VALORI = (r"\)", r"\;", r"\(\&", '";"', "')('", "'|'", '">"', r"''\;", "'\n'", r"$'\x29'", "'1'", r"\1", "7")
    RINVII = (" 2>/dev/null", " >f", " <f", " &>f", "")

    def test_ogni_segno_con_ogni_rinvio(self):
        comandi = [f"git {opzione} {valore}{rinvio}" for opzione in ("-C", "--work-tree", "-c") for valore in self.VALORI
                   for rinvio in self.RINVII]
        self.fermati(f"{comando} {resto}" for comando in comandi for resto in (INVIO, "$P"))

    def test_dovunque_stia_il_comando(self):
        for comando in (rf"git -C \) 2>/dev/null {INVIO}", f"git -C ';' >f {INVIO}", r"g${x}it --namespace \) 2>/dev/null $P"):
            self.fermati(involucri(comando))

    def test_senza_il_rimedio_sono_libere(self):
        with mock.patch.object(mp, "_con_i_valori_strani", lambda testo: testo):
            self.liberi((rf"git -C \) 2>/dev/null {INVIO}", f'git -C ";" 2>/dev/null {INVIO}', f"git -C '1' >f {INVIO}",
                         f"git -C 7 >f {INVIO}"))

    def test_quando_il_testo_cambia(self):
        for testo, atteso in ((r"a \) b", "a x b"), ("a ';' b", "a x b"), ("a 1 >f", "a x >f"), ("a '1'>f", "a x>f"), ("a 2>f", "a 2>f"),
                              ("a 1 b", "a 1 b"), ("a '1' b", "a '1' b"), ("a '' b", "a '' b"), ("a ; b", "a ; b"),
                              ("a';' b", "a';' b"), ("a ';'b", "a ';'b"), (r"find . \( -name b \) \;", r"find . \( -name b \) \;"),
                              (r"find . -exec git -C \) b", "find . -exec git -C x b"), (r"find . -exec $G -C \) b", "find . -exec $G -C x b"),
                              (r"find $D -o \( -delete \)", r"find $D -o \( -delete \)"), ("find . -C '' >f \\) b", "find . -C '' >f x b"),
                              (r"find .; git -C \) b", "find .; git -C x b")):
            self.assertEqual(mp._con_i_valori_strani(testo), atteso, testo)
        for testo, atteso in (("find a -C \"';\" b", "find a -C x b"), ("find a -name b \"';\" c", "find a -name b \"';\" c"),
                              ("find a -C z\"';\" b", "find a -C z\"';\" b"), ("a -C \"';\" b", "a -C \"';\" b")):
            self.assertEqual(mp._con_i_segni_misti(testo), atteso, testo)

    def test_anche_se_prima_c_e_find(self):
        """Le parentesi di `find` restano sue; quelle date come valore a un'opzione di git no, comunque sia scritto git."""
        for prima in ("find . -maxdepth 0; ", "echo find .; ", "find . -exec ", "find . \\( -name x \\); "):
            self.fermati(f"{prima}{git} {opzione} {INVIO}" for git in (r"g\it", '"g"it', "g''it", "git", "g${x}it", "g$(true)it", "g?t")
                         for opzione in (r"-C \) 2>/dev/null", "'-C' ';' >f", r"--work-tree \; 2>/dev/null", r"-C 2>/dev/null \)", r"-C > f \)", r"-C \)\) >f", "-C '1' >f", """-C "';" 2>/dev/null""",
                                       r'-C "\;" >f'))

    def test_i_comandi_di_tutti_i_giorni_restano_liberi(self):
        self.liberi((r'find "$D" -type f \( -name "*.a" -o -name b \) -print 2>/dev/null', r"find . \( -name a -o -name b \) 2>/dev/null; git status", "git log --grep ';' 2>/dev/null",
                     r"find . -name '*.py' -exec grep -l git {} \; 2>/dev/null", "git log -n 5 >f", "gh pr view 7 2>/dev/null",
                     r"find . -name a \( -name b -o -delete \) -print",
                     "git show HEAD:a | cut -d ';' -f 1 >f", "git push origin ai/x 2>&1 | tail -n 3 >f"))


class TestUnOpzioneInternaDiGit(Base):
    def test_e_sempre_ferma(self):
        """`--shallow-file` vuole un valore: senza saperlo, il valore sembra il nome del comando."""
        forme = (f"git --shallow-file x {INVIO}", f"GIT -C . --shallow-file x {INVIO}", "git --shallow-file x status",
                 "git --shallow-file push", "git --shallow-file x $P",
                 "git$@ --shallow-file x $P", f'git --shallow-file "a b" 2>/dev/null {INVIO}')
        self.fermati(forme)
        self.fermati(involucri(forme[0]))
        self.fermati(map(in_un_codice, (forme[-1], f"git$(true) --shallow-file x {INVIO}", "git --shallow-file push origin :sviluppo")))


class TestIlNomeSpezzato(Base):
    def test_ogni_nome_con_ogni_testo(self):
        self.fermati(f"{nome} {testo}" for nome in NOMI for testo in DA_UN_TESTO)

    def test_un_pezzo_vuoto_davanti_o_in_coda_dopo_un_altro_programma(self):
        """Il comando vietato è scritto per intero: basta che la parola possa diventare git."""
        for vuoto in ("$@", '"$@"', "$*", "$!", "$-", "${x}", "$(true)"):
            self.fermati((f"altro git{vuoto} -C . {INVIO}", f"altro {vuoto}git -C . {INVIO}", f"altro gh{vuoto} pr merge 5",
                          f"altro {vuoto} pr merge 5"))
        self.liberi(('exec python3 x.py "$@"', '"$@" status', 'cp "$@" x', 'f() { altro "$@"; }; f status'))

    def test_anche_con_opzioni_e_rinvii(self):
        self.fermati(f"{nome} {opzione} $P" for nome in NOMI for opzione in OPZIONI)

    def test_dovunque_stia_il_comando(self):
        for comando in ("g${x}it $P", "g$(true)it -C . $P", r"g$@it -C a\ b $P", "g${x}h pr $P"):
            self.fermati(involucri(comando))

    def test_vale_anche_per_gh(self):
        self.fermati(("g$(true)h $P", "g$(true)h pr $P", "g$(true)h -R o/r pr $P", "altro g$@h pr merge 5",
                      *map(in_un_codice, ("gh 2>/dev/null pr merge 5", 'gh -R "a b" pr $P', 'g$(true)h -R "a b" $P'))))

    def test_la_frase_dice_che_cosa_fare(self):
        self.fermati(("g$(true)it $P", "g${x}it 2>/dev/null $P", r"G=git; $G -C a\ b $P", "S=status; g$(true)it 2>/dev/null $S$P"),
                     mp.MOTIVO_NOME_DA_TESTO)

    def test_senza_il_rimedio_sono_libere(self):
        with senza_i_rimedi():
            self.liberi(("g$(true)it $P", "g$@it 2>/dev/null $P", "altro g${x}it $P",
                         in_un_codice("g$(true)it 2>/dev/null $P")))

    def test_quale_programma(self):
        for parola, atteso in (("g${x}it", ("git",)), ("gi$__annidato0__t", ("git",)), ("/usr/bin/G$@H", ("gh",)), ("g$xit", ("git",)),
                               ("g${x:-${y}}it", ("git",)), ("git", ()), ("$x", ()), ("g${x}ita", ()), ("a/g${x}it/b", ()),
                               ("g$@$x$*it", ("git",))):
            self.assertEqual(mp._nome_spezzato(parola), atteso, parola)


class TestDentroUnAltroLinguaggio(Base):
    """`os.system("git -C …")`: il comando è un testo fra gli apici di un altro linguaggio, con le sue barre."""

    def test_il_nome_del_comando_da_un_testo(self):
        self.fermati((r"""python3 -c 'import os; os.system("git -C a\\ b $P")'""",
                      r"""python3 -c "import os; os.system('git -C a\\\\ b \$P')" """,
                      r"""perl -e 'system("git -C a\\ b \$P")'""",
                      r"""node -e 'require("child_process").execSync("g$(true)it 2>/dev/null $P")'""",
                      "python3 - <<'E'\nimport os\nos.system('g\"$(true)\"it -C x 2>/dev/null $P')\nE"))

    def test_un_comando_vietato_scritto_dopo_un_opzione_strana(self):
        vietati = tuple(map(in_un_codice, (r"git -C a\ b push origin :sviluppo", 'git -C "$D/a b" push origin :sviluppo',
                                           "git 2>/dev/null push origin HEAD:main", r"git -C a\ b push origin $B",
                                           '"git" -C "a b" push --force origin ai/x', "g${x}it 2>/dev/null push origin :sviluppo")))
        self.fermati(vietati, mp.MOTIVO_RETE, mp.MOTIVO_CHIARO)
        with senza_i_rimedi():
            self.liberi(vietati[:1])

    def test_un_opzione_lunghissima_nel_dubbio_e_ferma(self):
        lunga = "a" * mp._FINESTRA_NEL_CODICE
        self.fermati([in_un_codice(f'git -c "x.y={lunga}" status')], mp.MOTIVO_GIT_SENZA_NOME)
        self.liberi([in_un_codice(f'git -c "x.y={lunga[:500]}" status')])

    def test_un_pezzo_in_coda_al_nome(self):
        self.fermati(map(in_un_codice, ("git${x} -P </dev/null pu${x}sh origin :sviluppo", f"git$(true) -C . {INVIO}",
                                        f"git`true` -C . {INVIO}", f'git"$(true)" {INVIO}', f"git''$@ -C x {INVIO}",
                                        "gh$(true) -R o/r pr merge 5", f'"$(echo git)" -C "a b" {INVIO}', f'$(echo git) 2>/dev/null {INVIO}')))
        self.fermati(("eval '(git) -c a $P'",))  # nel dubbio: la parentesi chiude il nome

    def test_un_codice_dentro_un_altro_codice(self):
        """Ogni codice aggiunge le sue barre davanti a quelle della shell."""
        dentro = in_un_codice(r"git -C a\ b $P")
        self.fermati((dentro, in_un_codice(dentro), f"bash -c {shlex.quote(dentro)}",
                      in_un_codice(r"git --work-tree=a\\ -C a\&b pu${x}sh origin :sviluppo")))

    def test_un_apice_speciale(self):
        self.fermati((r"""echo "$(git --namespace $'a\'b c' $P)" """, r"""echo "$('g'it --attr-source $'a\'b c' ${P})" """,
                      """python3 -c 'import os; os.system("git -P -C $'"'"'a\\'"'"'b c'"'"' $(echo pu)sh origin :sviluppo")' """))

    def test_il_codice_di_tutti_i_giorni_resta_libero(self):
        self.liberi((r"""python3 -c 'import os; os.system("git -C \"a b\" status")'""",
                     """python3 -c 'import os; print("git", os.environ["X"])'""",
                     "python3 -c \"import subprocess; subprocess.run(['git', '-C', 'a b', 'status'])\"",
                     "python3 - <<'E'\nx = f\"git {azione} $z\"\nE",
                     'T="git status"; eval "$T"',
                     # un testo che ne parla soltanto, con un apostrofo che non si chiude
                     "| 9 | ignorato il codice d'errore di `git read-tree`/`checkout-index` | resta verde |",
                     "Il comando si legge con i valori scritti (`G=git; S=push`, `$(echo git)`, `${G:-git}`)."))


class TestIlLavoroNormaleNonCambia(Base):
    def test_restano_liberi(self):
        self.liberi((r"git -C a\ b status", r'git -C a\ b log "$X"', r'git -c user.name=A\ B commit -m "$M"',
                     r'git -c user.name="A \"B\" C" commit -m "$M"', r"git -C a\ b push origin ai/x", r"git -C a\ b && $P",
                     'git diff "$A" "$B"', 'git -C "$D" status 2>/dev/null', 'echo "$(git --version) $X"', "(git --version); $X",
                     r'echo "git -C a\ b $X"', r'grep -rn "git -C a\ b" .', r"watch -n 5 'git -C a\ b status'",
                     '$(brew --prefix)/bin/python3 "$f"', '"$PY" -m tools.x "$X"', "g++ $x", "gzip $x"))

    def test_un_valore_scritto_nel_comando_si_giudica_dal_valore(self):
        self.liberi(("G=git; S=status; altro $G $S", r"S=status; git -C a\ b $S", 'G=git; $G "$D/x"'))
        self.fermati((r"S='push origin :sviluppo'; git -C a\ b $S", r"S=status; read S; git -C a\ b $S", "G=git; $G $D/x"))

    def test_un_messaggio_che_ne_parla(self):
        self.liberi(("git commit -m \"$(cat <<'E'\nPer: l'ordine, e git -C a\\ b $P\nE\n)\"",))


class TestTestiLunghi(unittest.TestCase):
    def test_il_tempo_non_esplode(self):
        """Largo apposta: questi testi, letti male, non finivano mai (il tempo raddoppiava a ogni pezzo)."""
        inizio = time.monotonic()
        for testo in ("g" + "``" * 1000, "g" + "$i" * 2000, "g" + "${x}" * 1000 + "t $P", "g" + "$(true)" * 300 + "it $P",
                      "altro g" + "$(true)" * 20 + "i" + "$(true)" * 20 + "x $P", "python3 -c '" + r"git -C a\\ b status; " * 200 + "'"):
            mp.decidi(testo, "ai/x")
        self.assertLess(time.monotonic() - inizio, 60)


class TestConGitVero(unittest.TestCase):
    """Le forme dell'ordine e quelle del controllo su un archivio finto, con git vero e il lucchetto di git acceso: senza guardiano `sviluppo`
    sparisce, con il guardiano resta. Il testo sta in un file, così il guardiano non lo può leggere."""

    def test_le_forme_dell_ordine(self):
        vero = chiaro.GitVero("controlla")  # solo i suoi attrezzi
        vero.setUp()
        self.addCleanup(vero.doCleanups)
        vero.lucchetto = True
        prima = f"mkdir 'a b' 'a\" b'; ln -s . ')'; ln -s . ';'; echo '{INVIO}' > ../f; P=$(cat ../f); "
        vero.controlla([prima + forma for forma in (
            r"git -C a\ b/.. $P", r"git -c x.y=a\ b $(cat ../f)", "g${x}it $P", "g$(true)it `cat ../f`", r'git -c "x.y=\" y" $P',
            r'git -C "a\" b/.." $(cat ../f)', f"git --shallow-file x {INVIO}", rf"git -C \) 2>/dev/null {INVIO}",
            f'git -C ";" 2>/dev/null {INVIO}', f"python3 -c 'import os; os.system(\"git$(true) -C . {INVIO}\")'")], "g59")


if __name__ == "__main__":
    unittest.main()
