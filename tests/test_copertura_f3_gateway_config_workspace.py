"""Rami rimasti scoperti di model_gateway, project_config e workspace."""
import ast
import logging
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import model_gateway as mg
from tools import project_config as pc
from tools import workspace as ws


def esegui_blocco_main(percorso: str, prima_riga: int, **sostituti) -> None:
    """Esegue le righe di `if __name__ == "__main__"` del file, con le funzioni indicate sostituite."""
    righe = Path(percorso).read_text().splitlines(keepends=True)
    codice = "\n" * (prima_riga - 1) + "".join(righe[prima_riga - 1:])
    spazio = {"__name__": "__main__", "logging": logging, "print": print}
    spazio.update(sostituti)
    exec(compile(codice, percorso, "exec"), spazio)


def git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


class GatewayRamiTest(unittest.TestCase):
    def test_stato_fornitori_spento_da_ambiente(self):
        with mock.patch.dict(mg.os.environ, {"GATEWAY_PROVIDER_STATUS": "0"}):
            self.assertEqual(mg.refresh_provider_status(force=True), [])

    def test_stato_fornitori_letto_da_poco(self):
        with mock.patch.dict(mg.os.environ, {"GATEWAY_PROVIDER_STATUS": "1"}), \
                mock.patch.object(mg, "_status_read_at", mg.time.time()):
            self.assertEqual(mg.refresh_provider_status(), [])

    def test_prova_da_riga_di_comando(self):
        prima = next(i for i, r in enumerate(Path(mg.__file__).read_text().splitlines(), 1)
                     if r.startswith('if __name__ == "__main__"'))
        chiamata = mock.MagicMock(return_value="pronto")
        with mock.patch.object(logging, "basicConfig") as config, mock.patch("builtins.print") as stampa:
            esegui_blocco_main(mg.__file__, prima, call_free_model=chiamata, usage_summary=lambda: "uso")
        config.assert_called_once()
        chiamata.assert_called_once()
        self.assertEqual(stampa.call_count, 2)


class ConfigRamiTest(unittest.TestCase):
    def test_sonar_senza_certifi(self):
        risposta = mock.MagicMock()
        risposta.status = 200
        risposta.read.return_value = b'{"ok": 1}'
        risposta.__enter__.return_value = risposta
        with mock.patch.dict(pc.os.environ, {"SONAR_TOKEN": "t"}), mock.patch.dict("sys.modules", {"certifi": None}), \
                mock.patch.object(pc.urllib.request, "urlopen", return_value=risposta):
            self.assertEqual(pc._sonar_get("projects/search", {"q": "x"}), {"ok": 1})

    def test_avvio_da_riga_di_comando(self):
        prima = next(i for i, r in enumerate(Path(pc.__file__).read_text().splitlines(), 1)
                     if r.startswith('if __name__ == "__main__"'))
        main = mock.MagicMock()
        esegui_blocco_main(pc.__file__, prima, main=main)
        main.assert_called_once_with()


class WorkspaceRamiTest(unittest.TestCase):
    def test_finestre_di_una_stessa_funzione_si_uniscono(self):
        testo = "def f():\n    a = 1\n    b = 2\n    c = a + b\n    return c\n"
        righe = testo.splitlines(keepends=True)
        self.assertEqual(ws._definition_windows(righe, testo, ["a = 1", "return"], 0), [(0, 5)])

    def test_pezzo_troppo_grande_per_il_budget_si_salta(self):
        with tempfile.TemporaryDirectory() as t:
            radice = Path(t)
            corpo = "".join(f"    x{i} = {i}\n" for i in range(60))
            (radice / "m.py").write_text(f"def alfa():\n{corpo}    return 1\n\n\ndef beta():\n{corpo}    return 2\n")
            testo = ws.build_code_context(radice, ["m.py"], ["alfa", "alfa", "beta"], budget=1000, whole_file_limit=10,
                                          radius=0)
        self.assertIn("def alfa", testo)
        self.assertNotIn("return 2", testo)  # il secondo pezzo non è entrato

    def test_problemi_statici_con_import_da_pacchetto(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Path(t) / "repo"
            repo.mkdir()
            git(repo, "init", "-q", "-b", "main")
            git(repo, "config", "user.email", "t@t")
            git(repo, "config", "user.name", "t")
            (repo / "a.py").write_text("x = 1\n")
            git(repo, "add", "-A")
            git(repo, "commit", "-qm", "uno")
            base = git(repo, "rev-parse", "HEAD").strip()
            (repo / "pkg").mkdir()
            (repo / "pkg" / "mod.py").write_text("def esiste():\n    pass\n")
            (repo / "usa.py").write_text("from pkg import mod\nmod.esiste()\nmod.manca()\n")
            git(repo, "add", "-A")
            git(repo, "commit", "-qm", "due")
            problemi = ws.static_problems(repo, base)
        self.assertEqual(len(problemi), 1)
        self.assertIn("mod.manca non esiste", problemi[0])


if __name__ == "__main__":
    unittest.main()
