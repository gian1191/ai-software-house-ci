"""Prove delle righe dell'handoff vero e degli hook di pubblicazione non coperte altrove."""
import io
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RADICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE / "tools" / "hooks"))
sys.path.insert(0, str(RADICE))

from tools import consegne_sessione, controlli_pubblici, verde_pubblico_prova  # noqa: E402
import land_verde_pubblico  # noqa: E402
import verde_repo_pubblico  # noqa: E402


def _esegui_hook(nome, evento):
    """Lancia l'hook come script con l'evento su stdin: codice d'uscita."""
    with mock.patch("sys.stdin", io.StringIO(json.dumps(evento))), \
            mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
        with self_raises():
            runpy.run_path(str(RADICE / "tools" / "hooks" / nome), run_name="__main__")


class self_raises:  # il hook esce sempre con sys.exit: la prova lo accetta
    def __enter__(self):
        return self

    def __exit__(self, tipo, valore, tb):
        return tipo is SystemExit


class ConsegneFine(unittest.TestCase):
    def test_dettagli_di_fine_sessione(self):
        eventi = [{"phase": "session_end", "branch": "ai-house/x", "cycle": 2, "text": "finita"}]
        self.assertEqual(consegne_sessione._extract_end_details(eventi),
                         {"branch": "ai-house/x", "cycle": 2, "motivo": "finita"})


    def test_senza_fine_sessione_nessun_dettaglio(self):
        self.assertEqual(consegne_sessione._extract_end_details([{"phase": "start"}]), {})


class ProvaDelVerde(unittest.TestCase):
    def test_main_senza_prova_poi_con_prova(self):
        with tempfile.TemporaryDirectory() as d:
            radice = Path(d)
            (radice / "runs").mkdir()
            (radice / "runs" / "controlli-pubblici.txt").write_text("1", encoding="utf-8")
            with mock.patch.object(verde_pubblico_prova, "Path", wraps=Path):
                self.assertEqual(verde_pubblico_prova.motivo_blocco(radice, "t", "abc12345")[:6], "manca ")
                verde_pubblico_prova.scrivi(radice, "t", "abc12345")
                self.assertIsNone(verde_pubblico_prova.motivo_blocco(radice, "t", "abc12345"))

    def test_main_usi_e_esito(self):
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(verde_pubblico_prova.main(["x"]), 2)
            with mock.patch.object(verde_pubblico_prova, "motivo_blocco", return_value="manca"):
                self.assertEqual(verde_pubblico_prova.main(["x", "controlla", "t", "sha"]), 1)
        with mock.patch.object(verde_pubblico_prova, "motivo_blocco", return_value=None):
            self.assertEqual(verde_pubblico_prova.main(["x", "controlla", "t", "sha"]), 0)


class ProvaComeScript(unittest.TestCase):
    def test_come_script_senza_argomenti_esce_con_2(self):
        with mock.patch("sys.argv", ["verde_pubblico_prova.py"]), mock.patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit) as r:
                runpy.run_path(str(RADICE / "tools" / "verde_pubblico_prova.py"), run_name="__main__")
        self.assertEqual(r.exception.code, 2)


class ScriviProva(unittest.TestCase):
    def test_scrive_la_prova_per_il_ramo_della_casa(self):
        with mock.patch.object(controlli_pubblici, "_git", return_value="abc123\n"), \
                mock.patch.object(verde_pubblico_prova, "scrivi") as scrivi:
            controlli_pubblici._scrivi_prova("ai-house/tema")
            scrivi.assert_called_once()
            self.assertEqual(scrivi.call_args[0][1:], ("tema", "abc123"))

    def test_senza_ramo_locale_usa_quello_di_origin(self):
        visti = []

        def git(args, esegui=None):
            visti.append(args[1])
            return "abc123\n"
        with mock.patch.object(controlli_pubblici, "_git", side_effect=git), mock.patch.object(verde_pubblico_prova, "scrivi"):
            controlli_pubblici._scrivi_prova("ai-house/tema")
        self.assertEqual(visti, ["origin/ai-house/tema"])

    def test_se_origin_manca_prova_il_ramo_locale(self):
        def git(args, esegui=None):
            if args[1].startswith("origin/"):
                raise RuntimeError("no")
            return "def456\n"
        with mock.patch.object(controlli_pubblici, "_git", side_effect=git), mock.patch.object(verde_pubblico_prova, "scrivi") as scrivi:
            controlli_pubblici._scrivi_prova("ai-house/tema")
        self.assertEqual(scrivi.call_args[0][1:], ("tema", "def456"))

    def test_errore_di_git_non_rompe(self):
        with mock.patch.object(controlli_pubblici, "_git", side_effect=RuntimeError("no")):
            controlli_pubblici._scrivi_prova("ai-house/tema")


class LandHook(unittest.TestCase):
    def test_da_evento_senza_session_sync_passa(self):
        self.assertIsNone(land_verde_pubblico.da_evento({"tool_input": {"command": "ls"}}))

    def test_da_evento_land_senza_test_cmd_blocca(self):
        with mock.patch.object(land_verde_pubblico.comune, "git", return_value="/x/.git"):
            r = land_verde_pubblico.da_evento({"cwd": "/x", "tool_input": {"command": "tools/session_sync.sh land tema"}})
        self.assertEqual(r[0], "blocca")

    def test_da_evento_altro_session_sync_usa_sha_vuoto(self):
        with mock.patch.object(land_verde_pubblico.comune, "git", return_value=""):
            self.assertIsNone(land_verde_pubblico.da_evento({"tool_input": {"command": "tools/session_sync.sh status"}}))


class VerdeRepoPubblico(unittest.TestCase):
    def _evento(self, comando):
        return {"cwd": "/x", "tool_input": {"command": comando}}

    def test_interruttore_spento_lascia_passare(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "runs").mkdir()
            (Path(d) / "runs" / "controlli-pubblici.txt").write_text("0", encoding="utf-8")
            with mock.patch.object(verde_repo_pubblico.comune, "git", return_value=d + "/.git"):
                self.assertIsNone(verde_repo_pubblico.da_evento(self._evento("gh pr create --title x")))

    def test_senza_riga_blocca_con_riga_passa(self):
        with mock.patch.object(verde_repo_pubblico.comune, "git", return_value=""):
            self.assertEqual(verde_repo_pubblico.da_evento(self._evento("gh pr create --title x"))[0], "blocca")
            self.assertIsNone(verde_repo_pubblico.da_evento(self._evento("gh pr create --body 'Verde pubblico: True'")))


class HookComeScript(unittest.TestCase):
    def test_gli_hook_girano_come_script(self):
        for nome in ("land_verde_pubblico.py", "rete_mac_vm.py", "script_pubblicazione.py", "verde_repo_pubblico.py"):
            _esegui_hook(nome, {"hook_event_name": "PreToolUse", "tool_input": {"command": "ls"}})


if __name__ == "__main__":
    unittest.main()
