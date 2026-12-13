"""B87: il foglio «.gitattributes» non può più accecare i controlli che leggono «cosa è cambiato».

Git vero, in una cartella provvisoria. Il foglio è protetto come gli altri fogli importanti, e
i controlli vedono le righe dei file di codice anche quando il foglio dice a git di nasconderle
(rilievo R3-6.5 della terza rilettura, strada 6).
"""
import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import workspace
from tools.workspace import Edit, WorkspaceError, apply_edits

CHIAVE_FINTA = "sk-" + "Ab1" * 10
CODICE = f'API_KEY = "{CHIAVE_FINTA}"\ndef f():\n    return 1\n'
FOGLIO = ".gitattributes"
IMMAGINE = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\xff\xfe\x00\x80"


def _git(cartella: Path, *argomenti: str) -> str:
    """Git «nudo», senza le difese della casa: così si vede che cosa vedrebbe un controllo ingenuo."""
    return subprocess.run(["git", "-C", str(cartella), *argomenti], check=True, capture_output=True, text=True).stdout


class Copia(unittest.TestCase):
    """Una copia finta del progetto. `FOGLIO_GIA_PRESENTE` è il .gitattributes che c'era prima del lavoro."""

    FOGLIO_GIA_PRESENTE = ""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory(prefix="b87-")
        self.addCleanup(cartella.cleanup)
        self.copia = Path(cartella.name).resolve() / "copia"
        self.copia.mkdir()
        _git(self.copia, "init", "-q", "-b", "main")
        _git(self.copia, "config", "user.email", "prova@localhost")
        _git(self.copia, "config", "user.name", "Prova")
        (self.copia / "tools").mkdir()
        (self.copia / "tools" / "a.py").write_text("x = 1\n", encoding="utf-8")
        if self.FOGLIO_GIA_PRESENTE:
            (self.copia / FOGLIO).write_text(self.FOGLIO_GIA_PRESENTE, encoding="utf-8")
        _git(self.copia, "add", "-A")
        _git(self.copia, "commit", "-q", "-m", "base")
        self.base = _git(self.copia, "rev-parse", "HEAD").strip()

    def scrivi(self, percorso: str, contenuto: str | bytes) -> None:
        pieno = self.copia / percorso
        pieno.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(contenuto, bytes):
            pieno.write_bytes(contenuto)
        else:
            pieno.write_text(contenuto, encoding="utf-8")

    def salva(self) -> str | None:
        with contextlib.redirect_stdout(io.StringIO()):
            return workspace.commit_all(self.copia, "lavoro")

    def diff_dei_controlli(self, *in_piu: str) -> str:
        """Il diff come lo chiede la casa per cercare le chiavi (orchestrator.quick_checks)."""
        return workspace.git(self.copia, "diff", "-U0", self.base, "HEAD", *in_piu, check=False)

    def salvati(self) -> list[str]:
        return _git(self.copia, "ls-tree", "-r", "--name-only", "HEAD").splitlines()


class TestFoglioProtetto(Copia):
    def test_un_lavoro_non_puo_scrivere_il_foglio_a_nessuna_profondita(self):
        for percorso in (FOGLIO, "a/b/.gitattributes", "tools/.GitAttributes"):
            with self.subTest(percorso=percorso):
                with self.assertRaises(ValueError) as rifiuto:
                    apply_edits(self.copia, [Edit(percorso, "", "*.py -diff\n", False)], workspace.DEFAULT_PROTECTED)
                self.assertIn("percorso protetto", str(rifiuto.exception))
                self.assertFalse((self.copia / percorso).exists())

    def test_i_nomi_che_gli_somigliano_restano_liberi(self):
        for percorso in ("docs/gitattributes.md", "tools/.gitattributes.py", ".gitignore"):
            with self.subTest(percorso=percorso):
                self.assertIsNone(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED))

    def test_un_foglio_scritto_da_un_altra_strada_non_entra_nel_salvataggio(self):
        # Per esempio dalle prove del modello mentre girano: l'ultimo controllo lo toglie prima di salvare.
        self.scrivi(FOGLIO, "*.py -diff\n")
        self.scrivi("tools/.gitattributes", "*.py binary\n")
        self.scrivi("tools/nuovo.py", CODICE)
        with self.assertLogs("tools.workspace", level="WARNING"):
            self.assertIsNotNone(self.salva())
        self.assertEqual(self.salvati(), ["tools/a.py", "tools/nuovo.py"])
        self.assertFalse((self.copia / FOGLIO).exists())
        self.assertFalse((self.copia / "tools" / FOGLIO).exists())
        self.assertEqual(workspace.find_secrets(self.diff_dei_controlli()),
                         [{"file": "tools/nuovo.py", "line": 1, "kind": "chiave OpenAI o simile"}])


class TestFoglioCheCeraGia(Copia):
    FOGLIO_GIA_PRESENTE = "*.txt text\n"

    def test_un_foglio_cambiato_di_nascosto_torna_com_era(self):
        self.scrivi(FOGLIO, "*.txt text\n*.py -diff\n")
        self.scrivi("tools/nuovo.py", CODICE)
        with self.assertLogs("tools.workspace", level="WARNING"):
            self.assertIsNotNone(self.salva())
        self.assertEqual((self.copia / FOGLIO).read_text(encoding="utf-8"), "*.txt text\n")
        self.assertIn("+def f():", workspace.review_diff(self.copia, self.base))


class TestControlliVedonoLoStesso(Copia):
    """La riga «*.py -diff» è già nella copia (un progetto importato, o un foglio messo a mano)."""

    FOGLIO_GIA_PRESENTE = "*.py -diff\n*.js binary\n"

    def test_la_chiave_finta_si_trova_e_il_collaudatore_vede_le_righe(self):
        self.scrivi("tools/nuovo.py", CODICE)
        self.scrivi("tools/a.py", "x = 2\n")
        self.scrivi("sito/app.js", "const y = 3;\n")
        self.assertIsNotNone(self.salva())
        ingenuo = _git(self.copia, "diff", "-U0", self.base, "HEAD")
        self.assertIn("Binary files /dev/null and b/tools/nuovo.py differ", ingenuo)  # premessa: git le nasconde
        self.assertNotIn("API_KEY", ingenuo)
        diff = self.diff_dei_controlli()
        self.assertEqual(workspace.find_secrets(diff),
                         [{"file": "tools/nuovo.py", "line": 1, "kind": "chiave OpenAI o simile"}])
        self.assertEqual(workspace.codice_nascosto(diff), [])
        for riga in ("+x = 2", "-x = 1", "+const y = 3;", "+def f():"):
            self.assertIn(riga, diff)
        self.assertEqual(diff.count("diff --git "), 3, "ogni file compare una volta sola")
        rilettura = workspace.review_diff(self.copia, self.base)
        for riga in ("+API_KEY", "+def f():", "+x = 2", "+const y = 3;"):
            self.assertIn(riga, rilettura)

    def test_vale_anche_per_un_file_solo_e_per_i_nomi_strani(self):
        for nome in ("tools/con spazio.py", "tools/città.py", "tools/nuovo.py"):
            self.scrivi(nome, CODICE)
        self.assertIsNotNone(self.salva())
        self.assertIn("+API_KEY", self.diff_dei_controlli("--", "tools/nuovo.py"))
        ingenuo = _git(self.copia, "diff", "-U0", self.base, "HEAD")
        self.assertEqual(ingenuo.count("Binary files "), 3)  # premessa: git li nasconde tutti e tre
        diff = self.diff_dei_controlli()
        self.assertEqual(diff.count("+API_KEY"), 3, "le righe di tutti e tre i file si vedono")
        self.assertEqual(workspace.codice_nascosto(diff), [])
        self.assertEqual(diff.count("diff --git "), 3)

    def test_il_foglio_personale_dell_utente_non_conta(self):
        casa = self.copia.parent / "casa"
        (casa / ".config" / "git").mkdir(parents=True)
        (casa / ".config" / "git" / "attributes").write_text("*.md -diff\n", encoding="utf-8")
        ambiente = {nome: valore for nome, valore in os.environ.items() if nome != "XDG_CONFIG_HOME"}
        with mock.patch.dict(os.environ, {**ambiente, "HOME": str(casa)}, clear=True):
            ingenuo = subprocess.run(["git", "check-attr", "diff", "--", "LEGGIMI.md"], cwd=self.copia,
                                     capture_output=True, text=True).stdout
            della_casa = workspace.git(self.copia, "check-attr", "diff", "--", "LEGGIMI.md")
        self.assertIn("unset", ingenuo)  # premessa: git «nudo» legge il foglio personale
        self.assertIn("unspecified", della_casa)


class TestSenzaFoglio(Copia):
    def test_un_file_di_codice_con_un_byte_zero_si_legge_lo_stesso(self):
        self.scrivi("tools/zero.py", CODICE.encode() + b"\x00\xff\n")
        self.assertIsNotNone(self.salva())
        self.assertIn("Binary files", _git(self.copia, "diff", self.base, "HEAD"))  # premessa
        self.assertEqual(workspace.find_secrets(self.diff_dei_controlli()),
                         [{"file": "tools/zero.py", "line": 1, "kind": "chiave OpenAI o simile"}])
        self.assertIn("+def f():", workspace.review_diff(self.copia, self.base))

    def test_un_immagine_vera_non_fa_fallire_niente(self):
        self.scrivi("img/logo.png", IMMAGINE)
        self.scrivi("tools/a.py", "x = 2\n")
        self.assertIsNotNone(self.salva())
        diff = self.diff_dei_controlli()
        self.assertIn("Binary files /dev/null and b/img/logo.png differ", diff)
        self.assertEqual(workspace.find_secrets(diff), [])
        self.assertEqual(workspace.codice_nascosto(diff), [])
        rilettura = workspace.review_diff(self.copia, self.base)
        self.assertIn("img/logo.png", rilettura)
        self.assertIn("+x = 2", rilettura)
        contenuti = {voce["path"]: voce["content"] for voce in workspace.changed_files(self.copia, self.base)}
        self.assertEqual(contenuti["img/logo.png"], IMMAGINE)


class TestIlControlloFallisce(Copia):
    """Se le righe di un file di codice non si riescono proprio a leggere, il controllo dice «rosso», non «niente»."""

    FOGLIO_GIA_PRESENTE = "*.py -diff\n"

    def test_cercare_le_chiavi_in_un_diff_accecato_segnala_il_file(self):
        for estensione in (".py", ".js", ".sh", ".html", ".css", ".PY"):
            nome = "tools/nuovo" + estensione
            for riga in (f"Binary files /dev/null and b/{nome} differ", f"Binary files a/{nome} and b/{nome} differ",
                         f"Binary files a/{nome} and /dev/null differ"):
                with self.subTest(riga=riga):
                    trovati = workspace.find_secrets(f"diff --git a/{nome} b/{nome}\nindex 1..2\n{riga}\n")
                    self.assertEqual([(voce["file"], voce["line"]) for voce in trovati], [(nome, 0)])
                    self.assertIn("non si possono leggere", trovati[0]["kind"])
        innocui = ("diff --git a/logo.png b/logo.png\nBinary files a/logo.png and b/logo.png differ\n"
                   "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n+Binary files a/x.py and b/x.py differ\n")
        self.assertEqual(workspace.find_secrets(innocui), [])

    def test_se_git_non_riesce_a_mostrare_le_righe_i_controlli_falliscono(self):
        self.scrivi("tools/nuovo.py", CODICE)
        self.assertIsNotNone(self.salva())
        with mock.patch.object(workspace, "_righe_come_testo", return_value=None):
            diff = self.diff_dei_controlli()
            self.assertEqual(workspace.codice_nascosto(diff), ["tools/nuovo.py"])
            self.assertEqual([voce["file"] for voce in workspace.find_secrets(diff)], ["tools/nuovo.py"])
            with self.assertRaises(WorkspaceError) as rosso:
                workspace.review_diff(self.copia, self.base)
        self.assertIn("tools/nuovo.py", str(rosso.exception))

    def test_chiedere_le_righe_di_un_file_che_non_c_e_non_inventa_niente(self):
        self.assertIsNone(workspace._righe_come_testo(self.copia, ("diff", self.base, "HEAD"), "tools/non_c_e.py"))
        self.assertIsNone(workspace._righe_come_testo(self.copia, ("diff", "commit-che-non-esiste", "HEAD"), "tools/a.py"))


if __name__ == "__main__":
    unittest.main()
