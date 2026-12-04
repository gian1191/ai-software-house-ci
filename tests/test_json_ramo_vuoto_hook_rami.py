"""json_troncato, ramo_abbandonato, rilancio_vuoto, blocchi_gia_presenti e hook cartella_condivisa/unioni_ferme/main_protetto."""
import json
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from tools import blocchi_gia_presenti, json_troncato, ramo_abbandonato, rilancio_vuoto
from tools.hooks import cartella_condivisa, main_protetto, unioni_ferme


class JsonTroncato(unittest.TestCase):
    def test_stringa_con_escape_e_ripara(self):
        self.assertEqual(json_troncato._chiusure('{"a": "x\\"y'), '"}')
        self.assertEqual(json_troncato.ripara_json_troncato('{"a": 1, "b": "ta'), {"a": 1, "b": "ta"})

    def test_senza_nulla_da_salvare(self):
        self.assertIsNone(json_troncato.ripara_json_troncato("niente"))
        self.assertIsNone(json_troncato.ripara_json_troncato('{"a'))


class RamoAbbandonato(unittest.TestCase):
    def test_eventi_rotti_e_non_leggibili(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessione = Path(tmp) / "s1"
            sessione.mkdir()
            (sessione / "events.jsonl").write_text('rotta\n\n{"phase": "session_end", "text": "⚠️ non approvata"}\n')
            self.assertEqual(ramo_abbandonato.esito_sessione(tmp, "ai-house/s1"), "non_approvata")
            with mock.patch.object(Path, "open", side_effect=OSError):
                self.assertEqual(ramo_abbandonato.esito_sessione(tmp, "ai-house/s1"), "viva_o_ignota")


class RilancioVuoto(unittest.TestCase):
    def test_righe_rotte_e_file_dei_tentativi(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessione = Path(tmp) / "s"
            sessione.mkdir()
            (sessione / "events.jsonl").write_text('rotta\n{"phase": "session_end"}\n')
            self.assertTrue(rilancio_vuoto.sessione_finita(Path(tmp), "s"))
            (sessione / rilancio_vuoto.FILE_TENTATIVI).write_text('{"non": "lista"}')
            self.assertEqual(rilancio_vuoto._tentativi(Path(tmp), "s", 10.0), [])
            self.assertEqual(rilancio_vuoto._tentativi(Path(tmp), "manca", 10.0), [])
            with mock.patch.object(Path, "write_text", side_effect=OSError):
                rilancio_vuoto.registra_tentativo(Path(tmp), "s", 5.0)


class BlocchiPresenti(unittest.TestCase):
    def test_blocchi_con_ancora_restano_e_file_illeggibile(self):
        ancora = types.SimpleNamespace(funzione="", ancora="x", path="a.py", search="", replace="")
        normale = types.SimpleNamespace(funzione="", ancora="", path="a.py", search="a", replace="a b")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.py").write_bytes(b"\xff\xfe")
            da_fare, presenti = blocchi_gia_presenti.togli_gia_presenti(Path(tmp), [ancora, normale], lambda p, r: p)
        self.assertEqual((da_fare, presenti), ([ancora, normale], []))


class HookCartella(unittest.TestCase):
    def test_da_evento(self):
        self.assertIsNone(cartella_condivisa.da_evento({}))
        with tempfile.TemporaryDirectory() as tmp:
            evento = {"tool_input": {"file_path": os.path.join(tmp, "nuova", "x.py")}}
            with mock.patch.object(cartella_condivisa.comune, "git", return_value=""):
                self.assertIsNone(cartella_condivisa.da_evento(evento))
            risposte = {"--show-toplevel": tmp, "--git-dir": "/a", "--git-common-dir": "/b"}
            with mock.patch.object(cartella_condivisa.comune, "git", side_effect=lambda c, *a: risposte[a[-1]]):
                os.makedirs(os.path.join(tmp, "tools"))
                open(os.path.join(tmp, "tools", "session_sync.sh"), "w").close()
                self.assertIsNone(cartella_condivisa.da_evento(evento))


class HookUnioni(unittest.TestCase):
    def test_da_evento(self):
        self.assertIsNone(unioni_ferme.da_evento({"hook_event_name": "Altro"}))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(unioni_ferme._leggi(os.path.join(tmp, "manca")), "")
            cartella = os.path.join(tmp, "runs", "cotti-ordini")
            os.makedirs(cartella)
            with open(os.path.join(cartella, "STOP-UNIONI.txt"), "w") as f:
                f.write("ferme per un conflitto\n")
            evento = {"hook_event_name": "Stop", "cwd": tmp}
            with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": ""}), \
                    mock.patch.object(unioni_ferme.comune, "git", return_value=""):
                self.assertEqual(unioni_ferme.da_evento(evento)[0], "avvisa")


class HookMainProtetto(unittest.TestCase):
    def test_da_evento(self):
        self.assertIsNone(main_protetto.da_evento({"tool_input": {"command": "ls"}}))
        evento = {"tool_input": {"command": "git commit -m x"}, "cwd": "/x"}
        with mock.patch.object(main_protetto.comune, "git", return_value="main"):
            self.assertEqual(main_protetto.da_evento(evento)[0], "blocca")

    def test_testo_con_virgolette_aperte_e_opzioni_git(self):
        self.assertIsNone(main_protetto.decidi("echo 'aperta", "main"))
        self.assertIsNone(main_protetto.decidi("git -C", "main", lambda c: "main"))
        self.assertEqual(main_protetto.decidi("git -C x commit -m a", "feature", lambda c: "main")[0], "blocca")


if __name__ == "__main__":
    unittest.main()
