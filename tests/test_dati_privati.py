"""Hook e controlli dati_privati: percorsi di utente veri bloccati, neutri ammessi, caso mostrato."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import dati_privati, land_checks, promozione_pubblica
from tools.hooks import dati_privati as hook

ORIGINALE = dati_privati._scanner_esterno
VERO = "/Us" + "ers/mario/prog"  # costruito a pezzi: il file stesso non deve far scattare lo scanner


class DatiPrivatiTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(dati_privati, "_scanner_esterno", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_percorso_vero_trovato_con_riga(self):
        self.assertEqual(dati_privati.casi("a\nx = '" + VERO + "'\n"), [(2, "cartella-utente", "/Us" + "ers/mario")])

    def test_percorsi_neutri_passano(self):
        self.assertEqual(dati_privati.casi("/home/u/a /home/utente/b /Us" + "ers/user/c"), [])

    def test_deroga_sulla_riga(self):
        self.assertEqual(dati_privati.casi(VERO + "  # privato-ok"), [])

    def test_hook_blocca_e_guida(self):
        r = hook.da_evento({"tool_input": {"file_path": "tests/t.py", "content": "p = '" + VERO + "'"}})
        self.assertEqual(r[0], "blocca")
        self.assertIn("/home/u/", r[1])
        self.assertIn("riga 1", r[1])

    def test_hook_lascia_passare(self):
        self.assertIsNone(hook.da_evento({"tool_input": {"file_path": "t.py", "content": "/home/u/x"}}))
        self.assertIsNone(hook.da_evento({"tool_input": {"file_path": "t.py"}}))
        self.assertIsNone(hook.decidi("x/.git/a", VERO))

    def test_hook_guarda_anche_i_quaderni(self):
        """B57 (R2-5.9): NotebookEdit porta il testo in `new_source` e il percorso in `notebook_path`."""
        r = hook.da_evento({"tool_name": "NotebookEdit",
                            "tool_input": {"notebook_path": "conti.ipynb", "new_source": "p = '" + VERO + "'"}})
        self.assertEqual(r[0], "blocca")
        self.assertIn("conti.ipynb", r[1])
        self.assertIsNone(hook.da_evento({"tool_name": "NotebookEdit",
                                          "tool_input": {"notebook_path": "conti.ipynb", "new_source": "/home/u/x"}}))

    def test_land_segnala_riga_nuova(self):
        trovati = land_checks.privacy_findings({"tests/t.py": {7: VERO}, "a.py": {1: "ok"}})
        self.assertEqual([(p, n) for p, n, _ in trovati], [("tests/t.py", 7)])

    def test_scanner_esterno_usato_per_altre_categorie(self):
        finto = mock.Mock()
        finta = "a" + "@" + "b.it"  # composta: il file non contiene un'email scritta per intero
        finto.casi_nel_testo.return_value = [("email", 3, finta), ("parola-vietata", 0, "x")]
        with mock.patch.object(dati_privati, "_scanner_esterno", return_value=finto):
            self.assertEqual(dati_privati.casi("ciao " + finta), [(1, "email", finta)])
        finto.casi_nel_testo.side_effect = ValueError
        with mock.patch.object(dati_privati, "_scanner_esterno", return_value=finto):
            self.assertEqual(dati_privati.casi("ciao"), [])

    def test_scanner_del_progetto_assente_o_buono(self):
        carica = ORIGINALE.__wrapped__
        with mock.patch.object(dati_privati, "SCANNER", "tools.modulo_che_non_esiste"):
            self.assertIsNone(carica())
        from tools import pubblico_scanner
        self.assertIs(carica(), pubblico_scanner)

    def test_scanner_vero_senza_il_file_di_fuori(self):
        """Lo scanner è quello del progetto: funziona anche dove ~/.house-notify non c'è (CI, Linux, copia pubblica)."""
        finta = "mario" + "@" + "posta.it"
        with mock.patch.object(dati_privati, "_scanner_esterno", ORIGINALE), \
                mock.patch("os.path.expanduser", return_value="/non/esiste"):
            self.assertEqual(dati_privati.casi("x\nscrivi a " + finta), [(2, "email", finta)])


class CasiScannerTest(unittest.TestCase):
    def test_mostra_file_e_riga(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.txt"
            f.write_text("cartella-utente\ttests/a.py:52\t/Us" + "ers/g\timpronta 1\n", encoding="utf-8")
            testo = promozione_pubblica.casi_scanner(f)
        self.assertIn("tests/a.py:52", testo)
        self.assertIn("/home/u/", testo)

    def test_file_mancante_o_vuoto(self):
        self.assertEqual(promozione_pubblica.casi_scanner(Path("/non/esiste.txt")), "")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.txt"
            f.write_text("\n", encoding="utf-8")
            self.assertEqual(promozione_pubblica.casi_scanner(f), "")

    def test_candidata_bloccata_porta_i_casi(self):
        r = mock.Mock(returncode=2, stdout="blocco", stderr="")
        with tempfile.TemporaryDirectory() as d:
            script = Path(d) / "sync_pubblico.sh"
            script.write_text("#!/bin/sh\n", encoding="utf-8")  # sul runner della CI lo script vero non c'è
            with mock.patch.object(promozione_pubblica, "SCRIPT", script), \
                    mock.patch.object(promozione_pubblica, "casi_scanner", return_value=". Casi: x"):
                esito, _, dettaglio = promozione_pubblica.candidata("a" * 40, esegui=lambda *a, **k: r)
        self.assertEqual((esito, dettaglio), (2, "blocco. Casi: x"))


if __name__ == "__main__":
    unittest.main()
