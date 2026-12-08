"""Test per la stima del tempo di attesa in coda."""
import os
import tempfile
import unittest
from unittest import mock

from tools import load_guard, stima_coda


class _Fine(Exception):
    pass


class _Orologio:
    """Orologio finto: dormire fa passare il tempo e dopo un minuto ferma l'attesa."""

    def __init__(self):
        self.ora = 0.0

    def monotonic(self):
        return self.ora

    def sleep(self, secondi):
        self.ora += secondi
        if self.ora > 60:
            raise _Fine()

    def strftime(self, *a):
        return "2026-12-07 00:00"


class CodaStimaMessaggioTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        patch = mock.patch.dict(os.environ, {"LOAD_GUARD_DIR": self.dir.name, "LOAD_GUARD_OFF": ""})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.dir.cleanup)
        # Nei test il Mac non conta: solo i posti.
        busy = mock.patch.object(load_guard, "busy_reason", return_value=None)
        busy.start()
        self.addCleanup(busy.stop)

    def test_messaggio_con_stima_dopo_due_durate(self):
        """Con almeno due durate registrate, il messaggio include la stima."""
        # Prende un posto per bloccare la coda
        held = load_guard.acquire("ricerca", lower=False)
        try:
            # Registra due durate (10 min ciascuna = 600 secondi)
            stima_coda.registra("ricerca", 600)
            stima_coda.registra("ricerca", 600)

            messages = []
            with mock.patch.object(load_guard, "time", _Orologio()):
                try:
                    load_guard.acquire("ricerca", say=messages.append, lower=False, notifica=lambda t: None)
                except _Fine:
                    pass
        finally:
            held.release()

        # Il primo messaggio deve contenere la stima (mediana 600s = 10 min)
        self.assertTrue(any("parte tra circa 10 min" in m for m in messages), messages)

    def test_messaggio_senza_stima_se_niente_durate(self):
        """Senza durate registrate, il messaggio NON contiene 'parte tra circa'."""
        held = load_guard.acquire("ricerca", lower=False)
        try:
            messages = []
            with mock.patch.object(load_guard, "time", _Orologio()):
                try:
                    load_guard.acquire("ricerca", say=messages.append, lower=False, notifica=lambda t: None)
                except _Fine:
                    pass
        finally:
            held.release()

        self.assertFalse(any("parte tra circa" in m for m in messages), messages)

    def test_release_registra_durata_in_durate_json(self):
        """Dopo release di uno slot tenuto >5 secondi, durate.json contiene una durata per la classe."""
        # Usa un contatore per time.monotonic che restituisce valori crescenti
        counter = {"value": 0}
        def monotonic_mock():
            counter["value"] += 5
            return counter["value"]
        
        with mock.patch("time.monotonic", side_effect=monotonic_mock):
            slot = load_guard.acquire("sviluppo", lower=False)
            slot.release()

        # Verifica che il file durate.json contenga una durata per "sviluppo"
        path = stima_coda._percorso()
        self.assertTrue(path.exists())
        import json
        with path.open("r", encoding="utf-8") as f:
            dati = json.load(f)
        self.assertIn("sviluppo", dati)
        self.assertTrue(len(dati["sviluppo"]) >= 1)
        # La durata registrata dovrebbe essere >= 5 secondi
        self.assertGreaterEqual(dati["sviluppo"][-1], 5)


if __name__ == "__main__":
    unittest.main()
