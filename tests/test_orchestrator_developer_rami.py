"""Rami meno battuti del Developer: correzioni dopo i controlli, richiesta troppo grande, SEARCH sbagliato, file intero."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tools import workspace

EDIT = "FILE: a.txt\n<<<<<<< SEARCH\nuno\n=======\ndue\n>>>>>>> REPLACE\n"
SEARCH_SBAGLIATO = "FILE: a.txt\n<<<<<<< SEARCH\nnon esiste\n=======\nx\n>>>>>>> REPLACE\n"
FILE_INTERO = "FILE: a.txt\n<<<<<<< SEARCH\n=======\ndue\n>>>>>>> REPLACE\n"


class Base(unittest.TestCase):
    def sviluppa(self, risposte, contenuto="uno\n", commit="abc123", **stato_extra):
        risposte = iter(risposte)
        chiamate = []

        def finto(messages, project_context=None, **kwargs):
            chiamate.append(messages)
            esito = next(risposte)
            if isinstance(esito, Exception):
                raise esito
            return esito

        with tempfile.TemporaryDirectory() as tmp:
            progetto = Path(tmp)
            (progetto / "a.txt").write_text(contenuto)
            config = orch.load_config(progetto)
            config["memory"]["enabled"] = False
            nodi = orch.HouseNodes(config)
            stato = {**orch.initial_state("t", "s"), "worktree": tmp, "dev_task": "Cambia uno in due",
                     "selection": {"files": ["a.txt"], "keywords": []}, "cycle": 1, **stato_extra}
            with mock.patch.object(orch, "call_free_model", finto), \
                    mock.patch.object(workspace, "commit_all", return_value=commit), \
                    mock.patch.object(orch.log, "warning"):
                try:
                    update = nodi.developer(stato)
                except Exception as err:  # noqa: BLE001
                    update = err
            testo = (progetto / "a.txt").read_text()
        return update, chiamate, testo


class DopoIControlliTest(Base):
    def test_il_feedback_dei_controlli_entra_nell_istruzione(self):
        update, chiamate, testo = self.sviluppa([EDIT], checks_failed=True, feedback="mypy: a.py:1 errore di tipo")
        istruzione = "\n".join(m["content"] for m in chiamate[0] if isinstance(m.get("content"), str))
        self.assertIn("I controlli automatici hanno bloccato il ciclo", istruzione)
        self.assertIn("errore di tipo", istruzione)
        self.assertEqual(testo, "due\n")
        self.assertEqual(update["head_sha"], "abc123")
        self.assertEqual(len(update["conteggi_errori"]), 1)

    def test_stesso_errore_piu_volte_chiede_il_file_intero(self):
        feedback = "a.txt:1: error: stesso problema"
        firma = orch.errori_ripetuti.firma(feedback)
        update, chiamate, _ = self.sviluppa([EDIT], checks_failed=True, feedback=feedback,
                                            firme_errori=orch.errori_ripetuti.a_liste([firma]),
                                            conteggi_errori=[3, 3, 3])
        istruzione = "\n".join(m["content"] for m in chiamate[0] if isinstance(m.get("content"), str))
        self.assertIn("a.txt", istruzione)
        self.assertEqual(update["edit_error"], "")

    def test_errori_della_sessione_si_ricordano(self):
        _, chiamate, _ = self.sviluppa([EDIT], session_errors=["errore di prima"])
        istruzione = "\n".join(m["content"] for m in chiamate[0] if isinstance(m.get("content"), str))
        self.assertIn("NON ripeterli", istruzione)


class RichiestaTroppoGrandeTest(Base):
    def test_riprova_con_meta_contesto(self):
        grande = orch.AllModelsFailed("richiesta troppo grande per tutti: too large 413")
        update, chiamate, testo = self.sviluppa([grande, EDIT])
        self.assertEqual(len(chiamate), 2)
        self.assertEqual(testo, "due\n")

    def test_altro_errore_dei_modelli_si_propaga(self):
        update, _, _ = self.sviluppa([orch.AllModelsFailed("tutti giù")])
        self.assertIsInstance(update, orch.AllModelsFailed)


class ModificheNonApplicateTest(Base):
    def test_search_sbagliato_chiede_il_file_intero(self):
        update, chiamate, testo = self.sviluppa([SEARCH_SBAGLIATO, FILE_INTERO])
        self.assertEqual(len(chiamate), 2)
        self.assertEqual(testo, "due\n")
        self.assertEqual(update["search_errors"], 1)
        self.assertEqual(update["edit_error"], "")

    def test_nessun_blocco_applicato_resta_errore(self):
        update, _, testo = self.sviluppa([SEARCH_SBAGLIATO, "niente di utile"], contenuto="uno\n" * 400)
        self.assertNotEqual(update["edit_error"], "")
        self.assertIn("Modifiche non applicate", update["conversation"][0]["content"])

    def test_risposta_senza_formato_dopo_i_tentativi(self):
        update, chiamate, _ = self.sviluppa(["boh", "boh", "boh"])
        self.assertIn("nessuna modifica nel formato", update["edit_error"])
        self.assertEqual(len(chiamate), 3)

    def test_blocco_con_search_non_piu_presente_chiede_il_file_intero(self):
        update, chiamate, testo = self.sviluppa([EDIT, FILE_INTERO], contenuto="due\n")
        self.assertEqual(testo, "due\n")
        self.assertEqual(len(chiamate), 2)

    def test_modifica_senza_effetto_chiede_il_file_intero(self):
        inutile = "FILE: a.txt\n<<<<<<< SEARCH\nuno\n=======\nuno\n>>>>>>> REPLACE\n"
        update, chiamate, _ = self.sviluppa([inutile, FILE_INTERO], commit="")
        self.assertGreaterEqual(len(chiamate), 1)

    def test_errore_dell_area_di_lavoro_e_infrastruttura(self):
        with mock.patch.object(workspace, "apply_edits_partial", side_effect=workspace.WorkspaceError("git rotto")):
            update, _, _ = self.sviluppa([EDIT])
        self.assertIsInstance(update, orch.InfraError)

    def test_design_md_protetto_si_ignora(self):
        design = "FILE: DESIGN.md\n<<<<<<< SEARCH\n=======\nnuovo\n>>>>>>> REPLACE\n"
        with mock.patch.object(orch.HouseNodes, "protected_for", return_value=["DESIGN.md"]):
            update, chiamate, _ = self.sviluppa([design, EDIT])
        self.assertEqual(len(chiamate), 2)
        self.assertEqual(update["edit_error"], "")


if __name__ == "__main__":
    unittest.main()
