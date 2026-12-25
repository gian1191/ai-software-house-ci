"""Ordine G59 (sessione L285): il guardiano dei rami principali trova git, e dove comincia il nome del comando, anche quando
il programma o le sue opzioni sono scritti in modo strano.

Le parole si dividono come fa la shell: uno spazio dietro una barra (`-C a\\ b`), un apice dentro altri apici
(`-c "x=\\" y"`), un pezzo vuoto in mezzo al nome (`g${x}it`, `g$(true)it`), un rinvio in mezzo (`2>/dev/null`). Se dopo c'è un
testo che il guardiano non sa leggere, si ferma. Vale anche per un comando scritto dentro un altro linguaggio.
Ordine K98c (sessione L440): i modi rimasti fuori (un codice con gli a capo scritti a lettere, un rinvio in mezzo, un valore scritto
davanti allo stesso comando, un nome con un pezzo attaccato dopo un programma qualunque).
Si chiede solo il giudizio al guardiano; l'ultima classe lancia, in un archivio finto, pochi comandi fissi con git vero.
"""
import re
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
# K98c: spenti tutti insieme, il guardiano giudica come prima dell'ordine (tranne il valore scritto davanti allo stesso comando)
RIMEDI_K98C = {"_rete_con_le_lettere_tradotte": lambda *_: None, "_con_le_lettere_tradotte": lambda testo: testo,
               "_scritto_per_esteso": lambda testo: testo, "_con_un_aggiunta": lambda *_: False, "_dal_valore_di_prima": lambda *_: None,
               "_RINVIO_INTERO": re.compile(r"(?P<resta>(?!))")}
RIMEDI = {"_nome_del_comando_ignoto": lambda *_: "", "_nome_spezzato": lambda *_: (), "_fermo_nel_codice": lambda *_: None, **RIMEDI_K98C}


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


# K98c: il testo di un programma, con le sue virgolette, dato a un linguaggio che lo lancia
LINGUAGGI = {"python": "python3 -c 'import os; os.system(\"%s\")'", "shell=True": "python3 -c 'import subprocess; subprocess.run(\"%s\", shell=True)'",
             "blocco": "python3 - <<'E'\nimport os\nos.system(\"%s\")\nE", "foglio": "cat > x.py <<'E'\nimport os\nos.system(\"%s\")\nE\npython3 x.py",
             "script": "python3 -c 'open(\"x.sh\", \"w\").write(\"%s\")'; sh x.sh", "barra": "echo 'import os; os.system(\"%s\")' | python3",
             "node": "node -e 'require(\"child_process\").execSync(\"%s\")'", "bun": "bun -e 'require(\"child_process\").execSync(\"%s\")'",
             "perl": "perl -e 'system(\"%s\")'", "ruby": "ruby -e 'system(\"%s\")'", "php": "php -r 'system(\"%s\");'",
             "lua": "lua -e 'os.execute(\"%s\")'", "awk": "awk 'BEGIN{system(\"%s\")}'", "psql": "psql -c '\\! %s'"}


class TestUnSegnoScrittoALettere(Base):
    """K98c, nota 1: in un codice l'a capo e la tabulazione si scrivono a lettere, e git comincia subito dopo."""
    A_CAPO = (r"\n", r"\r\n", r"\n\t", r"\x0a", r"\012", r"\u000a", r"\n\n", r"\\n")
    SPAZI = (r"\t", r"\x20", r"\040", r"\u0020", r"\u{20}", r"\x{20}", r"\\t")

    def test_ogni_segno_in_ogni_linguaggio(self):
        for nome, codice in LINGUAGGI.items():
            with self.subTest(linguaggio=nome):
                self.fermati(codice % f"true{segno}git {INVIO}" for segno in self.A_CAPO)
                self.fermati(codice % f"git {INVIO}".replace(" ", segno) for segno in self.SPAZI)
                self.fermati(codice % testo for testo in (rf"\x67it {INVIO}", rf"g\151t {INVIO}", r"cd x\ngh pr merge 5"))

    def test_senza_il_rimedio_sono_libere(self):
        with mock.patch.multiple(mp, **RIMEDI_K98C):
            for nome in ("python", "shell=True", "script", "node", "bun", "perl", "ruby", "psql"):
                self.liberi((LINGUAGGI[nome] % rf"true\ngit {INVIO}", LINGUAGGI[nome] % rf"git\t{INVIO}", LINGUAGGI[nome] % r"cd x\ngit push origin main"))

    def dalla_porta(self, comando):
        """Il giudizio di tutto il guardiano, non solo di `decidi`: prima `da_evento` guarda se il comando lo riguarda."""
        with mock.patch.object(mp.comune, "git", return_value="ai/x"):
            return mp.da_evento({"tool_name": "Bash", "tool_input": {"command": comando}, "cwd": str(Path(__file__).resolve().parent.parent)})

    def test_anche_il_nome_scritto_a_lettere_passa_dalla_porta(self):
        for nome, codice in LINGUAGGI.items():
            for testo in (rf"\x67it {INVIO}", r"g\151t push origin main", r"cd x\n\x67h pr merge 5"):
                with self.subTest(linguaggio=nome, testo=testo):
                    self.assertIsNotNone(self.dalla_porta(codice % testo))
        for libero in (r"printf 'a\x41\n' > f", r"""python3 -c 'print("\x41\tb")'""", LINGUAGGI["python"] % r"\x67it status"):
            self.assertIsNone(self.dalla_porta(libero), libero)

    def test_un_fermo_nuovo_non_ne_nasconde_uno_vecchio(self):
        """Il fermo sul codice tradotto arriva prima di quello sulle cancellazioni senza nomi: non deve prenderne il posto e poi sparire."""
        for cancella in ("setsid find . -delete", "find . -type f -delete"):
            self.assertIsNotNone(self.dalla_porta(cancella), cancella)
            for nome, codice in LINGUAGGI.items():
                for testo in (r"\x67it push origin main", r"g\151t push origin main", r"\x6''7it push origin main"):
                    with self.subTest(linguaggio=nome, testo=testo, cancella=cancella):
                        self.assertIsNotNone(self.dalla_porta(f"{codice % testo}\n{cancella}"))

    def test_insieme_ai_modi_strani_di_scrivere_git(self):
        self.fermati(map(in_un_codice, (r"true\ngit $P", r"true\ngit -C a\ b $P", r"true\ngit$@ -C 7 {n}>f $P", r"cd x\n\"$x\"git -C \) >&1 $P",
                                        rf"true\n$1git -C \) 2>f {INVIO}", rf"git\t-C\ta\ b\t&>f\t{INVIO}", r"true\ngit &>f $P")))
        self.fermati((LINGUAGGI["perl"] % r"true\ngit\$\@ -C . push origin :sviluppo", LINGUAGGI["ruby"] % rf"git -C a\\\x20b {INVIO}",
                      LINGUAGGI["awk"] % r"git${x} -C 7 {n}>f $P", LINGUAGGI["python"] % f"true\\nif true\\nthen g$@it {INVIO}\\nfi",
                      LINGUAGGI["blocco"] % "if true\\nthen git\\\"$x\\\" -c x.y=1 push origin --delete sviluppo\\nfi",
                      LINGUAGGI["python"] % r"altro g$(true)it\t{n}>f `cat f`", LINGUAGGI["perl"] % r"altro\t\$1git \"\$P\" &>f",
                      LINGUAGGI["ruby"] % r"true\n$(true)git\t-C\t7 >f $P", LINGUAGGI["php"] % r"true\nA=1 >f g\\it -C \\) >f \$P",
                      LINGUAGGI["bun"] % r"2>&1 g${x}it >f `cat f`"))

    def test_dovunque_stia_il_codice(self):
        for nome in ("python", "node"):
            self.fermati(involucri(LINGUAGGI[nome] % rf"true\ngit {INVIO}"))

    def test_come_si_traduce(self):
        for testo, atteso in ((r"a\nb", "a\nb"), (r"a\tb", "a\tb"), (r"a\rb", "a\nb"), (r"a\\nb", "a\nb"), (r"a\\\x20b", r"a\ b"), (r"\x67\151t", "git"),
                              (r"\u0067\u{69}\U00000074", "git"), (r"\x0d\x09", "\n\t"), (r"\@", "@"), (r"\x01\x7f", r"\x01\x7f"), (r"\d+\s\1", r"\d+\s\1"),
                              ("git status", "git status")):
            self.assertEqual(mp._con_le_lettere_tradotte(testo), atteso, testo)

    def test_i_codici_di_tutti_i_giorni_restano_liberi(self):
        self.liberi((r"""python3 -c 'print("a\n\tgit status")'""", r"""python3 -c 'import sys; print(sys.stdin.read().split("\n"))' < f; git log -1""",
                     "python3 - <<'E'\nt = t.replace(\"a\\n\", \"b\\t\")\nE\ngit add a.md && git commit -m 'Per: x' && git push -u origin ai/x",
                     r"""node -e 'require("child_process").execSync("npm test\ngit status")'""", "gh run list | awk '{print $1}' | head -3; git status",
                     r"""awk 'BEGIN{while(("git log --oneline" | getline l) > 0) printf "%s\n", l}'""", r"git log --format='%h%x09%s\n'",
                     r"printf 'a\nb\n' > f; git add f", r"sed -i 's/\n/\t/' f; git diff --stat", "php -r 'echo shell_exec(\"git status\");'",
                     r"git commit -m 'Per: a capo\ngit push origin main'", "bun run build && git add x && git commit -m x",
                     "awk '{print $1}' f; echo \"mai git push origin main\"", r"git commit -m 'Per: a\ngit $X'", r"printf 'a\ngit $X\n' > f"))


def porta_di_prima(comando):
    """`_forse_interessa` com'era: nel testo con i segni tradotti cercava le parole, non i pezzi variabili."""
    unito = re.sub("[\"']", "", mp._righe_incollate(comando))
    pulito = f"{unito}\n{mp._con_le_lettere_tradotte(unito)}".replace("\\", "").lower()
    return any(p in pulito for p in ("git", "gh", "hook")) or mp._DINAMICO.search(comando) is not None


def solo_il_primo(giudizi, pezzi):
    """`_solo_senza_nomi` com'era: guardava solo il primo fermo."""
    primo = next(giudizi, None)
    return primo if primo and (pezzi > 1 or primo[1].startswith(mp.MOTIVO_SENZA_NOMI)) else None


# i due ripari, spenti uno per volta: quello che guarda tutti i giudizi, e la domanda sola fra la porta e la rete
SENZA_TUTTI_I_GIUDIZI = {"_solo_senza_nomi": solo_il_primo}
SENZA_LA_DOMANDA_SOLA = {"_forse_interessa": porta_di_prima, "_ne_parla": lambda testo: True}


class TestUnFermoNonNeCopreUnAltro(unittest.TestCase):
    """K98c, dalla porta vera (`da_evento`): una cancellazione senza nomi resta ferma anche se un'altra regola ferma prima lo stesso
    comando. Due ripari, e ognuno basta da solo: `_solo_senza_nomi` guarda tutti i giudizi, non solo il primo; la porta e la rete
    sui segni scritti a lettere fanno la stessa domanda (`_ne_parla`)."""
    CANCELLA = ("setsid find . -delete", "zz find . -type f -delete", "zz -n 3 find tools -delete")
    CODICI = ("""python3 -c 'import os; os.system("%s")'""", """python3 -c 'print("%s")'""", """node -e 'x("%s")'""", "bash -c '%s'")
    # dentro un codice, senza nominare git: un nome corto dopo un a capo a lettere, il dollaro a lettere, la barra a lettere
    A_LETTERE = (r"true\nalias l=ls", r"\x24G \x24P", r"\x5cx67it\nalias l=ls", r"\x5cx24G\nalias l=ls", r"x\nalias g=ls\ng")
    # senza segni a lettere: una regola di sempre che ferma prima di quella sulle cancellazioni
    DI_SEMPRE = ("alias l=ls; bash x.sh", "bash -c 'alias l=ls'", "printf 'alias l=ls' | sh", "sh -c 'alias a=b; a'", """node -e 'x("alias l=ls")'""")

    def dalla_porta(self, comando):
        with mock.patch.object(mp.comune, "git", return_value="ai/x"):
            return mp.da_evento({"tool_name": "Bash", "tool_input": {"command": comando}, "cwd": str(Path(__file__).resolve().parent.parent)})

    def con_una_cancellazione(self, altri):
        for altro in altri:
            for cancella in self.CANCELLA:
                yield from (f"{altro}; {cancella}", f"{cancella}\n{altro}")

    def a_lettere(self):
        return self.con_una_cancellazione(codice % testo for codice in self.CODICI for testo in self.A_LETTERE)

    def test_un_fermo_sul_codice_tradotto_non_copre_la_cancellazione(self):
        for cancella in self.CANCELLA:
            self.assertTrue(self.dalla_porta(cancella)[1].startswith(mp.MOTIVO_SENZA_NOMI), cancella)
        for comando in self.a_lettere():
            with self.subTest(comando=comando):
                self.assertIsNotNone(self.dalla_porta(comando))

    def test_ogni_riparo_basta_da_solo(self):
        for spento in (SENZA_TUTTI_I_GIUDIZI, SENZA_LA_DOMANDA_SOLA):
            with mock.patch.multiple(mp, **spento):
                for comando in self.a_lettere():
                    with self.subTest(spento=sorted(spento), comando=comando):
                        self.assertIsNotNone(self.dalla_porta(comando))

    def test_senza_i_due_ripari_passano(self):
        with mock.patch.multiple(mp, **SENZA_TUTTI_I_GIUDIZI, **SENZA_LA_DOMANDA_SOLA):
            for comando in self.a_lettere():
                with self.subTest(comando=comando):
                    self.assertIsNone(self.dalla_porta(comando))

    def test_neanche_una_regola_di_sempre_la_copre(self):
        for comando in self.con_una_cancellazione(self.DI_SEMPRE):
            with self.subTest(comando=comando):
                self.assertTrue(self.dalla_porta(comando)[1].startswith(mp.MOTIVO_SENZA_NOMI))
                with mock.patch.multiple(mp, **SENZA_TUTTI_I_GIUDIZI):
                    self.assertIsNone(self.dalla_porta(comando))

    def test_la_porta_legge_anche_i_pezzi_variabili_scritti_a_lettere(self):
        fermi = [codice % r"\x24G \x24P" for codice in self.CODICI] + [r"printf '\044x y' | sh", r"printf '\x7ba,b} c' | sh"]
        for comando in fermi:
            with self.subTest(comando=comando):
                self.assertIsNotNone(self.dalla_porta(comando))
                with mock.patch.multiple(mp, **SENZA_LA_DOMANDA_SOLA):
                    self.assertIsNone(self.dalla_porta(comando))

    def test_la_porta_e_il_giudizio_dicono_la_stessa_cosa(self):
        """La rete sui segni a lettere tace se il testo non ne parla: `decidi` non promette un fermo che la porta poi non dà."""
        codici = [codice % testo for codice in self.CODICI for testo in (*self.A_LETTERE, r"\x67it push origin main", r"a\tb")]
        for comando in codici:
            with self.subTest(comando=comando):
                self.assertEqual(mp.decidi(comando, "ai/x") is None, self.dalla_porta(comando) is None)
        with mock.patch.multiple(mp, **SENZA_LA_DOMANDA_SOLA):
            diversi = [c for c in codici if (mp.decidi(c, "ai/x") is None) != (self.dalla_porta(c) is None)]
        self.assertGreater(len(diversi), 4, diversi)

    def test_il_giudizio_resta_il_primo_fermo(self):
        """`decidi` prende il primo dei `_giudizi` e non calcola gli altri; la porta va avanti solo se quel primo non le basta."""
        with mock.patch.object(mp, "_rete_con_le_lettere_tradotte", side_effect=AssertionError("non serviva")):
            self.assertIsNotNone(mp.decidi("git push origin main", "ai/x"))
            self.assertTrue(self.dalla_porta("find . -delete")[1].startswith(mp.MOTIVO_SENZA_NOMI))
        for comando in ("git push origin main", "git status", "alias l=ls; bash x.sh", r"""python3 -c 'print("\x24G \x24P")'"""):
            self.assertEqual(mp.decidi(comando, "ai/x"), next(mp._giudizi(comando, "ai/x", None, None), None), comando)

    def test_la_porta_legge_il_nome_come_prima(self):
        """Il nome scritto con una barra, su due righe o con le virgolette in mezzo, fuori e dentro un codice: la porta lo riconosce."""
        for comando in ("gi\\\nt push origin main", "g\\\nh pr merge 5", r"gi\t push origin main", r"g\it push origin main", r"g\h pr merge 5",
                        "g''it push origin main", r"""python3 -c 'import os; os.system("true\ng\"\"it push origin main")'""",
                        r"""python3 -c 'import os; os.system("true\ng\\it push origin main")'""", r"""ruby -e 'system("true\n\x67\"\"it push origin main")'"""):
            with self.subTest(comando=comando):
                self.assertIsNotNone(self.dalla_porta(comando))

    def test_con_due_cancellazioni_vale_ogni_fermo(self):
        for comando in ("alias l=ls; bash x.sh; ls | xargs wc -l; ls | xargs echo", "find a -name x -delete; find b -name y -delete; alias l=ls; bash x.sh"):
            with self.subTest(comando=comando):
                self.assertFalse(self.dalla_porta(comando)[1].startswith(mp.MOTIVO_SENZA_NOMI))

    def test_senza_cancellazioni_resta_libero_come_prima(self):
        liberi = (*self.DI_SEMPRE, "alias l=ls; bash x.sh; ls | xargs wc -l", """python3 -c 'print("true\\nalias l=ls")'""",
                  r"""python3 -c 'print("costa 5\x24")'""", r"printf 'totale: 5\044\n' > f", r"sed 's/\x24/x/' f", r"""awk 'BEGIN{printf "\x24%d\n", 5}'""",
                  r"""python3 -c 'import subprocess; subprocess.run("echo \x24HOME", shell=True)'""", r"""node -e 'console.log("a\x5bb\x5d")'""",
                  r"printf '\x2a\x2a grassetto \x2a\x2a\n' >> nota.md", r"""python3 -c 'import re; print(re.sub("\x5b0-9\x5d+", "", "a1"))'""")
        for comando in liberi:
            with self.subTest(comando=comando):
                self.assertIsNone(self.dalla_porta(comando))


class TestUnRinvioInMezzo(Base):
    """K98c, nota 2 e limite 2: un rinvio fra il programma e il nome del comando, che la shell toglie."""
    RINVII = ("2>/dev/null", ">&1", "2>&1", ">f", "> f", "<f", "&>f", ">|f", "3>&-", "<<<x", '>"$f"', ">'a b'", r">a\ b", "{n}>f", "<<<'a' >f", ">$(f)", ">`f`")

    def test_il_programma_in_una_variabile(self):
        for programma in ("$G", '"$G"', "${G}", "$(cat f)", "x; $G", "if $G"):
            self.fermati((f"{programma} {rinvio} {testo}" for rinvio in self.RINVII for testo in ("$P", '"$P"')), mp.MOTIVO_NOME_DA_TESTO,
                         mp.MOTIVO_CHIARO, mp.MOTIVO_GIT_SENZA_NOME)
        self.fermati(map(in_un_codice, ("$G 2>/dev/null $P", r"true\n$G >&1 $P")))
        self.fermati(("bash -c '$G 2>/dev/null $P'", "eval '$G' '>f' '$P'"))

    def test_senza_il_rimedio_sono_libere(self):
        with mock.patch.multiple(mp, **RIMEDI_K98C):
            self.liberi(("$G 2>/dev/null $P", "$1git >f $P", "git${x} {n}</dev/null $P"))

    def test_dopo_un_programma_che_lancia(self):
        self.fermati(f"{lancia} {rinvio} {testo}" for lancia in ("nice -n 5", "timeout 5", "env A=1", "setsid", "nohup") for rinvio in self.RINVII
                     for testo in (f"git {INVIO}", "git $P", "git${x} $P", "$1git $P", '"$x"git $P'))

    def test_i_rinvii_di_tutti_i_giorni_restano_liberi(self):
        self.liberi(('"$PY" "$D/x.py" 2>/dev/null', '"$PY" 2>/dev/null "$D/x.py"', '"$PY" -m pytest "$F" 2>&1 | tail -3', "$CMD >f 2>&1", "$CMD 2>/dev/null status",
                     "$CMD <(true) x", "$CMD <($P) x", "(git status) 2>/dev/null", "$CMD '>' \"a > b\" x", "exec {n}>f; git status"))


class TestUnValoreScrittoDavanti(Base):
    """K98c, nota 3: `P=log git $P`: la shell mette il valore che `$P` aveva prima, non quello scritto davanti allo stesso comando."""

    def test_non_conta(self):
        self.fermati(rf"{davanti} {git} -C a\ b $P" for davanti in ("P=", "P=status", "P='log -1'", "P=status; P=log", "A=1 P=log", "env P=log", "P=log env")
                     for git in ("git", "g${x}it"))
        self.fermati(involucri(r"P=status git -C a\ b $P"))

    def test_quello_scritto_prima_conta(self):
        self.liberi((r"P=status; git -C a\ b $P", r"P='log -1'; git -C a\ b $P", r"P=status; A=1 git -C a\ b $P", r"P=1 git -C a\ b status", 'D=x git -C "$D" status'))


class TestUnPezzoAttaccatoAlNome(Base):
    """K98c, nota 4 e limite 1: git scritto per intero con un pezzo attaccato, dopo un programma qualunque."""
    NOMI = ("git${x}", "${x}git", "$1git", '"$x"git', "git$(true)", "$(true)git", "/usr/bin/git$@", "git$1", "gh${x}", '"$x"gh')

    def test_dopo_un_programma_qualunque(self):
        self.fermati(f"{davanti}{nome} {testo}" for davanti in ("", "altro ", "setsid ", "setsid -w ", "stdbuf -o 0 ", "chrt 1 ", "a; ") for nome in self.NOMI
                     for testo in ("$P", ">f $P", "2>/dev/null $(cat f)", "{n}</dev/null $P", "-R 7 >f $P" if "gh" in nome else "-C 7 >f $P"))

    def test_senza_il_rimedio_sono_libere(self):
        with mock.patch.multiple(mp, **RIMEDI_K98C):
            self.liberi(("altro git${x} $P", "setsid git${x} $P", "altro ${x}git >f $P", 'altro "$x"git >f $P'))

    def test_i_comandi_di_tutti_i_giorni_restano_liberi(self):
        self.liberi(('altro git${x} "$D/x"', "docker build -t git$V .", "echo git$x $y", "grep git$x $y", "altro x$1git status", "altro digit$x $y", "altro git.$x $y"))

    def test_come_si_scrive_per_esteso(self):
        for testo, atteso in (('"$x"git a', '"${x}"git a'), ("$1git a", "${1}git a"), ('$1"g"it', '${1}"g"it'), ('"$x"altro', '"$x"altro'), ("$x git", "$x git"),
                              ("$1 git", "$1 git"), ("a {n}>f b", "a >f b"), ("a {n} >f", "a {n} >f"), ("a{n}>f", "a{n}>f"), ("{1}>f", "{1}>f")):
            self.assertEqual(mp._scritto_per_esteso(testo), atteso, testo)

    def test_troppi_nel_dubbio_sono_fermi(self):
        """Ogni nome in più rilegge tutto il comando: oltre un tetto non si legge, si ferma."""
        self.fermati(("altro " + '"$x"git status; ' * (mp._TETTO_ATTACCATI + 1), "python3 -c '" + r"\ngit status " * 1500 + "'"), mp.MOTIVO_CHIARO)
        self.liberi(('"$x"git status; ' * 3, "python3 -c '" + r"\ngit status " * 20 + "'"))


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
        # K98c: solo comandi fissi, scelti a mano
        vero.controlla([prima + forma for forma in (
            LINGUAGGI["python"] % rf"true\ngit {INVIO}", LINGUAGGI["python"] % rf"git\t{INVIO}",
            "$(echo git) 2>/dev/null $(cat ../f)", "export P; P=status git -C . $P", "env git${x} 2>/dev/null $P")], "k98c")


if __name__ == "__main__":
    unittest.main()
