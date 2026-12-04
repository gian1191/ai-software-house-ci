"""Test per la macchina a stati della sessione."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.stati_sessione import (
    STATI,
    TRANSIZIONI,
    MAX_RIFACIMENTI,
    NOME_FILE,
    puo_passare,
    rifacimenti,
    cambia,
    leggi,
    registra,
    ultima_causa,
)


class TestStatiSessione(unittest.TestCase):
    def test_in_corso_approvata_ok(self):
        """Da 'in corso' si può passare ad 'approvata'."""
        self.assertTrue(puo_passare("in corso", "approvata"))

    def test_in_corso_scartata_non_permesso(self):
        """Da 'in corso' NON si può passare direttamente a 'scartata'."""
        self.assertFalse(puo_passare("in corso", "scartata"))

    def test_non_approvata_senza_causa_valueerror(self):
        """Passare a 'non approvata' senza causa solleva ValueError."""
        corrente = {"stato": "in corso", "storico": []}
        with self.assertRaises(ValueError) as cm:
            cambia(corrente, "non approvata", "", "2024-01-01T00:00:00")
        self.assertIn("causa obbligatoria", str(cm.exception))

    def test_non_approvata_con_causa_da_rifare_in_corso_ok(self):
        """Flusso: in corso -> non approvata (con causa) -> da rifare -> in corso.
        Lo storico deve avere 3 voci con causa e data.
        """
        adesso = "2024-01-01T00:00:00"
        # in corso -> non approvata
        s1 = cambia({"stato": "in corso", "storico": []}, "non approvata", "codice non conforme", adesso)
        self.assertEqual(s1["stato"], "non approvata")
        self.assertEqual(len(s1["storico"]), 1)
        self.assertEqual(s1["storico"][0]["da"], "in corso")
        self.assertEqual(s1["storico"][0]["a"], "non approvata")
        self.assertEqual(s1["storico"][0]["causa"], "codice non conforme")
        self.assertEqual(s1["storico"][0]["quando"], adesso)

        # non approvata -> da rifare
        s2 = cambia(s1, "da rifare", "manca test", adesso)
        self.assertEqual(s2["stato"], "da rifare")
        self.assertEqual(len(s2["storico"]), 2)

        # da rifare -> in corso
        s3 = cambia(s2, "in corso", "corretto", adesso)
        self.assertEqual(s3["stato"], "in corso")
        self.assertEqual(len(s3["storico"]), 3)

        # Verifica che le cause e le date siano presenti in tutte e 3 le voci
        for voce in s3["storico"]:
            self.assertIn("causa", voce)
            self.assertIn("quando", voce)
            self.assertTrue(voce["causa"])
            self.assertTrue(voce["quando"])

    def test_max_rifacimenti_blocca_terzo_da_rifare(self):
        """Dopo 2 passaggi a 'da rifare', il terzo fallisce ma 'spezzata' e 'scartata' vanno."""
        adesso = "2024-01-01T00:00:00"
        # Primo ciclo: in corso -> non approvata -> da rifare -> in corso
        s = cambia({"stato": "in corso", "storico": []}, "non approvata", "causa 1", adesso)
        s = cambia(s, "da rifare", "causa 2", adesso)
        s = cambia(s, "in corso", "causa 3", adesso)

        # Secondo ciclo: in corso -> non approvata -> da rifare -> in corso
        s = cambia(s, "non approvata", "causa 4", adesso)
        s = cambia(s, "da rifare", "causa 5", adesso)
        s = cambia(s, "in corso", "causa 6", adesso)

        # Terzo tentativo di andare a 'da rifare' deve fallire
        s = cambia(s, "non approvata", "causa 7", adesso)
        with self.assertRaises(ValueError) as cm:
            cambia(s, "da rifare", "causa 8", adesso)
        self.assertIn("già rifatta 2 volte", str(cm.exception))

        # Ma 'spezzata' e 'scartata' devono funzionare
        s_spezzata = cambia(s, "spezzata", "troppi tentativi", adesso)
        self.assertEqual(s_spezzata["stato"], "spezzata")

        s_scartata = cambia(s, "scartata", "chiuso", adesso)
        self.assertEqual(s_scartata["stato"], "scartata")

    def test_approvata_e_scartata_non_cambiano_piu(self):
        """Stati terminali: 'approvata' e 'scartata' non hanno transizioni uscenti."""
        adesso = "2024-01-01T00:00:00"
        # Approvata
        s = cambia({"stato": "in corso", "storico": []}, "approvata", "", adesso)
        self.assertEqual(s["stato"], "approvata")
        with self.assertRaises(ValueError):
            cambia(s, "in corso", "qualcosa", adesso)
        with self.assertRaises(ValueError):
            cambia(s, "non approvata", "qualcosa", adesso)

        # Scartata
        s2 = cambia({"stato": "in corso", "storico": []}, "non approvata", "causa", adesso)
        s2 = cambia(s2, "scartata", "chiuso", adesso)
        self.assertEqual(s2["stato"], "scartata")
        with self.assertRaises(ValueError):
            cambia(s2, "in corso", "qualcosa", adesso)
        with self.assertRaises(ValueError):
            cambia(s2, "da rifare", "qualcosa", adesso)

    def test_cambia_non_muta_dict_ingresso(self):
        """La funzione cambia non modifica il dizionario passato in ingresso."""
        originale = {"stato": "in corso", "storico": [{"da": "x", "a": "y", "causa": "c", "quando": "t"}]}
        storico_originale = list(originale["storico"])
        _ = cambia(originale, "approvata", "", "2024-01-01T00:00:00")
        self.assertEqual(originale["stato"], "in corso")
        self.assertEqual(originale["storico"], storico_originale)

    def test_registra_scrive_file_e_rileggendo_ritrova_stato(self):
        """registra scrive il file JSON e rileggendolo si ritrova lo stesso stato."""
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp) / "sessione1"
            adesso = "2024-01-01T00:00:00"

            # Prima registrazione: in corso -> non approvata
            s1 = registra(cartella, "non approvata", "codice non conforme", adesso)
            self.assertEqual(s1["stato"], "non approvata")
            self.assertEqual(len(s1["storico"]), 1)

            # Seconda registrazione: non approvata -> da rifare
            s2 = registra(cartella, "da rifare", "manca test", adesso)
            self.assertEqual(s2["stato"], "da rifare")
            self.assertEqual(len(s2["storico"]), 2)

            # Rileggi dal file
            riletto = leggi(cartella)
            self.assertEqual(riletto["stato"], "da rifare")
            self.assertEqual(len(riletto["storico"]), 2)
            self.assertEqual(riletto["storico"][0]["causa"], "codice non conforme")
            self.assertEqual(riletto["storico"][1]["causa"], "manca test")

            # Verifica che il file esista e sia JSON valido
            percorso = cartella / NOME_FILE
            self.assertTrue(percorso.is_file())
            with percorso.open(encoding="utf-8") as f:
                dati = json.load(f)
            self.assertEqual(dati["stato"], "da rifare")
            self.assertEqual(len(dati["storico"]), 2)

    def test_registra_cambio_non_permesso_non_crea_nemmeno_cambia_file(self):
        """Se il cambio non è permesso, registra solleva ValueError e NON scrive/tocca il file."""
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp) / "sessione2"
            adesso = "2024-01-01T00:00:00"

            # Crea uno stato iniziale valido
            registra(cartella, "approvata", "", adesso)
            percorso = cartella / NOME_FILE
            mtime_prima = percorso.stat().st_mtime

            # Tentativo di transizione non permessa: approvata -> in corso
            with self.assertRaises(ValueError):
                registra(cartella, "in corso", "qualcosa", adesso)

            # Il file non deve essere stato modificato
            mtime_dopo = percorso.stat().st_mtime
            self.assertEqual(mtime_prima, mtime_dopo)

            # Lo stato letto deve essere ancora 'approvata'
            riletto = leggi(cartella)
            self.assertEqual(riletto["stato"], "approvata")

    def test_leggi_file_mancante_o_rotto_torna_stato_iniziale(self):
        """leggi con file mancante o JSON non valido restituisce lo stato iniziale."""
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp) / "vuota"
            # Cartella che non esiste
            self.assertEqual(leggi(cartella), {"stato": "in corso", "storico": []})

            # Cartella esiste ma file manca
            cartella.mkdir()
            self.assertEqual(leggi(cartella), {"stato": "in corso", "storico": []})

            # File esiste ma JSON rotto
            (cartella / NOME_FILE).write_text("{ non json }", encoding="utf-8")
            self.assertEqual(leggi(cartella), {"stato": "in corso", "storico": []})

            # File esiste ma non è un dict
            (cartella / NOME_FILE).write_text("[]", encoding="utf-8")
            self.assertEqual(leggi(cartella), {"stato": "in corso", "storico": []})

    def test_ultima_causa(self):
        """ultima_causa restituisce la causa dell'ultimo passaggio o stringa vuota."""
        self.assertEqual(ultima_causa({"stato": "in corso", "storico": []}), "")
        self.assertEqual(
            ultima_causa({"stato": "x", "storico": [{"da": "a", "a": "b", "causa": "motivo", "quando": "t"}]}),
            "motivo",
        )
        self.assertEqual(
            ultima_causa({"stato": "x", "storico": [{"da": "a", "a": "b", "causa": "", "quando": "t"}]}),
            "",
        )


if __name__ == "__main__":
    unittest.main()
