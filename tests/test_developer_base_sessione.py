"""B99: il Developer passa il punto di partenza della sessione (base_sha) a ogni apply_edits_partial.

Se qualcuno rimette lì un ramo fisso come origin/main, un file nato solo in sviluppo torna a sembrare nuovo
e il modello lo può riscrivere da zero: queste prove diventano rosse.
"""
from unittest import mock

from tests.test_orchestrator_developer_rami import EDIT, SEARCH_SBAGLIATO, Base
from tools import workspace

BASE = "cafe1234"
FUNZIONE = "FILE: a.py\nFUNZIONE: due\ndef due():\n    return 22\n>>>>>>> FINE\n"


class BaseDellaSessioneTest(Base):
    def basi_passate(self, risposte):
        """Le basi date ad apply_edits_partial durante un ciclo del Developer."""
        with mock.patch.object(workspace, "apply_edits_partial", wraps=workspace.apply_edits_partial) as spia:
            self.sviluppa(risposte, base_sha=BASE)
        return [c.kwargs.get("base", c.args[3] if len(c.args) > 3 else None) for c in spia.call_args_list]

    def test_blocchi_normali(self):
        self.assertEqual(self.basi_passate([EDIT]), [BASE])

    def test_ritocchi_dopo_search_sbagliato(self):
        # SEARCH sbagliato, poi il file intero con un blocco FUNZIONE: seconda chiamata, stessa base
        self.assertEqual(self.basi_passate([SEARCH_SBAGLIATO, FUNZIONE]), [BASE, BASE])
