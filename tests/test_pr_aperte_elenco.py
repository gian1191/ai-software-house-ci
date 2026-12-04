#!/usr/bin/env python3
"""Test per tools/pr_aperte_elenco.py"""
import json
import sys
import subprocess
import unittest
from pathlib import Path

# Aggiunge tools al path per importare il modulo
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import pr_aperte_elenco as modulo


class FakeEsegui:
    """Fake per subprocess.run che registra le chiamate e restituisce risposte controllate."""

    def __init__(self):
        self.chiamate = []
        self.risposte = []

    def aggiungi_risposta(self, stdout: str = "[]", returncode: int = 0):
        """Aggiunge una risposta da restituire alla prossima chiamata."""
        self.risposte.append({"stdout": stdout, "returncode": returncode})

    def __call__(self, *args, **kwargs):
        self.chiamate.append({"args": args, "kwargs": kwargs})
        if self.risposte:
            resp = self.risposte.pop(0)
        else:
            resp = {"stdout": "[]", "returncode": 0}

        class Risultato:
            def __init__(self, stdout, returncode):
                self.stdout = stdout
                self.returncode = returncode

        return Risultato(resp["stdout"], resp["returncode"])


class TestElencoPRAperte(unittest.TestCase):
    def setUp(self):
        # Reset della cache del modulo prima di ogni test
        modulo._cache = None
        modulo._cache_timestamp = 0.0

    def test_due_pr_valide_restituisce_due_voci_con_campi_giusti(self):
        fake = FakeEsegui()
        fake.aggiungi_risposta(stdout=json.dumps([
            {"number": 42, "title": "Fix bug login", "headRefName": "fix/login", "url": "https://github.com/x/y/pull/42", "createdAt": "2024-01-15T10:00:00Z"},
            {"number": 43, "title": "Add feature X", "headRefName": "feat/x", "url": "https://github.com/x/y/pull/43", "createdAt": "2024-01-16T12:00:00Z"},
        ]))

        risultato = modulo.elenco(esegui=fake, ora=lambda: 1000.0, scadenza=120)

        self.assertEqual(len(risultato), 2)
        self.assertEqual(risultato[0]["numero"], 42)
        self.assertEqual(risultato[0]["titolo"], "Fix bug login")
        self.assertEqual(risultato[0]["ramo"], "fix/login")
        self.assertEqual(risultato[0]["url"], "https://github.com/x/y/pull/42")
        self.assertEqual(risultato[0]["creata"], "2024-01-15T10:00:00Z")
        self.assertEqual(risultato[1]["numero"], 43)
        self.assertEqual(risultato[1]["titolo"], "Add feature X")
        # Verifica che esegui sia stato chiamato una volta
        self.assertEqual(len(fake.chiamate), 1)

    def test_cache_hit_entro_scadenza_non_richiama_esegui(self):
        fake = FakeEsegui()
        fake.aggiungi_risposta(stdout=json.dumps([
            {"number": 1, "title": "PR 1", "headRefName": "branch1", "url": "url1", "createdAt": "2024-01-01T00:00:00Z"},
        ]))

        # Prima chiamata: popola la cache
        r1 = modulo.elenco(esegui=fake, ora=lambda: 1000.0, scadenza=120)
        self.assertEqual(len(r1), 1)
        self.assertEqual(len(fake.chiamate), 1)

        # Seconda chiamata entro la scadenza: non deve chiamare esegui
        r2 = modulo.elenco(esegui=fake, ora=lambda: 1050.0, scadenza=120)  # 50 secondi dopo
        self.assertEqual(r2, r1)
        self.assertEqual(len(fake.chiamate), 1)  # Nessuna nuova chiamata

    def test_cache_miss_dopo_scadenza_richiama_esegui(self):
        fake = FakeEsegui()
        fake.aggiungi_risposta(stdout=json.dumps([
            {"number": 1, "title": "PR 1", "headRefName": "branch1", "url": "url1", "createdAt": "2024-01-01T00:00:00Z"},
        ]))
        fake.aggiungi_risposta(stdout=json.dumps([
            {"number": 2, "title": "PR 2", "headRefName": "branch2", "url": "url2", "createdAt": "2024-01-02T00:00:00Z"},
        ]))

        # Prima chiamata
        r1 = modulo.elenco(esegui=fake, ora=lambda: 1000.0, scadenza=120)
        self.assertEqual(r1[0]["numero"], 1)
        self.assertEqual(len(fake.chiamate), 1)

        # Seconda chiamata DOPO la scadenza: deve chiamare di nuovo esegui
        r2 = modulo.elenco(esegui=fake, ora=lambda: 1150.0, scadenza=120)  # 150 secondi dopo > 120
        self.assertEqual(r2[0]["numero"], 2)
        self.assertEqual(len(fake.chiamate), 2)

    def test_json_rotto_restituisce_lista_vuota_prima_volta_e_cache_buona_dopo(self):
        fake = FakeEsegui()
        # Prima risposta: JSON rotto
        fake.aggiungi_risposta(stdout="non è json", returncode=0)
        # Seconda risposta: JSON valido
        fake.aggiungi_risposta(stdout=json.dumps([
            {"number": 5, "title": "PR valida", "headRefName": "branch5", "url": "url5", "createdAt": "2024-01-05T00:00:00Z"},
        ]))
        # Terza risposta: JSON rotto di nuovo
        fake.aggiungi_risposta(stdout="ancora rotto", returncode=0)

        # Prima chiamata: JSON rotto → [] (cache ancora None)
        r1 = modulo.elenco(esegui=fake, ora=lambda: 1000.0, scadenza=120)
        self.assertEqual(r1, [])

        # Seconda chiamata: JSON valido → popola cache
        r2 = modulo.elenco(esegui=fake, ora=lambda: 1050.0, scadenza=120)
        self.assertEqual(len(r2), 1)
        self.assertEqual(r2[0]["numero"], 5)

        # Terza chiamata: JSON rotto → restituisce l'ultima cache buona
        r3 = modulo.elenco(esegui=fake, ora=lambda: 1100.0, scadenza=120)
        self.assertEqual(r3, r2)

    def test_titolo_lungo_tronca_a_120_caratteri(self):
        fake = FakeEsegui()
        titolo_lungo = "A" * 150  # 150 caratteri
        fake.aggiungi_risposta(stdout=json.dumps([{
            "number": 99,
            "title": titolo_lungo,
            "headRefName": "branch-lungo",
            "url": "https://github.com/test/repo/pull/99",
            "createdAt": "2024-01-01T00:00:00Z"
        }]))
        r = modulo.elenco(esegui=fake, ora=lambda: 1000.0, scadenza=120)
        self.assertEqual(len(r), 1)
        self.assertEqual(len(r[0]["titolo"]), 120)
        self.assertEqual(r[0]["titolo"], "A" * 120)

    def test_gh_fallisce_ritorna_cache_buona(self):
        """Se gh fallisce (returncode != 0), ritorna l'ultima cache buona."""
        fake = FakeEsegui()
        # Prima chiamata: successo
        fake.aggiungi_risposta(stdout=json.dumps([{
            "number": 10,
            "title": "PR OK",
            "headRefName": "ok-branch",
            "url": "https://github.com/test/repo/pull/10",
            "createdAt": "2024-01-01T00:00:00Z"
        }]))
        r1 = modulo.elenco(esegui=fake, ora=lambda: 1000.0, scadenza=120)
        self.assertEqual(len(r1), 1)
        self.assertEqual(r1[0]["numero"], 10)

        # Seconda chiamata: gh fallisce (returncode 1)
        fake.aggiungi_risposta(stdout="", returncode=1)
        r2 = modulo.elenco(esegui=fake, ora=lambda: 1100.0, scadenza=120)
        # Deve restituire la cache precedente
        self.assertEqual(r2, r1)

    def test_gh_timeout_ritorna_cache_buona(self):
        """Se gh va in timeout, ritorna l'ultima cache buona."""
        fake = FakeEsegui()
        # Prima chiamata: successo
        fake.aggiungi_risposta(stdout=json.dumps([{
            "number": 11,
            "title": "PR OK",
            "headRefName": "ok-branch",
            "url": "https://github.com/test/repo/pull/11",
            "createdAt": "2024-01-01T00:00:00Z"
        }]))
        r1 = modulo.elenco(esegui=fake, ora=lambda: 1000.0, scadenza=120)
        self.assertEqual(len(r1), 1)

        # Seconda chiamata: timeout
        def esegui_timeout(*args, **kwargs):
            raise subprocess.TimeoutExpired(cmd=args[0], timeout=20)
        r2 = modulo.elenco(esegui=esegui_timeout, ora=lambda: 1100.0, scadenza=120)
        self.assertEqual(r2, r1)

    def test_senza_cache_precedente_ritorna_lista_vuota(self):
        """Se gh fallisce e non c'è cache, ritorna []."""
        fake = FakeEsegui()
        fake.aggiungi_risposta(stdout="", returncode=1)
        r = modulo.elenco(esegui=fake, ora=lambda: 1000.0, scadenza=120)
        self.assertEqual(r, [])

    def test_json_rotto_ritorna_lista_vuota_e_poi_cache(self):
        """JSON malformato → [] prima volta, poi cache buona."""
        fake = FakeEsegui()
        # Prima chiamata: JSON rotto
        fake.aggiungi_risposta(stdout="non è json")
        r1 = modulo.elenco(esegui=fake, ora=lambda: 1000.0, scadenza=120)
        self.assertEqual(r1, [])

        # Seconda chiamata: JSON valido
        fake.aggiungi_risposta(stdout=json.dumps([{
            "number": 12,
            "title": "PR valida",
            "headRefName": "valida",
            "url": "https://github.com/test/repo/pull/12",
            "createdAt": "2024-01-01T00:00:00Z"
        }]))
        r2 = modulo.elenco(esegui=fake, ora=lambda: 1100.0, scadenza=120)
        self.assertEqual(len(r2), 1)
        self.assertEqual(r2[0]["numero"], 12)

        # Terza chiamata: JSON rotto di nuovo → cache buona
        fake.aggiungi_risposta(stdout="ancora rotto")
        r3 = modulo.elenco(esegui=fake, ora=lambda: 1200.0, scadenza=120)
        self.assertEqual(r3, r2)


if __name__ == "__main__":
    unittest.main()
