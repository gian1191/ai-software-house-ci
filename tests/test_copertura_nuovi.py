"""La regola «copertura al 100% sui progetti nuovi»: quando scatta, cosa mette, cosa ferma."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "hooks"))
import copertura_nuovi as cn  # noqa: E402

from tools import project_config  # noqa: E402


class RegolaTest(unittest.TestCase):
    def cartella(self, file=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        radice = Path(tmp.name).resolve()
        for nome, testo in (file or {}).items():
            percorso = radice / nome
            percorso.parent.mkdir(parents=True, exist_ok=True)
            percorso.write_text(testo, encoding="utf-8")
        return radice

    def test_nuovo_solo_senza_codice_e_senza_configurazione(self):
        self.assertTrue(cn.e_nuovo(self.cartella({"README.md": "ciao", "node_modules/x.js": ""})))
        self.assertFalse(cn.e_nuovo(self.cartella({"src/app.py": "x = 1\n"})))
        self.assertFalse(cn.e_nuovo(self.cartella({"main.zig": ""})))
        self.assertFalse(cn.e_nuovo(self.cartella({"house-config.json": "{}"})))

    def test_applica_senza_sovrascrivere(self):
        radice = self.cartella({"tools/copertura_shell.py": "mio"})
        config = {}
        copiati = cn.applica(radice, config)
        cn.applica(radice, config)
        self.assertNotIn("tools/copertura_shell.py", copiati)
        self.assertEqual((radice / "tools/copertura_shell.py").read_text(encoding="utf-8"), "mio")
        self.assertIn(cn.CONTROLLO, config["tests"]["command"])
        self.assertEqual(len(config["workflow"]["protected_paths"]), len(cn.COPIE))
        for _, destinazione in cn.COPIE:
            self.assertTrue((radice / destinazione).is_file(), destinazione)
        json.loads((radice / ".claude/settings.json").read_text(encoding="utf-8"))

    def test_la_casa_attiva_la_regola_solo_sul_progetto_nuovo(self):
        nuovo, vecchio = self.cartella({"README.md": "x"}), self.cartella({"app.py": "x = 1\n"})
        with mock.patch.object(project_config, "HOUSE_DIR", self.cartella({})):  # non scrive nel ricordo vero
            self.assertIn(cn.CONTROLLO, project_config.ensure_config(nuovo)["tests"]["command"])
            self.assertNotIn(cn.CONTROLLO, str(project_config.ensure_config(vecchio)["tests"]["command"]))
        self.assertFalse((vecchio / ".github").exists())

    def test_esiti(self):
        comando = f"python /casa/{cn.CONTROLLO}"
        self.assertTrue(cn.solo_copertura({"command": comando, "exit_code": 3}))
        self.assertFalse(cn.solo_copertura({"command": comando, "exit_code": 1}))
        self.assertFalse(cn.vincolato({"command": "npm test", "exit_code": 3}))
        self.assertFalse(cn.vincolato({}))

    def test_hook_ferma_la_creazione_a_mano(self):
        self.assertEqual(cn.decidi("cd x && gh repo create nuova --private")[0], "blocca")
        self.assertIsNone(cn.decidi("scripts/import_project.sh ~/nuova"))
        self.assertIsNone(cn.decidi("grep 'gh repo create' file"))
        evento = {"hook_event_name": "PreToolUse", "tool_input": {"command": "gh repo create nuova"}}
        self.assertEqual(cn.da_evento(evento)[0], "blocca")
        with mock.patch("sys.stdin", io.StringIO(json.dumps(evento))), mock.patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit) as uscita:
                cn.comune.esegui(cn.da_evento)
        self.assertEqual(uscita.exception.code, 2)
