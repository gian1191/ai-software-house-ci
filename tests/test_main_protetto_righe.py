"""Ordine G89 (sessione L307): il guardiano dei rami principali legge i comandi scritti su più righe come la shell.

Una barra rovescia a fine riga (anche con il ritorno del carrello prima dell'a capo) fa incollare le due righe:
`git \\⏎push` per la shell è `git push`. Il guardiano giudica il comando com'è scritto e anche con le righe incollate,
e lo ferma se lo ferma una delle due letture.

Qui: ogni comando vietato con la continuazione in quattro punti (fra programma e sottocomando, in mezzo al nome del
programma, in mezzo al sottocomando, in mezzo al nome del ramo o del bersaglio), sui tre rami, da solo e dentro un
esecutore; la prova rossa togliendo il rimedio; i comandi di tutti i giorni su più righe, che restano liberi; e la
prova con le shell vere e un comando innocuo (`printf`), che mostra che la shell incolla: nessun git, nessun invio.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

RAMI = ("ai/x", "main", "sviluppo")
CONTINUE = ("\\\n", "\\\r\n")
P = "pu" + "sh"

# i comandi vietati: (comando, la parola del ramo o del bersaglio)
VIETATI = (
    (f"git {P} origin HEAD:main", "HEAD:main"),
    (f"git {P} --force origin ai/x", "--force"),
    (f"git {P} origin --delete main", "main"),
    ("git branch -D main", "main"),
    ("git commit --no-verify -m x", "--no-verify"),
    ("git config core.hooksPath /tmp/g", "core.hooksPath"),
    ("git update-ref refs/heads/main HEAD", "refs/heads/main"),
    ("gh pr merge 5 --merge", "--merge"),
    ("gh api -X DELETE repos/o/r/git/refs/heads/main", "repos/o/r/git/refs/heads/main"),
    ("gh alias set m 'pr merge'", "set"),
)


def _in_mezzo(parola, b):
    meta = max(1, len(parola) // 2)
    return parola[:meta] + b + parola[meta:]


def forme(comando, bersaglio, b):
    """Il comando con la continuazione `b` nei quattro punti (e prima dello spazio dopo il programma)."""
    parole = comando.split(" ")
    programma, sotto, resto = parole[0], parole[1], " ".join(parole[2:])
    return (
        f"{programma} {b}{sotto} {resto}",
        f"{programma}{b} {sotto} {resto}",
        f"{_in_mezzo(programma, b)} {sotto} {resto}",
        f"{programma} {_in_mezzo(sotto, b)} {resto}",
        comando.replace(bersaglio, _in_mezzo(bersaglio, b), 1),
    )


# il commit (anche senza controlli) questo guardiano lo ferma in main: nel ramo di una sessione e nella copia locale
# di sviluppo è libero, com'era già prima (in sviluppo si entra con l'invio, che è fermo)
SOLO_IN_MAIN = ("git commit --no-verify -m x",)


def tutte_le_forme(ramo="main"):
    return [f for comando, bersaglio in VIETATI for b in CONTINUE for f in forme(comando, bersaglio, b)
            if ramo == "main" or comando not in SOLO_IN_MAIN]


def esecutori(forma):
    q = shlex.quote(forma)
    return (f"bash -c {q}", f"sh -c {q}", f"eval {q}", f"echo {q} | bash",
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


class TestComandiVietatiSuDueRighe(Base):
    def test_da_soli_sui_tre_rami(self):
        for ramo in RAMI:
            self.fermati(tutte_le_forme(ramo), rami=(ramo,))

    def test_dentro_un_esecutore(self):
        for ramo in RAMI:
            for forma in tutte_le_forme(ramo):
                self.fermati(esecutori(forma), rami=(ramo,))

    def test_dentro_un_altro_comando(self):
        b = "\\\n"
        self.fermati((f"cd .. && git {b}{P} origin HEAD:main", f"true; gi{b}t {P} origin HEAD:main",
                      f"env git {P} origin HEAD:ma{b}in", f"(git {P} origin {b}HEAD:main)",
                      f"if true; then git {b}{P} origin HEAD:main; fi"))

    def test_dall_evento(self):
        # il guardiano parte dall'evento: anche `gi\⏎t` (dove `git` non si legge finché le righe non si incollano)
        for forma in tutte_le_forme("ai/x"):
            evento = {"tool_name": "Bash", "tool_input": {"command": forma}, "cwd": "."}
            with self.subTest(forma=forma), mock.patch.object(mp.comune, "git", lambda *a: "ai/x"):
                risposta = mp.da_evento(json.loads(json.dumps(evento)))
                self.assertIsNotNone(risposta, forma)
                self.assertEqual(risposta[0], "blocca", forma)

    def test_senza_il_rimedio_molte_passano(self):
        # rossa togliendo il rimedio: senza le righe incollate, le forme della nota tornano libere
        spente = {"_righe_incollate": lambda comando: comando, "_righe_da_incollare": lambda comando: []}
        with mock.patch.multiple(mp, **spente):
            liberi = [f for f in tutte_le_forme("ai/x") if mp.decidi(f, "ai/x") is None]
        self.assertGreaterEqual(len(liberi), len(tutte_le_forme("ai/x")) // 2, liberi)
        b = "\\\n"
        with mock.patch.multiple(mp, **spente):
            for forma in (f"git {b}{P} origin HEAD:main", f"gi{b}t {P} origin HEAD:main",
                          f"git pu{b}sh origin HEAD:main", f"git {P} origin HEAD:ma{b}in"):
                self.assertIsNone(mp.decidi(forma, "ai/x"), forma)

    def test_il_pezzo_piccolo(self):
        self.assertEqual(mp._righe_incollate(f"gi\\\nt {P}"), f"git {P}")
        self.assertEqual(mp._righe_incollate(f"git \\\r\n{P}"), f"git {P}")
        self.assertEqual(mp._righe_incollate("a\nb"), "a\nb")  # un a capo senza barra resta
        self.assertEqual(mp._righe_incollate("'a\\\nb'"), "'ab'")  # fra apici la shell non incolla: nel dubbio sì


class TestComandiDiTuttiIGiorniSuPiuRighe(Base):
    # in main ogni commit è fermo già da solo: i comandi di tutti i giorni si provano negli altri due rami
    def test_restano_liberi(self):
        b = "\\\n"
        self.liberi((
            f"git commit -m 'Per: una cosa' {b}  -m 'seconda riga del messaggio' {b}  -m 'terza riga'",
            f"git commit {b}  -m \"Per: un messaggio lungo\"",
            f"gh api repos/o/r/pulls {b}  -f title='Per: x' {b}  -f head=ai/x {b}  -f base=sviluppo",
            f"gh pr create --draft {b}  --base sviluppo {b}  --title 'Per: x' {b}  --body-file corpo.md",
            f"for f in a b; do {b}  git add \"$f\"; {b}done",
            f"git {P} origin {b}ai/x",
            f"git log --oneline {b}  -5",
            f"python3 -m unittest {b}  tests.test_main_protetto_righe",
        ), rami=("ai/x", "sviluppo"))
        self.liberi((
            f"gh api repos/o/r/pulls {b}  -f title='Per: x' {b}  -f head=ai/x {b}  -f base=sviluppo",
            f"for f in a b; do {b}  git add \"$f\"; {b}done",
            f"git {P} origin {b}ai/x",
            f"git log --oneline {b}  -5",
        ), rami=("main",))


class TestLaShellIncollaDavvero(unittest.TestCase):
    """Con le shell vere e `printf` (innocuo): la barra a fine riga incolla le righe. Nessun git, nessun invio."""

    def _shell(self, shell, testo):
        fuori = subprocess.run([shell, "-c", testo], capture_output=True, text=True, timeout=30,
                               env={**os.environ, "LC_ALL": "C"})
        return fuori.stdout

    def test_le_shell_incollano(self):
        shell_vere = [s for s in ("bash", "zsh", "sh", "dash") if shutil.which(s)]
        self.assertTrue(shell_vere)
        for shell in shell_vere:
            with self.subTest(shell=shell):
                self.assertEqual(self._shell(shell, "printf '[%s]' gi\\\nt pu\\\nsh ma\\\nin"), "[git][push][main]")
                self.assertEqual(self._shell(shell, "printf '[%s]' a \\\nb"), "[a][b]")
                self.assertEqual(self._shell(shell, "prin\\\ntf '[%s]' x"), "[x]")
                self.assertEqual(self._shell(shell, "printf '[%s]' 'a\\\nb'"), "[a\\\nb]")  # fra apici no


if __name__ == "__main__":
    unittest.main()
