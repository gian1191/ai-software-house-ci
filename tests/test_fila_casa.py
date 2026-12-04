import tempfile
import unittest
from pathlib import Path

from tools.fila_casa import leggi_fila, nome_ordine, leggi_stato, situazione


class FilaCasaTest(unittest.TestCase):
    """Test per le funzioni di gestione della fila della casa."""

    def setUp(self):
        """Crea una directory temporanea con struttura runs/cotti-ordini."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.runs_dir = Path(self.temp_dir.name) / "runs"
        self.cotti_dir = self.runs_dir / "cotti-ordini"
        self.cotti_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        """Pulisce la directory temporanea."""
        self.temp_dir.cleanup()

    def _scrivi_fila(self, contenuto: str):
        (self.cotti_dir / "fila.txt").write_text(contenuto, encoding="utf-8")

    def _scrivi_stato(self, contenuto: str):
        (self.cotti_dir / "fila-stato.txt").write_text(contenuto, encoding="utf-8")

    def test_leggi_fila_salta_commenti_e_righe_vuote(self):
        """leggi_fila salta righe vuote e quelle che iniziano con #."""
        self._scrivi_fila("# Questo è un commento\n\nordine1.txt\n  \n# Un altro commento\nordine2.txt\n")
        risultato = leggi_fila(self.runs_dir)
        self.assertEqual(risultato, ["ordine1.txt", "ordine2.txt"])

    def test_nome_ordine_sostituisce_slash_e_toglie_txt(self):
        """nome_ordine('revisore/3a-controlli.txt') restituisce 'revisore-3a-controlli'."""
        self.assertEqual(nome_ordine("revisore/3a-controlli.txt"), "revisore-3a-controlli")
        # Casi edge
        self.assertEqual(nome_ordine("semplice.txt"), "semplice")
        self.assertEqual(nome_ordine("a/b/c.txt"), "a-b-c")
        self.assertEqual(nome_ordine("senza_estensione"), "senza_estensione")

    def test_situazione_in_corso_e_in_coda(self):
        """Situazione con stato 'avviato' dà 'in corso' per quell'ordine e 'in coda' per gli altri."""
        self._scrivi_fila("a.txt\nb.txt\nc.txt")
        self._scrivi_stato("a: avviato 2026-11-02 10:00")
        risultato = situazione(self.runs_dir, viva=True)
        self.assertEqual(len(risultato), 3)
        # a è in corso
        self.assertEqual(risultato[0]["nome"], "a")
        self.assertEqual(risultato[0]["stato"], "in corso")
        self.assertEqual(risultato[0]["dettaglio"], "2026-11-02 10:00")
        # b e c sono in coda
        self.assertEqual(risultato[1]["stato"], "in coda")
        self.assertEqual(risultato[2]["stato"], "in coda")

    def test_situazione_finito_con_dettaglio_approvato(self):
        """Riga 'finito ... ✅ approvato dopo 1 ciclo' dà stato 'finito' con dettaglio contenente 'approvato'."""
        self._scrivi_fila("a.txt")
        self._scrivi_stato("a: finito 2026-11-02 10:30 ✅ approvato dopo 1 ciclo")
        risultato = situazione(self.runs_dir)
        self.assertEqual(len(risultato), 1)
        self.assertEqual(risultato[0]["stato"], "finito")
        self.assertIn("approvato", risultato[0]["dettaglio"])

    def test_situazione_senza_file_restituisce_lista_vuota(self):
        """Senza file fila.txt e fila-stato.txt, situazione restituisce []."""
        # Non creo nessun file
        risultato = situazione(self.runs_dir)
        self.assertEqual(risultato, [])

    def test_leggi_stato_tiene_ultima_riga_per_nome(self):
        """leggi_stato mantiene solo l'ultima riga per ogni nome."""
        self._scrivi_stato("a: avviato 2026-11-02 10:00\na: finito 2026-11-02 10:30 ok")
        stato = leggi_stato(self.runs_dir)
        self.assertEqual(stato["a"], "finito 2026-11-02 10:30 ok")

    def test_leggi_stato_file_mancante_restituisce_vuoto(self):
        """leggi_stato senza file restituisce {}."""
        stato = leggi_stato(self.runs_dir)
        self.assertEqual(stato, {})

    def test_leggi_fila_file_mancante_restituisce_vuoto(self):
        """leggi_fila senza file restituisce []."""
        fila = leggi_fila(self.runs_dir)
        self.assertEqual(fila, [])


if __name__ == "__main__":
    unittest.main()
