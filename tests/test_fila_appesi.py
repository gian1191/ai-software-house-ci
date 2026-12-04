"""Test per tools.fila_appesi: chiusura automatica ordini appesi (avviato senza finito)."""
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock
from datetime import datetime
from pathlib import Path

from tools import fila_appesi as fa
from tools import ordine_da_eseguire as ode


class FilaAppesiTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.stato_path = Path(self.temp_dir.name) / "fila-stato.txt"

    def tearDown(self):
        self.temp_dir.cleanup()

    def _scrivi_stato(self, contenuto: str):
        self.stato_path.write_text(contenuto, encoding="utf-8")

    def _leggi_stato(self) -> str:
        return self.stato_path.read_text(encoding="utf-8")

    def test_ultimo_avviato_senza_finito_viene_chiuso(self):
        """Ultimo 'avviato' senza 'finito' successivo viene chiuso con riga ❌ Interrotta."""
        self._scrivi_stato("ordine1: avviato 2026-12-01 10:00:00")
        riga = fa.chiudi(self.stato_path, viva=lambda: False, adesso=datetime(2026, 12, 3, 15, 30, 0))
        self.assertIn("ordine1: finito 2026-12-03 15:30:00 ❌ Interrotta", riga)
        self.assertIn("la casa si è fermata a metà, si rilancia", riga)
        # Verifica che la riga sia stata aggiunta al file
        contenuto = self._leggi_stato()
        self.assertIn("❌ Interrotta", contenuto)

    def test_con_casa_viva_non_si_tocca(self):
        """Se casa_viva() ritorna True, il file non viene modificato."""
        self._scrivi_stato("ordine1: avviato 2026-12-01 10:00:00")
        riga = fa.chiudi(self.stato_path, viva=lambda: True, adesso=datetime(2026, 12, 3, 15, 30, 0))
        self.assertEqual(riga, "")
        contenuto = self._leggi_stato()
        self.assertEqual(contenuto, "ordine1: avviato 2026-12-01 10:00:00")

    def test_gia_finito_non_tocca(self):
        """Stato con 'avviato' e successivo 'finito' non viene toccato."""
        self._scrivi_stato("ordine1: avviato 2026-12-01 10:00:00\nordine1: finito 2026-12-01 10:30:00 ✅ approvato")
        riga = fa.chiudi(self.stato_path, viva=lambda: False, adesso=datetime(2026, 12, 3, 15, 30, 0))
        self.assertEqual(riga, "")
        contenuto = self._leggi_stato()
        self.assertEqual(contenuto, "ordine1: avviato 2026-12-01 10:00:00\nordine1: finito 2026-12-01 10:30:00 ✅ approvato")

    def test_avviato_vecchio_seguito_da_altri_ordini_non_tocca(self):
        """Un 'avviato' vecchio seguito da altri ordini completati non viene toccato; chiude solo l'ultimo."""
        self._scrivi_stato(
            "ordine1: avviato 2026-12-01 10:00:00\n"
            "ordine1: finito 2026-12-01 10:30:00 ✅ approvato\n"
            "ordine2: avviato 2026-12-01 11:00:00\n"
            "ordine2: finito 2026-12-01 11:30:00 ✅ approvato\n"
            "ordine3: avviato 2026-12-01 12:00:00"
        )
        # L'ultimo avviato è ordine3 senza finito -> questo dovrebbe essere chiuso
        riga = fa.chiudi(self.stato_path, viva=lambda: False, adesso=datetime(2026, 12, 3, 15, 30, 0))
        self.assertIn("ordine3: finito 2026-12-03 15:30:00 ❌ Interrotta", riga)
        # ordine1 e ordine2 non devono essere toccati
        contenuto = self._leggi_stato()
        self.assertIn("ordine1: finito 2026-12-01 10:30:00 ✅ approvato", contenuto)
        self.assertIn("ordine2: finito 2026-12-01 11:30:00 ✅ approvato", contenuto)

    def test_riga_di_chiusura_con_a_capo_finale_e_seconda_aggiunta(self):
        """La chiusura finisce con a capo: una riga aggiunta dopo non si attacca e non resta una riga vuota."""
        self._scrivi_stato("ordine1: avviato 2026-12-01 10:00:00\n")
        fa.chiudi(self.stato_path, viva=lambda: False, adesso=datetime(2026, 12, 3, 15, 30, 0))
        with self.stato_path.open("a", encoding="utf-8") as f:
            f.write("ordine2: avviato 2026-12-03 16:00:00\n")
        righe = self._leggi_stato().split("\n")
        self.assertEqual(righe[-1], "")
        self.assertNotIn("", righe[:-1])
        self.assertTrue(righe[1].startswith("ordine1: finito"))
        self.assertTrue(righe[2].startswith("ordine2: avviato"))

    def test_senza_a_capo_finale_se_ne_aggiunge_uno_solo(self):
        self._scrivi_stato("ordine1: avviato 2026-12-01 10:00:00")
        fa.chiudi(self.stato_path, viva=lambda: False, adesso=datetime(2026, 12, 3, 15, 30, 0))
        self.assertEqual(len(self._leggi_stato().splitlines()), 2)
        self.assertTrue(self._leggi_stato().endswith("\n"))

    def test_casa_viva_dipende_da_pgrep(self):
        with mock.patch.object(fa.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as r:
            self.assertTrue(fa.casa_viva())
        self.assertEqual(r.call_args[0][0][:2], ["pgrep", "-f"])
        with mock.patch.object(fa.subprocess, "run", return_value=SimpleNamespace(returncode=1)):
            self.assertFalse(fa.casa_viva())

    def test_casa_viva_senza_pgrep_nel_dubbio_non_tocca(self):
        with mock.patch.object(fa.subprocess, "run", side_effect=OSError):
            self.assertTrue(fa.casa_viva())

    def test_file_mancante(self):
        """File stato non esiste -> ritorna ''."""
        mancante = Path(self.temp_dir.name) / "inesistente.txt"
        riga = fa.chiudi(mancante, viva=lambda: False)
        self.assertEqual(riga, "")

    def test_dopo_chiusura_da_eseguire_vero(self):
        """Dopo la chiusura, ordine_da_eseguire.da_eseguire(nome, righe, 2) è True."""
        self._scrivi_stato("ordine1: avviato 2026-12-01 10:00:00")
        # Chiude l'ordine appeso
        fa.chiudi(self.stato_path, viva=lambda: False, adesso=datetime(2026, 12, 3, 15, 30, 0))
        # Legge le righe aggiornate
        righe = self._leggi_stato().splitlines()
        # Verifica che da_eseguire restituisca True per questo ordine (tentativi=2)
        # L'ordine ha: avviato + finito (chiusura) = 2 righe, tentativi=2 -> da_eseguire dovrebbe essere True
        # perché l'ultimo stato è "finito" non approvato (con ❌)
        risultato = ode.da_eseguire("ordine1", righe, 2)
        self.assertTrue(risultato, f"da_eseguire dovrebbe essere True, righe: {righe}")

    def test_riga_di_chiusura_solo_ultimo_avviato(self):
        """riga_di_chiusura guarda SOLO l'ultimo 'avviato'."""
        righe = [
            "ordine1: avviato 2026-12-01 10:00:00",
            "ordine1: finito 2026-12-01 10:30:00 ✅ approvato",
            "ordine2: avviato 2026-12-01 11:00:00",
            "ordine2: finito 2026-12-01 11:30:00 ⚠️ non approvato",
            "ordine3: avviato 2026-12-01 12:00:00",  # Questo è l'ultimo avviato senza finito
        ]
        riga = fa.riga_di_chiusura(righe, datetime(2026, 12, 3, 15, 30, 0))
        self.assertIn("ordine3: finito 2026-12-03 15:30:00 ❌ Interrotta", riga)
        self.assertNotIn("ordine1", riga)
        self.assertNotIn("ordine2", riga)

    def test_riga_di_chiusura_avviato_con_finito_dopo_non_chiede_chiusura(self):
        """Se l'ultimo avviato ha un finito dopo, non chiede chiusura."""
        righe = [
            "ordine1: avviato 2026-12-01 10:00:00",
            "ordine1: finito 2026-12-01 10:30:00 ✅ approvato",
            "ordine2: avviato 2026-12-01 11:00:00",
            "ordine2: finito 2026-12-01 11:30:00 ⚠️ non approvato",
        ]
        riga = fa.riga_di_chiusura(righe, datetime(2026, 12, 3, 15, 30, 0))
        self.assertEqual(riga, "")

    def test_riga_di_chiusura_senza_avviato(self):
        """Senza righe 'avviato' ritorna stringa vuota."""
        righe = [
            "ordine1: finito 2026-12-01 10:30:00 ✅ approvato",
            "ordine2: SALTATO 1 bocciato",
        ]
        riga = fa.riga_di_chiusura(righe, datetime(2026, 12, 3, 15, 30, 0))
        self.assertEqual(riga, "")


if __name__ == "__main__":
    unittest.main()
