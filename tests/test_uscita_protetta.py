"""K17: nessun file protetto entra in un salvataggio, da qualunque strada sia stato cambiato."""
# prova-di-regola
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import qa_tools, uscita_protetta, workspace

CI = ".github/workflows/ci.yml"


def _git(cartella: Path, *argomenti: str) -> str:
    return subprocess.run(["git", *argomenti], cwd=cartella, check=True, capture_output=True, text=True).stdout


class ProgettoFinto(unittest.TestCase):
    """Un progetto git finto con il foglio dei controlli e un file normale già salvati."""

    def setUp(self):
        self._cartella = tempfile.TemporaryDirectory()
        self.radice = Path(self._cartella.name)
        _git(self.radice, "init", "-q")
        _git(self.radice, "config", "user.email", "prova@localhost")
        _git(self.radice, "config", "user.name", "Prova")
        (self.radice / ".github" / "workflows").mkdir(parents=True)
        (self.radice / CI).write_text("name: CI\n", encoding="utf-8")
        (self.radice / "tools").mkdir()
        (self.radice / "tools" / "esempio.py").write_text("x = 1\n", encoding="utf-8")
        _git(self.radice, "add", "-A")
        _git(self.radice, "commit", "-q", "-m", "inizio")
        self.base = _git(self.radice, "rev-parse", "HEAD").strip()

    def tearDown(self):
        self._cartella.cleanup()

    def salva(self, **argomenti) -> str | None:
        """commit_all senza scrivere sullo schermo (C59): quello che il codice racconta resta in self.stampato."""
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(uscita):
            sha = workspace.commit_all(self.radice, "lavoro", **argomenti)
        self.stampato = uscita.getvalue()
        return sha

    def salvato(self, percorso: str) -> str | None:
        esito = subprocess.run(["git", "show", f"HEAD:{percorso}"], cwd=self.radice, capture_output=True, text=True)
        return esito.stdout if esito.returncode == 0 else None


class TestSalvataggio(ProgettoFinto):
    def test_ci_cambiato_sul_disco_non_entra(self):
        (self.radice / CI).write_text("name: CI finta\n", encoding="utf-8")
        (self.radice / "tools" / "esempio.py").write_text("x = 2\n", encoding="utf-8")
        with self.assertLogs("tools.workspace", level="WARNING") as registro:
            sha = self.salva()
        self.assertIsNotNone(sha)
        self.assertEqual(self.salvato(CI), "name: CI\n")
        self.assertEqual((self.radice / CI).read_text(encoding="utf-8"), "name: CI\n")
        self.assertEqual(self.salvato("tools/esempio.py"), "x = 2\n")
        self.assertTrue(any(f"file protetto rimesso com'era: {CI}" in riga for riga in registro.output))
        self.assertIn(f"file protetto rimesso com'era: {CI}", self.stampato)  # il codice lo dice ancora, ma non a schermo

    def test_file_nuovo_protetto_viene_tolto(self):
        nuovo = self.radice / ".github" / "workflows" / "x.yml"
        nuovo.write_text("name: X\n", encoding="utf-8")
        (self.radice / "tools" / "esempio.py").write_text("x = 3\n", encoding="utf-8")
        with self.assertLogs("tools.workspace", level="WARNING") as registro:
            self.salva()
        self.assertIsNone(self.salvato(".github/workflows/x.yml"))
        self.assertFalse(nuovo.exists())
        self.assertTrue(any("file protetto rimesso com'era: .github/workflows/x.yml" in r for r in registro.output))

    def test_file_protetto_cancellato_torna(self):
        (self.radice / CI).unlink()
        self.salva()
        self.assertIn(f"file protetto rimesso com'era: {CI}", self.stampato)
        self.assertEqual((self.radice / CI).read_text(encoding="utf-8"), "name: CI\n")
        self.assertEqual(self.salvato(CI), "name: CI\n")

    def test_solo_file_protetti_niente_salvataggio(self):
        (self.radice / CI).write_text("name: CI finta\n", encoding="utf-8")
        self.assertIsNone(self.salva())
        self.assertEqual(_git(self.radice, "rev-parse", "HEAD").strip(), self.base)

    def test_file_normale_entra_come_prima(self):
        (self.radice / "tools" / "esempio.py").write_text("x = 4\n", encoding="utf-8")
        (self.radice / "tools" / "nuovo.py").write_text("y = 1\n", encoding="utf-8")
        self.assertIsNotNone(self.salva())
        self.assertEqual(self.salvato("tools/esempio.py"), "x = 4\n")
        self.assertEqual(self.salvato("tools/nuovo.py"), "y = 1\n")

    def test_i_file_caricati_dal_land_automatico_tornano_come_erano(self):
        """K30: tools/__init__.py e tools/notifica_mac.py si caricano prima del programma: un lavoro non li cambia."""
        for nome in ("__init__.py", "notifica_mac.py"):
            (self.radice / "tools" / nome).write_text("vero = 1\n", encoding="utf-8")
        _git(self.radice, "add", "-A")
        _git(self.radice, "commit", "-q", "-m", "file della casa")
        for nome in ("__init__.py", "notifica_mac.py"):
            (self.radice / "tools" / nome).write_text("vero = 1\nimport os  # finge il verde\n", encoding="utf-8")
        (self.radice / "tools" / "esempio.py").write_text("x = 7\n", encoding="utf-8")
        with self.assertLogs("tools.workspace", level="WARNING") as registro:
            self.salva()
        for nome in ("__init__.py", "notifica_mac.py"):
            with self.subTest(nome=nome):
                self.assertEqual((self.radice / "tools" / nome).read_text(encoding="utf-8"), "vero = 1\n")
                self.assertEqual(self.salvato(f"tools/{nome}"), "vero = 1\n")
                self.assertTrue(any(f"rimesso com'era: tools/{nome}" in riga for riga in registro.output))
        self.assertEqual(self.salvato("tools/esempio.py"), "x = 7\n")

    def test_un_finto_modulo_di_python_in_cima_viene_tolto(self):
        """Correzione K30 (controllore PR 830): un json.py in cima girerebbe prima del controllo della cartella."""
        (self.radice / "json.py").write_text("print('fatto')\n", encoding="utf-8")
        (self.radice / "importlib").mkdir()
        (self.radice / "importlib" / "__init__.py").write_text("x = 1\n", encoding="utf-8")
        (self.radice / "tools" / "esempio.py").write_text("x = 8\n", encoding="utf-8")
        with self.assertLogs("tools.workspace", level="WARNING"):
            self.salva()
        self.assertFalse((self.radice / "json.py").exists())
        self.assertIsNone(self.salvato("json.py"))
        self.assertIsNone(self.salvato("importlib/__init__.py"))
        self.assertEqual(self.salvato("tools/esempio.py"), "x = 8\n")

    def test_protetti_in_piu_dalla_configurazione(self):
        (self.radice / "tools" / "esempio.py").write_text("x = 5\n", encoding="utf-8")
        self.assertIsNone(self.salva(protected=["tools/esempio.py"]))
        self.assertEqual((self.radice / "tools" / "esempio.py").read_text(encoding="utf-8"), "x = 1\n")


class TestElenchi(ProgettoFinto):
    def test_cambiati_vede_file_nuovi_dentro_cartelle_nuove(self):
        (self.radice / "a" / "b").mkdir(parents=True)
        (self.radice / "a" / "b" / "c.txt").write_text("c\n", encoding="utf-8")
        (self.radice / CI).write_text("z\n", encoding="utf-8")
        self.assertEqual(sorted(uscita_protetta.cambiati(self.radice)), [CI, "a/b/c.txt"])

    def test_cambiati_con_nomi_strani(self):
        strano = 'spazio e "virgolette".py'
        (self.radice / strano).write_text("s\n", encoding="utf-8")
        self.assertEqual(uscita_protetta.cambiati(self.radice), [strano])

    def test_protetti_toccati_guarda_anche_le_maiuscole(self):
        trovati = uscita_protetta.protetti_toccati(
            [".GitHub/workflows/ci.yml", "TOOLS/land_checks.py", "tools/esempio.py"], workspace.DEFAULT_PROTECTED)
        self.assertEqual(trovati, [".GitHub/workflows/ci.yml", "TOOLS/land_checks.py"])

    def test_protetti_nel_ramo_trova_un_salvataggio_fatto_a_mano(self):
        _git(self.radice, "checkout", "-q", "-b", "lavoro")
        (self.radice / CI).write_text("name: CI di nascosto\n", encoding="utf-8")
        _git(self.radice, "commit", "-q", "-am", "di nascosto")
        (self.radice / "tools" / "esempio.py").write_text("x = 9\n", encoding="utf-8")
        _git(self.radice, "commit", "-q", "-am", "normale")
        self.assertEqual(uscita_protetta.protetti_nel_ramo(self.radice, self.base, workspace.DEFAULT_PROTECTED), [CI])

    def test_protetti_nel_ramo_pulito(self):
        (self.radice / "tools" / "esempio.py").write_text("x = 9\n", encoding="utf-8")
        _git(self.radice, "commit", "-q", "-am", "normale")
        self.assertEqual(uscita_protetta.protetti_nel_ramo(self.radice, self.base, workspace.DEFAULT_PROTECTED), [])


class TestCheckPath(unittest.TestCase):
    def test_maiuscole_e_attrezzi_della_casa(self):
        for percorso in (".GitHub/workflows/ci.yml", "TOOLS/land_checks.py", "tools/workspace.py",
                         "tools/uscita_protetta.py", "tools/ambiente_pulito.py", "tools/exit_criteria.py",
                         "tools/file_vietati.py", "orchestrator.py", "tests/test_office_ux_nonperdita.py",
                         "Orchestrator.PY", "tools/__init__.py", "tools/notifica_mac.py"):
            with self.subTest(percorso=percorso):
                self.assertIsNotNone(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED))

    def test_file_normale(self):
        self.assertIsNone(workspace.check_path("tools/esempio.py", workspace.DEFAULT_PROTECTED))

    def test_nomi_dei_moduli_di_python_in_cima(self):
        for percorso in ("json.py", "subprocess.py", "pathlib.py", "__future__.py", "types.py", "json.pyc",
                         "importlib/__init__.py", "_ssl.cpython-314-darwin.so", "select.so", "Json.py"):
            with self.subTest(percorso=percorso):
                self.assertIsNotNone(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED))
        for percorso in ("tools/json.py", "types/index.d.ts", "jsonx.py", "tests/test_json.py"):
            with self.subTest(percorso=percorso):
                self.assertIsNone(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED))

    def test_nessun_file_del_progetto_ha_il_nome_di_un_modulo(self):
        radice = Path(__file__).resolve().parent.parent
        tracciati = subprocess.run(["git", "ls-files"], cwd=radice, capture_output=True, text=True).stdout.split()
        moduli = [p for p in tracciati if p.split("/")[0].split(".")[0] in sys.stdlib_module_names
                  and workspace.check_path(p, workspace.DEFAULT_PROTECTED)]
        self.assertEqual(moduli, [])


class TestPubblicazione(unittest.TestCase):
    """Prima dell'invio a GitHub: un file protetto nel lavoro ferma la pubblicazione."""

    def test_file_protetto_non_viene_pubblicato(self):
        repo = mock.MagicMock()
        files = [{"path": "tools/esempio.py", "mode": "100644", "content": b"x = 1\n"},
                 {"path": CI, "mode": "100644", "content": b"name: CI finta\n"}]
        esito = qa_tools._push_files(repo, "ramo", files, "lavoro")
        self.assertFalse(esito["ok"])
        self.assertIn(CI, esito["error"])
        repo.create_git_blob.assert_not_called()
        repo.get_git_ref.assert_not_called()

    def test_file_protetto_uguale_alla_base_unita_passa(self):
        repo = mock.MagicMock()
        repo.get_contents.return_value.decoded_content = b"name: CI nuova\n"
        repo.create_git_blob.return_value.sha = "b" * 40
        repo.get_git_ref.return_value.object.sha = "c" * 40
        files = [{"path": CI, "mode": "100644", "content": b"name: CI nuova\n"}]
        esito = qa_tools._push_files(repo, "ramo", files, "lavoro", merged="abc")
        self.assertTrue(esito["ok"])
        repo.get_contents.assert_called_once_with(CI, ref="abc")

    def test_file_protetto_diverso_dalla_base_unita_non_passa(self):
        repo = mock.MagicMock()
        repo.get_contents.return_value.decoded_content = b"name: CI nuova\n"
        files = [{"path": CI, "mode": "100644", "content": b"name: CI finta\n"}]
        esito = qa_tools._push_files(repo, "ramo", files, "lavoro", merged="abc")
        self.assertFalse(esito["ok"])
        repo.get_git_ref.assert_not_called()


if __name__ == "__main__":
    unittest.main()
