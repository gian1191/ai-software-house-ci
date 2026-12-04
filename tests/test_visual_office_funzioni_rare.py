"""visual_office: file della sessione, eventi, riassunti e controllo dei processi (rami di errore e casi rari)."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import visual_office as vo


class FileTest(unittest.TestCase):
    def test_percorsi_non_consegnabili(self):
        self.assertFalse(vo.is_deliverable(""))
        self.assertFalse(vo.is_deliverable("cartella-vuota/"[:0]))

    def test_tipi_di_file(self):
        self.assertEqual(vo.file_kind(Path("a.json")), "dati")
        self.assertEqual(vo.file_kind(Path("a.log")), "testo")
        self.assertEqual(vo.file_kind(Path("a.png")), "immagine")
        self.assertEqual(vo.file_kind(Path("report.md")), "rapporto")
        self.assertEqual(vo.file_kind(Path("note.md")), "testo formattato")
        self.assertEqual(vo.file_kind(Path("a.html")), "pagina web")
        self.assertEqual(vo.file_kind(Path("a.py")), "codice")
        self.assertEqual(vo.file_kind(Path("a.bin")), "altro")

    def test_scansione_con_cartella_illeggibile_e_file_senza_stat(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            (base / "rapporto.md").write_text("x")
            (base / "sotto").mkdir()
            originale = Path.iterdir

            def iterdir(self):
                if self.name == "sotto":
                    raise OSError("no")
                return originale(self)

            with mock.patch.object(Path, "iterdir", iterdir):
                self.assertEqual([f["name"] for f in vo._scan_files(base, "", True)], ["rapporto.md"])
            stat = Path.stat

            def stat_rotto(self, *a, **kw):
                if self.name == "rapporto.md" and not kw and not a:
                    raise OSError("no")
                return stat(self, *a, **kw)

            with mock.patch.object(Path, "stat", stat_rotto):
                self.assertEqual(vo._scan_files(base, "", True), [])

    def test_scansione_si_ferma_al_massimo(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            for i in range(5):
                (base / f"rapporto-{i}.md").write_text("x")
            with mock.patch.object(vo, "FILES_MAX", 2):
                self.assertEqual(len(vo._scan_files(base, "", True)), 2)

    def test_file_della_sessione_non_sicura_o_mancante(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(vo.session_files(Path(t), "../fuori"), [])
            self.assertEqual(vo.session_files(Path(t), "non-esiste"), [])

    def test_file_richiesto_non_valido(self):
        with tempfile.TemporaryDirectory() as t:
            runs = Path(t)
            (runs / "s1").mkdir()
            (runs / "s1" / "rapporto.md").write_text("ok")
            (runs / "s1" / "vero.md").write_text("vero")
            os.symlink(runs / "s1" / "vero.md", runs / "s1" / "rapporto-link.md")
            self.assertEqual(vo.resolve_session_file(runs, "s1", "rapporto.md"), (runs / "s1" / "rapporto.md").resolve())
            self.assertIsNone(vo.resolve_session_file(runs, "../x", "rapporto.md"))
            self.assertIsNone(vo.resolve_session_file(runs, "s1", ""))
            self.assertIsNone(vo.resolve_session_file(runs, "s1", "a\\b.md"))
            self.assertIsNone(vo.resolve_session_file(runs, "s1", "/etc/passwd"))
            self.assertIsNone(vo.resolve_session_file(runs, "s1", "../s1/rapporto.md"))
            self.assertIsNone(vo.resolve_session_file(runs, "s1", ".nascosto/rapporto.md"))
            self.assertIsNone(vo.resolve_session_file(runs, "s1", "rapporto-link.md"))  # collegamento simbolico
            self.assertIsNone(vo.resolve_session_file(runs, "s1", "manca.md"))
            risolvi = Path.resolve

            def resolve_rotto(self, *a, **kw):
                if self.name == "rapporto.md":
                    raise OSError("no")
                return risolvi(self, *a, **kw)

            with mock.patch.object(Path, "resolve", resolve_rotto):
                self.assertIsNone(vo.resolve_session_file(runs, "s1", "rapporto.md"))


class EventiTest(unittest.TestCase):
    def test_append_event(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertFalse(vo.append_event(Path(t), {"session": "../x"}))
            self.assertTrue(vo.append_event(Path(t), {"session": "s1", "phase": "say"}))
            with mock.patch("builtins.open", side_effect=OSError("disco pieno")):
                self.assertFalse(vo.append_event(Path(t), {"session": "s1"}))


class RiassuntoTest(unittest.TestCase):
    def test_json_del_pm_in_testo(self):
        t = vo._readable_json('{"titolo": "Fai", "descrizione": "tutto", "lista": ["a", {"x": 1}], "extra": {"k": "v"}, "id": 3}')
        self.assertTrue(t.startswith("Fai. tutto"))
        self.assertIn("Lista: • a • x: 1", t)
        self.assertIn("Extra: k: v", t)
        self.assertIsNone(vo._readable_json("niente"))
        self.assertIsNone(vo._readable_json("{rotto"))
        self.assertIsNone(vo._readable_json("[1]"[:0] + "x {\"a\": 1}"))
        self.assertIsNone(vo._readable_json("{\"a\": 1}"[:0] + "{ [1] }"))

    def test_feedback_con_escape_rotto(self):
        self.assertEqual(vo.summarize('{"feedback": "ciao \\u12"}'), "ciao \\u12")
        self.assertEqual(vo.summarize('{"feedback": "riga uno"}'), "riga uno")

    def test_taglio_del_testo(self):
        self.assertEqual(vo.cut_text("corto", 10), "corto")
        self.assertEqual(vo.cut_text("Prima frase finita. Seconda frase molto lunga che non entra", 25), "Prima frase finita.")
        self.assertTrue(vo.cut_text("parole parole parole parole", 12).endswith("…"))
        self.assertEqual(vo.cut_text("unicaparolalunghissima", 8), "unicapar…")

    def test_tempo_trascorso_e_cicli(self):
        self.assertEqual(vo._elapsed("01:02"), 62)
        self.assertEqual(vo._elapsed("2-01:00:05"), 2 * 86400 + 3605)
        self.assertEqual(vo.cycles(1), "1 ciclo")
        self.assertEqual(vo.cycles(None), "0 cicli")


class ProcessoTest(unittest.TestCase):
    def test_processo(self):
        with mock.patch.object(vo.os, "kill", side_effect=ProcessLookupError):
            self.assertFalse(vo.process_alive(1, 0))
        with mock.patch.object(vo.os, "kill", side_effect=OSError):
            self.assertIsNone(vo.process_alive(1, 0))
        out = subprocess.CompletedProcess([], 0, "00:10\n", "")
        with mock.patch.object(vo.os, "kill", side_effect=PermissionError), \
                mock.patch.object(vo.subprocess, "run", return_value=out):
            self.assertTrue(vo.process_alive(1, vo.time.time()))
            self.assertFalse(vo.process_alive(1, 0))
        with mock.patch.object(vo.os, "kill"), mock.patch.object(vo.subprocess, "run", side_effect=OSError):
            self.assertIsNone(vo.process_alive(1, 0))
        with mock.patch.object(vo.os, "kill"), mock.patch.object(
                vo.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")):
            self.assertFalse(vo.process_alive(1, 0))


class SessioneTest(unittest.TestCase):
    def test_fine_sessione_non_approvata_e_interrotta(self):
        with mock.patch.object(vo, "emit") as emit:
            vo.end_session({"cycle": 3})
            vo.end_session({"approved": True, "cycle": 1})
            vo.end_session({}, interrupted="Ctrl-C")
        testi = [c.args[2] for c in emit.call_args_list]
        self.assertIn("Non approvata", testi[0])
        self.assertIn("Approvata", testi[1])
        self.assertIn("Interrotta", testi[2])


if __name__ == "__main__":
    unittest.main()
