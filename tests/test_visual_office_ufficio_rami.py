"""visual_office.Office: lettura dei file, avvisi, processi e instradamento (rami rari)."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import visual_office as vo


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)

    def evento(self, sessione, **kw):
        vo.append_event(self.runs, {"session": sessione, "phase": "say", "node": "Developer_Agent",
                                    "text": "ciao", "ts": time.time(), **kw})


class InstradamentoTest(unittest.TestCase):
    def test_motivi_dell_arco(self):
        with mock.patch.object(vo, "emit") as emit:
            self.assertEqual(vo.route("Controlli_Automatici", "QA_Agent", {"cycle": 1}), "QA_Agent")
            vo.route("Controlli_Automatici", "Developer_Agent", {"cycle": 1})
            vo.route("QA_Agent", "Product_Manager", {"cycle": 2}, max_cycles=3)
            vo.route("QA_Agent", "__end__", {"approved": True})
            vo.route("Developer_Agent", "Controlli_Automatici", {})
        motivi = [c.kwargs["reason"] for c in emit.call_args_list]
        self.assertEqual(motivi, ["controlli superati", "controlli falliti, si corregge",
                                  "respinto dal QA, si riparte dal PM", "lavoro approvato", "decisione del grafo"])
        self.assertIn("Tentativo 2 di 3", emit.call_args_list[2].args[2])


class LetturaTest(Base):
    def test_file_sparito_o_ricreato_e_riga_rotta(self):
        ufficio = vo.Office(self.runs)
        self.evento("s1")
        self.assertEqual(ufficio.scan(), 1)
        percorso = self.runs / "s1" / vo.EVENTS_FILE
        percorso.write_text("{rotto\n" + json.dumps({"session": "s1", "phase": "say", "text": "nuovo"}) + "\n")
        self.assertEqual(ufficio.scan(), 1)  # file ricreato più corto: si rilegge da capo
        originale = Path.stat

        def stat_rotto(self, *a, **kw):
            if self.name == vo.EVENTS_FILE and not kw and not a:
                raise OSError("no")
            return originale(self, *a, **kw)

        with mock.patch.object(Path, "stat", stat_rotto):
            self.assertEqual(ufficio.scan(), 0)

    def test_riga_letta_male(self):
        ufficio = vo.Office(self.runs)
        self.evento("s1")
        ufficio.scan()
        self.assertIsNone(ufficio._read_line("sconosciuta", 0))
        ufficio.files["s1"] = self.runs / "s1" / vo.EVENTS_FILE
        self.assertIsNone(ufficio._read_line("s1", 10**6))  # oltre la fine: riga vuota, non JSON

    def test_evento_completo_non_trovato(self):
        ufficio = vo.Office(self.runs)
        self.assertIsNone(ufficio.full_event(99))
        self.evento("s1")
        ufficio.scan()
        evento_id = ufficio.ids["s1"][0]
        self.assertEqual(ufficio.full_event(evento_id)["id"], evento_id)
        with mock.patch.object(ufficio, "_read_line", return_value=None):
            self.assertIsNone(ufficio.full_event(evento_id))
        self.assertEqual(ufficio.full_event(evento_id, "altra")["session"], "s1")  # sessione sbagliata: cerca ovunque

    def test_sessione_cancellata_sparisce(self):
        ufficio = vo.Office(self.runs)
        self.evento("s1")
        ufficio.scan()
        (self.runs / "s1" / vo.EVENTS_FILE).unlink()
        ufficio.scan()
        self.assertNotIn("s1", ufficio.sessions)
        self.assertEqual(ufficio.recent, [])

    def test_watch_sopravvive_agli_errori(self):
        ufficio = vo.Office(self.runs)

        def dorme(_):
            raise KeyboardInterrupt

        with mock.patch.object(ufficio, "scan", side_effect=RuntimeError("file strano")), \
                mock.patch.object(vo.time, "sleep", side_effect=dorme), mock.patch("builtins.print") as stampa:
            with self.assertRaises(KeyboardInterrupt):
                ufficio.watch()
        self.assertIn("lettura eventi", stampa.call_args.args[0])

    def test_eventi_oltre_il_limite_si_tagliano(self):
        ufficio = vo.Office(self.runs)
        with mock.patch.object(vo, "RECENT_LIMIT", 2):
            for i in range(4):
                ufficio.add({"text": str(i), "project": "p"}, "s1")
        self.assertEqual(len(ufficio.recent), 2)

    def test_progetto_diverso_ignorato(self):
        ufficio = vo.Office(self.runs, project="Mio")
        self.assertIsNone(ufficio.add({"project": "Altro"}, "s1"))
        self.assertIsNotNone(ufficio.add({"project": "mio"}, "s1"))


class AvvisiTest(Base):
    def test_avvisi_per_sessione_ferma_e_interrotta(self):
        avvisi = []
        ufficio = vo.Office(self.runs, notify=lambda titolo, testo: avvisi.append((titolo, testo)))
        ufficio.live = True
        ufficio.sessions = {"ferma": {"project": None, "last": time.time() - 600}, "morta": {"project": "P", "last": 0}}
        with mock.patch.object(ufficio, "summaries", return_value=[
                {"session": "ferma", "status": "ferma?", "outcome": ""},
                {"session": "morta", "status": "x", "outcome": "dead"}]):
            ufficio.check_stalled()
            ufficio.check_stalled()  # una volta sola
        self.assertEqual(len(avvisi), 2)
        self.assertIn("sessione ferma", avvisi[0][0])
        self.assertIn("sessione interrotta", avvisi[1][0])

    def test_avviso_di_fine_sessione(self):
        avvisi = []
        ufficio = vo.Office(self.runs, notify=lambda t, x: avvisi.append((t, x)))
        ufficio.live = True
        ufficio.add({"phase": "session_end", "text": "finita", "project": "P"}, "s1")
        ufficio.add({"phase": "error"}, "s2")
        self.assertEqual(avvisi[0], ("P · s1", "finita"))
        self.assertEqual(avvisi[1][1], "error")

    def test_stato_del_processo_ricontrollato(self):
        ufficio = vo.Office(self.runs)
        self.assertIsNone(ufficio.process_state({"session": "s"}))
        info = {"session": "s", "pid": 5, "started": 1.0}
        with mock.patch.object(vo, "process_alive", return_value=True) as vivo:
            self.assertTrue(ufficio.process_state(info))
            self.assertTrue(ufficio.process_state(info))  # dalla memoria, entro 5 secondi
        vivo.assert_called_once()


if __name__ == "__main__":
    unittest.main()
