"""Developer: risposte tagliate più volte e riscritture del file intero che perdono codice o hanno doppioni."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tools import workspace

ORIGINALE = "def uno():\n    return 1\n\n\ndef due():\n    return 2\n"
SEARCH_SBAGLIATO = "FILE: a.py\n<<<<<<< SEARCH\nnon esiste\n=======\nx\n>>>>>>> REPLACE\n"


def intero(testo):
    return f"FILE: a.py\n<<<<<<< SEARCH\n=======\n{testo}>>>>>>> REPLACE\n"


def sviluppa(risposte, contenuto=ORIGINALE):
    risposte = iter(risposte)
    chiamate = []

    def finto(messages, project_context=None, **kwargs):
        chiamate.append(messages)
        return next(risposte)

    with tempfile.TemporaryDirectory() as tmp:
        progetto = Path(tmp)
        (progetto / "a.py").write_text(contenuto)
        config = orch.load_config(progetto)
        config["memory"]["enabled"] = False
        nodi = orch.HouseNodes(config)
        stato = {**orch.initial_state("t", "s"), "worktree": tmp, "dev_task": "Cambia uno",
                 "selection": {"files": ["a.py"], "keywords": []}, "cycle": 1}
        with mock.patch.object(orch, "call_free_model", finto), \
                mock.patch.object(workspace, "commit_all", return_value="abc"), \
                mock.patch.object(orch.log, "warning"):
            try:
                update = nodi.developer(stato)
            except Exception as err:  # noqa: BLE001
                update = err
        testo = (progetto / "a.py").read_text()
    return update, chiamate, testo


class RiscritturaTest(unittest.TestCase):
    def test_riscrittura_che_cancella_una_funzione_si_annulla(self):
        senza_due = "def uno():\n    return 1\n"
        update, chiamate, testo = sviluppa([SEARCH_SBAGLIATO, intero(senza_due)])
        self.assertEqual(testo, ORIGINALE)
        self.assertEqual(len(chiamate), 2)
        self.assertIn("due", str(update.get("edit_error", "")) + str(update))

    def test_riscrittura_con_doppioni_chiede_di_rifarla(self):
        doppia = ORIGINALE + "\n\ndef due():\n    return 3\n"
        giusta = ORIGINALE.replace("return 1", "return 10")
        update, chiamate, testo = sviluppa([SEARCH_SBAGLIATO, intero(doppia), intero(giusta)])
        self.assertEqual(len(chiamate), 3)
        self.assertEqual(testo, giusta)


class RispostaTagliataTest(unittest.TestCase):
    def test_dopo_due_richieste_di_continuare_si_smette(self):
        tagliata = "FILE: a.py\n<<<<<<< SEARCH\ndef uno():\n=======\ndef uno():\n    return 5\n"
        update, chiamate, _ = sviluppa([tagliata] * 6)
        self.assertGreaterEqual(len(chiamate), 3)


if __name__ == "__main__":
    unittest.main()
