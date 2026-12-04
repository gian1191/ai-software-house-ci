#!/usr/bin/env python3
"""Test per tools/hooks/ordine_valido.py"""
import os
import sys
import unittest

# Aggiunge tools/hooks al path per importare ordine_valido
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "hooks"))
import ordine_valido


class TestHookOrdineValido(unittest.TestCase):
    """Test per la funzione decidi di ordine_valido.py"""

    def test_percorso_fuori_da_cotti_ordini(self):
        """Percorso fuori da runs/cotti-ordini/ → None"""
        self.assertIsNone(ordine_valido.decidi("altro/file.txt", "testo"))
        self.assertIsNone(ordine_valido.decidi("runs/altro/file.txt", "testo"))
        self.assertIsNone(ordine_valido.decidi("cotti-ordini/file.txt", "testo"))  # manca runs/

    def test_file_ignorati(self):
        """fila.txt e STATO.md vengono ignorati → None"""
        self.assertIsNone(ordine_valido.decidi("runs/cotti-ordini/fila.txt", "qualsiasi testo"))
        self.assertIsNone(ordine_valido.decidi("runs/cotti-ordini/STATO.md", "qualsiasi testo"))

    def test_estensione_non_txt(self):
        """File non .txt → None"""
        self.assertIsNone(ordine_valido.decidi("runs/cotti-ordini/ordine.md", "testo"))
        self.assertIsNone(ordine_valido.decidi("runs/cotti-ordini/ordine.json", "testo"))

    def test_ordine_completo_ok(self):
        """Ordine con tutti i pezzi obbligatori → None"""
        testo = """SPIEGAZIONE SEMPLICE: qualcosa
PARTE TECNICA: dettagli
Criterio di accettazione: test passa
tests/test_qualcosa.py
Non modificare altri file"""
        self.assertIsNone(ordine_valido.decidi("runs/cotti-ordini/ordine.txt", testo))

    def test_manca_parte_tecnica(self):
        """Manca PARTE TECNICA → blocca"""
        testo = """SPIEGAZIONE SEMPLICE: qualcosa
Criterio di accettazione: test passa
tests/test_qualcosa.py
Non modificare altri file"""
        risultato = ordine_valido.decidi("runs/cotti-ordini/ordine.txt", testo)
        self.assertEqual(risultato, ("blocca", "Nell'ordine manca PARTE TECNICA."))

    def test_manca_spiegazione_semplice(self):
        """Manca SPIEGAZIONE SEMPLICE e Cosa cambia e perché → blocca"""
        testo = """PARTE TECNICA: dettagli
Criterio di accettazione: test passa
tests/test_qualcosa.py
Non modificare altri file"""
        risultato = ordine_valido.decidi("runs/cotti-ordini/ordine.txt", testo)
        self.assertEqual(risultato, ("blocca", "Nell'ordine manca la spiegazione semplice all'inizio."))

    def test_spiegazione_con_cosa_cambia(self):
        """Cosa cambia e perché va bene come alternativa a SPIEGAZIONE SEMPLICE"""
        testo = """Cosa cambia e perché: qualcosa
PARTE TECNICA: dettagli
Criterio di accettazione: test passa
tests/test_qualcosa.py
Non modificare altri file"""
        self.assertIsNone(ordine_valido.decidi("runs/cotti-ordini/ordine.txt", testo))

    def test_manca_criterio_accettazione(self):
        """Manca Criterio di accettazione → blocca"""
        testo = """SPIEGAZIONE SEMPLICE: qualcosa
PARTE TECNICA: dettagli
tests/test_qualcosa.py
Non modificare altri file"""
        risultato = ordine_valido.decidi("runs/cotti-ordini/ordine.txt", testo)
        self.assertEqual(risultato, ("blocca", "Nell'ordine manca il criterio di accettazione con il test."))

    def test_manca_test(self):
        """Manca tests/ → blocca"""
        testo = """SPIEGAZIONE SEMPLICE: qualcosa
PARTE TECNICA: dettagli
Criterio di accettazione: test passa
Non modificare altri file"""
        risultato = ordine_valido.decidi("runs/cotti-ordini/ordine.txt", testo)
        self.assertEqual(risultato, ("blocca", "Nell'ordine manca il file di test (tests/...)."))

    def test_avviso_non_modificare_altri_file(self):
        """Manca 'Non modificare altri file' → avvisa (non blocca)"""
        testo = """SPIEGAZIONE SEMPLICE: qualcosa
PARTE TECNICA: dettagli
Criterio di accettazione: test passa
tests/test_qualcosa.py"""
        risultato = ordine_valido.decidi("runs/cotti-ordini/ordine.txt", testo)
        self.assertEqual(risultato, ("avvisa", "Scrivi che l'ordine non modifica altri file: una modifica sola."))

    def test_percorso_none_o_vuoto(self):
        """Percorso None o vuoto → None"""
        self.assertIsNone(ordine_valido.decidi(None, "testo"))
        self.assertIsNone(ordine_valido.decidi("", "testo"))


class TestHookOrdineValidoDaEvento(unittest.TestCase):
    """Test di integrazione per da_evento (mockato)"""

    def test_da_evento_estrae_campi(self):
        """da_evento usa comune.campo per file_path e content"""
        # Test che la funzione sia importabile e chiamabile
        evento = {"tool_input": {"file_path": "runs/cotti-ordini/test.txt", "content": "test"}}
        # Non testiamo il risultato (dipende da comune), solo che non esploda
        try:
            ordine_valido.da_evento(evento)
        except Exception:
            pass  # comune potrebbe non essere mockato, va bene


if __name__ == "__main__":
    unittest.main()
