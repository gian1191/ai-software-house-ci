"""Test del controllo sui nomi dei file negli ordini (trattini bassi, mai spazi)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

from tools import fila_guardie, ordine_nomi_file

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "hooks"))
import nomi_ordine
import ordine_valido

SBAGLIATO = "FILE: tools/sessioni superate giro.py\nModifica tests/test sessioni superate.py"
ORDINE_BUONO = ("SPIEGAZIONE SEMPLICE\nPARTE TECNICA\nFILE: tools/sessioni_superate_giro.py\n"
                "Criterio di accettazione: tests/test_x.py\nNon modificare altri file")


class TestNomiFile(unittest.TestCase):
    def test_trova_nomi_con_spazi(self):
        self.assertEqual(ordine_nomi_file.nomi_con_spazi(SBAGLIATO),
                         ["tools/sessioni superate giro.py", "tests/test sessioni superate.py"])

    def test_nomi_a_posto_non_segnalati(self):
        self.assertEqual(ordine_nomi_file.nomi_con_spazi(ORDINE_BUONO), [])
        self.assertIsNone(ordine_nomi_file.messaggio(ORDINE_BUONO))

    def test_prosa_dopo_cartella_non_e_un_nome(self):
        self.assertEqual(ordine_nomi_file.nomi_con_spazi("vedi tools/ e poi il file x.py"), [])

    def test_correggi(self):
        self.assertIn("tools/sessioni_superate_giro.py", ordine_nomi_file.correggi(SBAGLIATO))
        self.assertEqual(ordine_nomi_file.nomi_con_spazi(ordine_nomi_file.correggi(SBAGLIATO)), [])

    def test_messaggio_propone_la_correzione(self):
        self.assertIn("«tools/sessioni_superate_giro.py»", ordine_nomi_file.messaggio(SBAGLIATO))

    def test_riga_di_comando(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as cartella:
            ordine = Path(cartella) / "o.txt"
            ordine.write_text(SBAGLIATO, encoding="utf-8")
            self.assertEqual(ordine_nomi_file.main(["x", str(ordine)]), 1)
            self.assertEqual(ordine_nomi_file.main(["x", str(ordine), "--correggi"]), 0)
            self.assertEqual(ordine_nomi_file.main(["x", str(ordine)]), 0)

    def test_hook_blocca(self):
        esito = ordine_valido.decidi("runs/cotti-ordini/o.txt", SBAGLIATO)
        self.assertEqual(esito[0], "blocca")
        self.assertIn("trattini bassi", esito[1])

    def test_hook_lascia_passare_ordine_buono(self):
        self.assertIsNone(ordine_valido.decidi("runs/cotti-ordini/o.txt", ORDINE_BUONO))

    def test_fila_salta_ordine_con_spazi(self):
        esito = fila_guardie.decidi("o", SBAGLIATO, [], Path.cwd())
        self.assertTrue(esito.startswith("salta:"))
        self.assertEqual(fila_guardie.decidi("o", ORDINE_BUONO, [], Path.cwd()), "esegui")

    def test_hook_nomi_ordine(self):
        self.assertEqual(nomi_ordine.decidi("ordini/x/o.txt", SBAGLIATO)[0], "blocca")
        self.assertEqual(nomi_ordine.decidi("runs/cotti-ordini/o.txt", SBAGLIATO)[0], "blocca")
        self.assertIsNone(nomi_ordine.decidi("ordini/x/o.txt", ORDINE_BUONO))
        self.assertIsNone(nomi_ordine.decidi("note/o.txt", SBAGLIATO))
        self.assertIsNone(nomi_ordine.decidi("ordini/x/o.md", SBAGLIATO))


if __name__ == "__main__":
    unittest.main()
