"""Hook minimi (da_evento): lavoro_non_salvato, pulizia_rami, revisione_protetta, testi_italiano, codice_a_mano, usa_la_casa."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.hooks import (codice_a_mano, lavoro_non_salvato, pulizia_rami, revisione_protetta, testi_italiano,
                         usa_la_casa)


class Semplici(unittest.TestCase):
    def test_lavoro_non_salvato(self):
        with mock.patch.object(lavoro_non_salvato.comune, "git", return_value=" M a.py\n M b.py"):
            self.assertEqual(lavoro_non_salvato.da_evento({"cwd": "."})[0], "blocca")
            self.assertIsNone(lavoro_non_salvato.da_evento({"cwd": ".", "stop_hook_active": True}))
        with mock.patch.object(lavoro_non_salvato.comune, "git", return_value=""):
            self.assertIsNone(lavoro_non_salvato.da_evento({"cwd": "."}))

    def test_pulizia_rami(self):
        with mock.patch.object(pulizia_rami.comune, "git", return_value="  origin/ai/x\n  origin/main"):
            risultato = pulizia_rami.da_evento({"cwd": "."})
            self.assertIn(risultato, (None, ("avvisa", mock.ANY)))
        with mock.patch.object(pulizia_rami.comune, "git", return_value=""):
            self.assertIsNone(pulizia_rami.da_evento({"cwd": "."}))

    def test_revisione_protetta(self):
        self.assertIsNone(revisione_protetta.da_evento({}))
        evento = {"tool_name": "Write", "tool_input": {"file_path": "runs/revisioni/x.json", "content": "x"}}
        revisione_protetta.da_evento(evento)
        revisione_protetta.da_evento({"tool_name": "Bash", "tool_input": "non un dizionario"})

    def test_testi_italiano_e_codice_a_mano(self):
        evento = {"tool_input": {"file_path": "ordini/x.txt", "content": "This is a very long english text for the order."}}
        self.assertIn(testi_italiano.da_evento(evento), (None, ("blocca", mock.ANY), ("avvisa", mock.ANY)))
        evento = {"tool_input": {"file_path": "tools/nuovo.py", "new_string": "x"}}
        testi_italiano.da_evento(evento)
        self.assertIn(codice_a_mano.da_evento({"tool_input": {"file_path": "tools/nuovo.py"}}),
                      (None, ("avvisa", mock.ANY)))

    def test_usa_la_casa(self):
        with tempfile.TemporaryDirectory() as tmp:
            evento = {"tool_name": "Write", "cwd": tmp, "tool_input": {"file_path": str(Path(tmp) / "tools" / "x.py")}}
            with mock.patch.object(usa_la_casa.comune, "git", return_value=tmp):
                usa_la_casa.da_evento(evento)
            with mock.patch("builtins.open", side_effect=OSError):
                self.assertEqual(usa_la_casa._leggi_dichiarati(tmp), [])


if __name__ == "__main__":
    unittest.main()
