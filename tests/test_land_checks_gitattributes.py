"""G15: il foglietto «.gitattributes» del lavoro non può nascondere righe nuove ai controlli.

Con `*.py -diff` (o `binary`) git mostra i file Python come «Binary files … differ» e un `git diff -U0`
normale non dà nessuna riga nuova: i controlli guardavano una pagina bianca e dicevano «tutto bene».
Qui git è vero, in un progetto finto.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from tools import copertura_righe_nuove, land_checks, riferimento_git, sonar_copertura

AMBIENTE_GIT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
# Una riga che viola una regola di land_checks (indirizzo http:// scritto nel codice).
RIGA_CATTIVA = 'INDIRIZZO = "http' + '://esterno.invalid/x"\n'


def run(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env={**os.environ, **AMBIENTE_GIT})


class ProgettoFinto(unittest.TestCase):
    """Base con un foglietto che già nasconde i .py; il lavoro aggiunge codice su un ramo."""

    FOGLIETTO = "*.py -diff\n"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        run(self.root, "init", "-q", "-b", "main")
        (self.root / "tools").mkdir()
        (self.root / "tools" / "vecchio.py").write_text("A = 1\n")
        (self.root / ".gitattributes").write_text(self.FOGLIETTO)
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "base")
        run(self.root, "checkout", "-q", "-b", "tema")
        cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, cwd)

    def lavoro(self, file: dict[str, str]) -> None:
        for nome, testo in file.items():
            (self.root / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.root / nome).write_text(testo)
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "tema")

    def controlla(self) -> tuple[int, str]:
        out = StringIO()
        with redirect_stdout(out):
            codice = land_checks.main("main")
        return codice, out.getvalue()


class RigheNascosteSiVedono(ProgettoFinto):
    def test_git_da_solo_non_mostra_le_righe(self):
        """Il trucco esiste davvero: senza --text git dice solo «Binary files … differ»."""
        self.lavoro({"tools/nuovo.py": RIGA_CATTIVA})
        diff = subprocess.run(["git", "diff", "-U0", "main...HEAD"], capture_output=True, text=True, check=True).stdout
        self.assertIn("Binary files", diff)
        self.assertNotIn("esterno.invalid", diff)

    def test_added_lines_vede_la_riga_e_il_controllo_esce_con_1(self):
        self.lavoro({"tools/nuovo.py": RIGA_CATTIVA})
        self.assertEqual(land_checks.added_lines("main"), {"tools/nuovo.py": {1: RIGA_CATTIVA.rstrip("\n")}})
        codice, testo = self.controlla()
        self.assertEqual(codice, 1, testo)
        self.assertIn("tools/nuovo.py:1", testo)

    def test_sonar_copertura_conta_la_riga_nuova(self):
        self.lavoro({"tools/nuovo.py": "def f():\n    return 2\n"})
        self.assertEqual(sonar_copertura.righe_da_coprire(self.root, "main"), {"tools/nuovo.py": {1, 2}})

    def test_copertura_righe_nuove_conta_la_riga_nuova(self):
        self.lavoro({"tools/nuovo.py": "def f():\n    return 2\n"})
        righe = copertura_righe_nuove.righe_nuove(copertura_righe_nuove.diff_rispetto("main"))
        self.assertEqual(righe, {"tools/nuovo.py": {1, 2}})

    def test_diff_testo_mette_sempre_le_tre_opzioni(self):
        argomenti = riferimento_git.diff_testo("-U0", "main")
        self.assertEqual(argomenti[0], "diff")
        for opzione in ("--text", "--no-ext-diff", "--no-textconv"):
            self.assertIn(opzione, argomenti)
        self.assertEqual(argomenti[-2:], ["-U0", "main"])


class FoglioBinario(RigheNascosteSiVedono):
    """Stesse prove con l'altra parola del trucco: `binary`."""

    FOGLIETTO = "*.py binary\n"


class FoglioCambiatoDalLavoro(ProgettoFinto):
    FOGLIETTO = "*.md text\n"

    def test_aggiungere_una_riga_al_foglietto_ferma_il_controllo(self):
        self.lavoro({".gitattributes": "*.md text\n*.py -diff\n", "docs/nota.md": "nota\n"})
        codice, testo = self.controlla()
        self.assertEqual(codice, 1, testo)
        self.assertIn("cambia il foglietto .gitattributes", testo)
        self.assertIn("decide una persona", testo)

    def test_un_foglietto_nuovo_in_una_cartella_ferma_il_controllo(self):
        self.lavoro({"docs/.gitattributes": "*.py -diff\n"})
        codice, testo = self.controlla()
        self.assertEqual(codice, 1, testo)
        self.assertIn("docs/.gitattributes", testo)

    def test_togliere_il_foglietto_ferma_il_controllo(self):
        (self.root / ".gitattributes").unlink()
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "via il foglietto")
        codice, testo = self.controlla()
        self.assertEqual(codice, 1, testo)
        self.assertIn(".gitattributes", testo)

    def test_senza_foglietto_cambiato_nessuna_frase(self):
        self.lavoro({"docs/nota.md": "nota\n"})
        codice, testo = self.controlla()
        self.assertEqual(codice, 0, testo)
        self.assertNotIn(".gitattributes", testo)


class NomiConLettereStrane(ProgettoFinto):
    """Git scrive tra virgolette (e con codici al posto delle lettere) i nomi con accenti, virgolette o tab, e mette
    un tab in fondo ai nomi con lo spazio. Prima quei file sparivano dai controlli: ora si vedono con il nome vero."""

    FOGLIETTO = "*.md text\n"
    NOMI = ("tools/perché.py", "tools/con spazio.py", 'tools/vir"gola.py')

    def test_foglietto_in_una_cartella_con_l_accento_ferma_il_controllo(self):
        self.lavoro({"docs/città/.gitattributes": "*.py -diff\n"})
        self.assertEqual(land_checks.fogli_attributi_cambiati("main"), ["docs/città/.gitattributes"])
        codice, testo = self.controlla()
        self.assertEqual(codice, 1, testo)
        self.assertIn("docs/città/.gitattributes", testo)

    def test_foglietto_in_una_cartella_con_le_virgolette_ferma_il_controllo(self):
        self.lavoro({'docs/a"b/.gitattributes': "*.py -diff\n"})
        codice, testo = self.controlla()
        self.assertEqual(codice, 1, testo)
        self.assertIn('docs/a"b/.gitattributes', testo)

    def test_added_lines_vede_i_file_con_il_nome_vero(self):
        self.lavoro({nome: RIGA_CATTIVA for nome in self.NOMI})
        attese = {nome: {1: RIGA_CATTIVA.rstrip("\n")} for nome in self.NOMI}
        self.assertEqual(land_checks.added_lines("main"), attese)

    def test_la_riga_cattiva_in_un_file_con_l_accento_ferma_il_controllo(self):
        for nome in self.NOMI:
            with self.subTest(nome=nome):
                run(self.root, "checkout", "-q", "-B", "tema", "main")
                self.lavoro({nome: RIGA_CATTIVA})
                codice, testo = self.controlla()
                self.assertEqual(codice, 1, testo)
                self.assertIn(f"{nome}:1", testo)

    def test_sonar_copertura_e_copertura_righe_nuove_contano_le_righe(self):
        self.lavoro({nome: "def f():\n    return 2\n" for nome in self.NOMI})
        attese = {nome: {1, 2} for nome in self.NOMI}
        self.assertEqual(sonar_copertura.righe_da_coprire(self.root, "main"), attese)
        self.assertEqual(copertura_righe_nuove.righe_nuove(copertura_righe_nuove.diff_rispetto("main")), attese)


class PercorsoNuovo(unittest.TestCase):
    """La riga «+++ …» del diff diventa il percorso del file, comunque git l'abbia scritta."""

    def test_forme(self):
        casi = {
            "+++ b/tools/x.py": "tools/x.py",
            "+++ /dev/null": None,
            '+++ "b/docs/citt\\303\\240/.gitattributes"': "docs/città/.gitattributes",
            "+++ b/tools/con spazio.py\t": "tools/con spazio.py",
            '+++ "b/tools/a\\"b\\\\c\\td.py"': 'tools/a"b\\c\td.py',
            '+++ "/dev/null"': None,
        }
        for riga, atteso in casi.items():
            with self.subTest(riga=riga):
                self.assertEqual(riferimento_git.percorso_nuovo(riga), atteso)


if __name__ == "__main__":
    unittest.main()
