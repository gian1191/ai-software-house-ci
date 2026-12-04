"""Test per il modulo stima_coda."""
import unittest
import tempfile
import os
from unittest import mock
from pathlib import Path


class StimaCodaTest(unittest.TestCase):
    def setUp(self):
        """Crea una cartella temporanea e mocka LOAD_GUARD_DIR."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.env_patcher = mock.patch.dict(os.environ, {"LOAD_GUARD_DIR": self.temp_dir.name})
        self.env_patcher.start()
        # Reimporta il modulo per usare il nuovo environment
        import importlib
        import tools.stima_coda
        importlib.reload(tools.stima_coda)
        self.modulo = tools.stima_coda

    def tearDown(self):
        """Pulisce la cartella temporanea e il mock."""
        self.env_patcher.stop()
        self.temp_dir.cleanup()

    def test_senza_dati_restituisce_none(self):
        """Senza dati registrati, stima_minuti restituisce None."""
        self.assertIsNone(self.modulo.stima_minuti("sviluppo"))

    def test_stima_base_con_due_durata(self):
        """Con due durate registrate, la stima usa la mediana."""
        self.modulo.registra("sviluppo", 600)   # 10 min
        self.modulo.registra("sviluppo", 1200)  # 20 min
        # Mediana = 900 secondi = 15 minuti
        self.assertEqual(self.modulo.stima_minuti("sviluppo", gia_trascorsi=0.0), 15)

    def test_stima_con_gia_trascorsi(self):
        """La stima sottrae i secondi già trascorsi."""
        self.modulo.registra("sviluppo", 600)
        self.modulo.registra("sviluppo", 1200)
        # Mediana = 900, gia_trascorsi = 840 (14 min), rimanenti = 60 sec = 1 min
        self.assertEqual(self.modulo.stima_minuti("sviluppo", gia_trascorsi=840), 1)

    def test_registra_ignora_sotto_5_secondi(self):
        """Durata sotto 5 secondi non viene registrata."""
        self.modulo.registra("sviluppo", 2)
        # Nessun dato registrato, stima deve essere None
        self.assertIsNone(self.modulo.stima_minuti("sviluppo"))

    def test_mantiene_solo_ultimi_10(self):
        """Dopo 12 registrazioni, ne restano solo 10 nel file."""
        for i in range(12):
            self.modulo.registra("sviluppo", float(100 + i * 10))

        path = self.modulo._percorso()
        self.assertTrue(path.exists())

        import json
        with path.open("r", encoding="utf-8") as f:
            dati = json.load(f)

        self.assertEqual(len(dati["sviluppo"]), 10)
        # Devono essere gli ultimi 10: 120, 130, ..., 210
        self.assertEqual(dati["sviluppo"][0], 120)
        self.assertEqual(dati["sviluppo"][-1], 210)

    def test_stima_minimo_1_minuto(self):
        """La stima non scende mai sotto 1 minuto."""
        self.modulo.registra("sviluppo", 600)
        self.modulo.registra("sviluppo", 1200)
        # gia_trascorsi molto vicino alla mediana, ma minimo 1
        self.assertEqual(self.modulo.stima_minuti("sviluppo", gia_trascorsi=899), 1)
        self.assertEqual(self.modulo.stima_minuti("sviluppo", gia_trascorsi=900), 1)
        self.assertEqual(self.modulo.stima_minuti("sviluppo", gia_trascorsi=1000), 1)

    def test_kind_inesistente_restituisce_none(self):
        """Kind mai registrato restituisce None."""
        self.modulo.registra("altro", 600)
        self.modulo.registra("altro", 1200)
        self.assertIsNone(self.modulo.stima_minuti("sviluppo"))

    def test_registra_gestisce_errore_scrittura(self):
        """registra non solleva eccezione se la scrittura fallisce."""
        # Rende il file non scrivibile (solo su Unix, simuliamo con mock)
        with mock.patch("builtins.open", side_effect=OSError("Permesso negato")):
            # Non deve sollevare
            self.modulo.registra("sviluppo", 600)

    def test_stima_gestisce_file_corrotto(self):
        """stima_minuti gestisce file JSON corrotto."""
        path = self.modulo._percorso()
        path.write_text("non un json valido", encoding="utf-8")
        self.assertIsNone(self.modulo.stima_minuti("sviluppo"))

    def test_stima_gestisce_file_vuoto(self):
        """stima_minuti gestisce file vuoto."""
        path = self.modulo._percorso()
        path.write_text("", encoding="utf-8")
        self.assertIsNone(self.modulo.stima_minuti("sviluppo"))


if __name__ == "__main__":
    unittest.main()

