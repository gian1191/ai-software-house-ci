"""Gli storici degli errori stanno nello stato del grafo (checkpoint), non nell'oggetto HouseNodes."""
import json
import unittest
from pathlib import Path

import orchestrator
from tools import errori_ripetuti, sintassi_rotta

ERRORE = 'tools/a.py:8: error: Item "None" of "str | None" has no attribute "lower"  [union-attr]\n'


class TestErroriRipetutiStato(unittest.TestCase):
    def test_conversioni_di_andata_e_ritorno(self):
        sint = [{"b.py", "a.py"}, set()]
        self.assertEqual(sintassi_rotta.a_liste(sint), [["a.py", "b.py"], []])
        self.assertEqual(sintassi_rotta.da_liste(sintassi_rotta.a_liste(sint)), sint)
        self.assertEqual(sintassi_rotta.da_liste(None), [])
        firme = [errori_ripetuti.firma(ERRORE)]
        self.assertEqual(errori_ripetuti.da_liste(errori_ripetuti.a_liste(firme)), firme)

    def test_le_liste_si_salvano_come_json(self):
        stato = {"sintassi_rotta": sintassi_rotta.a_liste([{"a.py"}]),
                 "firme_errori": errori_ripetuti.a_liste([errori_ripetuti.firma(ERRORE)])}
        self.assertEqual(json.loads(json.dumps(stato)), stato)

    def test_ripetuti_funziona_dopo_il_giro_nello_stato(self):
        giro = sintassi_rotta.da_liste(json.loads(json.dumps(sintassi_rotta.a_liste([{"a.py"}, {"a.py"}]))))
        self.assertEqual(sintassi_rotta.ripetuti(giro, 2), ["a.py"])
        firme = errori_ripetuti.da_liste(json.loads(json.dumps(
            errori_ripetuti.a_liste([errori_ripetuti.firma(ERRORE)] * 2))))
        self.assertEqual(errori_ripetuti.ripetuti(firme, 2), ["tools/a.py"])

    def test_stato_iniziale_ha_le_chiavi_vuote(self):
        stato = orchestrator.initial_state("x", "s")
        for chiave in ("sintassi_rotta", "firme_errori", "conteggi_errori"):
            self.assertEqual(stato[chiave], [])

    def test_il_nodo_non_tiene_piu_storici_nell_oggetto(self):
        src = Path(orchestrator.__file__).read_text(encoding="utf-8")
        for nome in ("self.sintassi_rotta", "self.firme_errori", "self.conteggi_errori"):
            self.assertNotIn(nome, src)


if __name__ == "__main__":
    unittest.main()
