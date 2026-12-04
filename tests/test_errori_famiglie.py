"""Stesso difetto ciclo dopo ciclo (sessioni 021555, 092646, 095541, 102711, 142447 del 25/11): famiglie, istruzione, stop."""
import unittest
from pathlib import Path

from tools import errori_famiglie as ef

RADICE = Path(__file__).resolve().parent.parent


class Riconoscimento(unittest.TestCase):
    def test_nessuna_modifica(self):
        for t in ("Le modifiche non sono state applicate: nessun blocco applicato: tools/x.py",
                  "Le modifiche non sono state applicate: le modifiche non cambiano nessun file",
                  "Nessuna modifica al codice: implementa il task."):
            self.assertEqual(ef.famiglia(t), ef.NESSUNA_MODIFICA)

    def test_doppioni(self):
        self.assertEqual(ef.famiglia("- tools/p.py: «in_main» è definito più volte nel file"), ef.DOPPIONI)

    def test_modulo_scambiato_per_test(self):
        self.assertEqual(ef.famiglia("tools/test_ombra.py non contiene nessuna funzione test_…"), ef.MODULO_TEST)

    def test_nome_inesistente(self):
        self.assertEqual(ef.famiglia("tests/t.py:169: pra.decid_ai non esiste in tools/p.py: scrivila"), ef.NOME_INESISTENTE)

    def test_mypy_e_altro(self):
        self.assertEqual(ef.famiglia("Lint .venv/bin/python -m ruff check fallito (exit 1)"), ef.TIPI_LINT)
        self.assertEqual(ef.famiglia("qualcosa di nuovo"), ef.ALTRO)
        self.assertEqual(ef.famiglia(""), ef.ALTRO)


class Ripetizioni(unittest.TestCase):
    def test_di_fila(self):
        self.assertEqual(ef.di_fila([]), 0)
        self.assertEqual(ef.di_fila(["altro", "doppio", "doppio"]), 2)
        self.assertEqual(ef.di_fila(["doppio", "altro"], "doppio"), 0)

    def test_istruzione_alla_seconda_volta(self):
        self.assertIsNone(ef.ripetuta([ef.NESSUNA_MODIFICA]))
        self.assertEqual(ef.ripetuta([ef.ALTRO, ef.NESSUNA_MODIFICA, ef.NESSUNA_MODIFICA]), ef.NESSUNA_MODIFICA)
        self.assertIn("FILE NUOVO", ef.istruzione(ef.NESSUNA_MODIFICA))
        self.assertIn("test_", ef.istruzione(ef.MODULO_TEST))

    def test_mypy_non_ha_istruzione_e_non_ferma(self):
        self.assertIsNone(ef.ripetuta([ef.TIPI_LINT] * 5))
        self.assertFalse(ef.da_fermare([ef.TIPI_LINT] * 9))

    def test_stop_alla_quarta(self):
        self.assertFalse(ef.da_fermare([ef.DOPPIONI] * 3))
        self.assertTrue(ef.da_fermare([ef.DOPPIONI] * 4))
        self.assertFalse(ef.da_fermare([ef.DOPPIONI] * 4 + [ef.ALTRO]))
        self.assertFalse(ef.da_fermare([]))

    def test_un_ciclo_altro_in_mezzo_non_azzera_la_serie(self):
        nm, altro = ef.NESSUNA_MODIFICA, ef.ALTRO
        self.assertEqual(ef.di_fila([nm, nm, altro, nm, nm]), 4)
        self.assertTrue(ef.da_fermare([nm, nm, altro, nm, nm]))
        self.assertEqual(ef.ripetuta([nm, altro, nm]), nm)
        # se l'ultimo ciclo è «altro» il difetto è cambiato: la serie è finita
        self.assertFalse(ef.da_fermare([nm, nm, nm, nm, altro]))
        self.assertEqual(ef.di_fila([nm, nm, altro], nm), 0)
        # famiglie diverse restano separate
        self.assertFalse(ef.da_fermare([nm, nm, ef.DOPPIONI, altro, ef.DOPPIONI, ef.DOPPIONI]))

    def test_aggiorna_tiene_le_ultime(self):
        s = []
        for _ in range(20):
            s = ef.aggiorna(s, "nessun blocco applicato")
        self.assertEqual(len(s), 12)
        self.assertTrue(ef.da_fermare(s))
        self.assertIn("blocchi", ef.causa(ef.NESSUNA_MODIFICA))


class Aggancio(unittest.TestCase):
    def test_orchestrator_la_usa(self):
        src = (RADICE / "orchestrator.py").read_text(encoding="utf-8")
        for pezzo in ("errori_famiglie.aggiorna(state.get(\"famiglie_errori\")", "errori_famiglie.da_fermare(",
                      "errori_famiglie.ripetuta(", "controllo_ordine.avvisi(", "\"famiglie_errori\": []"):
            self.assertIn(pezzo, src)

    def test_la_sessione_si_ferma_al_quarto_difetto_uguale(self):
        import orchestrator
        stato = {"famiglie_errori": [ef.NESSUNA_MODIFICA] * 4, "stalled": 0, "cycle": 4}
        self.assertTrue(orchestrator.out_of_cycles(stato, 3))
        stato["famiglie_errori"] = [ef.NESSUNA_MODIFICA] * 3
        self.assertFalse(orchestrator.out_of_cycles(stato, 3))

    def test_fail_registra_la_famiglia(self):
        import orchestrator
        out = orchestrator.HouseNodes.fail({"cycle": 1, "famiglie_errori": [ef.ALTRO]}, "nessun blocco applicato")
        self.assertEqual(out["famiglie_errori"], [ef.ALTRO, ef.NESSUNA_MODIFICA])


if __name__ == "__main__":
    unittest.main()
