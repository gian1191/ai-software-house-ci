"""Developer: ultimi rami rari (ritocchi dopo SEARCH sbagliato, blocchi scartati, diff, file vietati, immagini che falliscono)."""
import unittest
from unittest import mock

import orchestrator as orch
from tests.test_orchestrator_developer_rami import EDIT, SEARCH_SBAGLIATO, Base
from tests.test_copertura_orchestrator_riscrittura import sviluppa as sviluppa_py
from tools import workspace

FUNZIONE = "FILE: a.py\nFUNZIONE: due\ndef due():\n    return 22\n>>>>>>> FINE\n"
SBAGLIATO_PY = "FILE: a.py\n<<<<<<< SEARCH\nnon esiste\n=======\nx\n>>>>>>> REPLACE\n"


def con_immagini(self):
    orig = orch.load_config

    def conf(p):
        c = orig(p)
        c["images"] = {"enabled": True, "max_images": 2}
        return c
    p = mock.patch.object(orch, "load_config", conf)
    p.start()
    self.addCleanup(p.stop)


class RitocchiTest(unittest.TestCase):
    def test_dopo_search_sbagliato_si_applicano_i_blocchi_funzione(self):
        update, chiamate, testo = sviluppa_py([SBAGLIATO_PY, FUNZIONE])
        self.assertEqual(len(chiamate), 2)
        self.assertIn("return 22", testo)


class BloccoScartatoTest(Base):
    def test_blocco_valido_e_blocco_scartato_vanno_insieme(self):
        scartato = "FILE: b.txt\n<<<<<<< SEARCH\nnon esiste\n=======\nx\n>>>>>>> REPLACE\n"
        update, _, testo = self.sviluppa([EDIT + "\n" + scartato])
        self.assertEqual(testo, "due\n")
        self.assertIn("Blocchi non applicati", update["conversation"][0]["content"])

    def test_risposta_con_diff(self):
        with mock.patch.object(workspace, "extract_diff", return_value="PATCH"), \
                mock.patch.object(workspace, "apply_diff") as ad:
            self.sviluppa(["niente blocchi"])
        ad.assert_called()

    def test_search_sbagliato_conta_anche_se_il_blocco_solleva(self):
        with mock.patch.object(workspace, "apply_edits_partial", side_effect=ValueError("SEARCH non corrisponde")):
            update, _, _ = self.sviluppa([EDIT])
        self.assertEqual(update["search_errors"], 1)


class FileVietatiTest(Base):
    def test_file_vietati_si_rimettono(self):
        with mock.patch.object(orch.file_vietati, "ripristina_vietati", return_value=["a.txt"]), \
                mock.patch.object(orch.visual_office, "emit") as emit:
            self.sviluppa([EDIT], base_sha="x")
        self.assertTrue(any("Rimessi" in str(c) for c in emit.call_args_list))


class ImmaginiFalliteTest(Base):
    def test_richiesta_immagini_che_fallisce_non_ferma(self):
        con_immagini(self)
        import tools.imagegen as ig
        with mock.patch.object(ig, "parse_image_requests", side_effect=RuntimeError("giù")):
            update, _, testo = self.sviluppa([EDIT])
        self.assertEqual(testo, "due\n")

    def test_immagini_mancanti_che_falliscono_non_fermano(self):
        con_immagini(self)
        import tools.imagegen as ig
        with mock.patch.object(ig, "missing_image_requests", side_effect=RuntimeError("giù")):
            update, _, testo = self.sviluppa([EDIT])
        self.assertEqual(testo, "due\n")


class QaMobileSenzaProveTest(unittest.TestCase):
    def test_approvazione_finale_senza_prove_visive_si_respinge(self):
        import io
        from contextlib import redirect_stdout
        from tests.test_orchestrator_nodi_finti import nodi, stato
        n = nodi()
        n.config["mobile"] = {"max_steps": 0}
        with mock.patch.object(n, "mobile_target", return_value=(mock.MagicMock(), mock.MagicMock())), \
                mock.patch.object(orch, "call_free_model", return_value='{"approved": true, "feedback": "ok"}'), \
                mock.patch.object(orch, "close_mobile_session"), \
                mock.patch.object(orch.visual_office, "emit"), redirect_stdout(io.StringIO()):
            esito = n.mobile_inspection(stato(), "istruzione", "prompt")
        self.assertIn("non ha mostrato prove visive", esito)


class ArcoDopoSonarTest(unittest.TestCase):
    def test_dopo_sonar_si_sceglie_dev_fine_o_revisione(self):
        import tempfile
        from pathlib import Path
        from langgraph.graph import StateGraph
        config = orch.load_config(Path(tempfile.gettempdir()))
        config["workflow"]["pipeline_separata"] = True
        viste = {}
        originale = StateGraph.add_conditional_edges

        def cattura(self, source, path, *a, **k):
            viste[source] = path
            return originale(self, source, path, *a, **k)
        with mock.patch.object(StateGraph, "add_conditional_edges", cattura):
            orch.build_graph(config)
        dopo = viste[orch.SONAR]
        with mock.patch.object(orch.visual_office, "route", side_effect=lambda src, target, *a: target):
            self.assertEqual(dopo({"checks_failed": True, "cycle": 0}), orch.DEV)
            self.assertEqual(dopo({"checks_failed": True, "cycle": 99}), orch.END)
            self.assertIn(dopo({"checks_failed": False}), (orch.QA, orch.PENTEST))


class AvvioDaScriptTest(unittest.TestCase):
    def test_blocco_main_chiama_main(self):
        from pathlib import Path
        sorgente = Path(orch.__file__)
        righe = sorgente.read_text().splitlines()
        n = next(i for i in range(len(righe) - 1, 0, -1) if righe[i - 1].startswith('if __name__ == "__main__"'))
        chiamato = mock.Mock()
        codice = compile("\n" * (n - 1) + 'if __name__ == "__main__":\n    main()\n', str(sorgente), "exec")
        exec(codice, {"__name__": "__main__", "main": chiamato})
        chiamato.assert_called_once()
