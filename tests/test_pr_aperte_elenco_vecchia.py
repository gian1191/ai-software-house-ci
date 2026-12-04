"""Se gh va in errore, l'elenco PR aperte vecchio di oltre 10 minuti non si mostra più."""

import json
import subprocess
import unittest

from tools import pr_aperte_elenco


def _ok(numero):
    dati = [{"number": numero, "title": "PR", "headRefName": "r", "url": "u", "createdAt": "c"}]
    return lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=json.dumps(dati), stderr="")


def _errore(*a, **k):
    return subprocess.CompletedProcess(a, 1, stdout="", stderr="errore")


class ElencoVecchiaTest(unittest.TestCase):
    def setUp(self):
        pr_aperte_elenco._cache = None
        pr_aperte_elenco._cache_timestamp = 0.0

    def test_errore_dopo_poco_tiene_la_lista(self):
        pr_aperte_elenco.elenco(esegui=_ok(1), ora=lambda: 1000.0)
        lista = pr_aperte_elenco.elenco(esegui=_errore, ora=lambda: 1300.0)
        self.assertEqual([p["numero"] for p in lista], [1])

    def test_errore_dopo_dieci_minuti_non_mostra_la_lista_falsa(self):
        pr_aperte_elenco.elenco(esegui=_ok(1), ora=lambda: 1000.0)
        lista = pr_aperte_elenco.elenco(esegui=_errore, ora=lambda: 1000.0 + pr_aperte_elenco.VECCHIA_DOPO + 1)
        self.assertEqual(lista, [])


if __name__ == "__main__":
    unittest.main()
