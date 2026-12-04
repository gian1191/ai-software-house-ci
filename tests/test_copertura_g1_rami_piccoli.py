"""Rami rimasti scoperti in otto moduli piccoli: gate, notifiche, pr_da_seguire, rilancio e altri."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import claude_al_lavoro, fila_scadenze, funzioni_nominate, gate, log_tetto, notifiche, pr_da_seguire, rilancio


class RamiPiccoliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_gate_senza_ordine_e_con_frase_inglese(self):
        self.assertFalse(gate.chiede_test(""))
        self.assertTrue(gate.chiede_test("please write unit tests for the parser"))

    def test_notifiche_con_file_rovinato(self):
        percorso = str(self.dir / "notifiche.json")
        Path(percorso).write_text("{non è json")
        notifiche.aggiungi(percorso, "info", "titolo", "testo")
        self.assertEqual(len(json.loads(Path(percorso).read_text())), 1)

    def test_pr_da_seguire_cache_e_risposta_non_valida(self):
        try:
            pr_da_seguire._cache = (100.0, [{"numero": 1}])
            self.assertEqual(pr_da_seguire.elenco(ora=lambda: 101.0), [{"numero": 1}])
            pr_da_seguire._cache = None
            risposta = subprocess.CompletedProcess([], 0, stdout="{}", stderr="")
            pr_da_seguire.elenco(esegui=lambda *a, **k: risposta, ora=lambda: 5.0)
        finally:
            pr_da_seguire._cache = None

    def test_rilancio_cartella_di_lavoro_senza_progetto(self):
        punto = self.dir / ".git"
        punto.write_text("niente di utile")
        self.assertIsNone(rilancio._progetto_dalla_cartella_di_lavoro(punto))
        punto.write_text(f"gitdir: {self.dir}/altro/nome")
        self.assertIsNone(rilancio._progetto_dalla_cartella_di_lavoro(punto))

    def test_sessioni_con_file_che_sparisce(self):
        cartella = self.dir / "projects" / "p"
        cartella.mkdir(parents=True)
        (cartella / "rotto.jsonl").symlink_to(self.dir / "non_esiste.jsonl")
        self.assertEqual(claude_al_lavoro.sessions(self.dir, now=1000.0), [])

    def test_data_impossibile_nella_riga(self):
        self.assertIsNone(fila_scadenze.data_della_riga("fatto 2026-13-45 99:99:99"))

    def test_funzione_citata_in_file_che_manca(self):
        self.assertEqual(funzioni_nominate.nomi_citati("dentro passi_pr", self.dir, ["manca.py"]), [])

    def test_log_in_cartella_che_non_esiste(self):
        log_tetto.aggiungi(self.dir / "non" / "esiste" / "log.txt", "riga\n")


if __name__ == "__main__":
    unittest.main()
