"""Ordini in attesa: sblocco a ogni giro e elenco di quelli che non possono più ripartire."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import attese_ferme, sblocca_attese

APPROVATO = "✅ approvato dopo 1 cicli (sessione 'S1')"
NUOVO = "FILE NUOVO: tools/x.py\n"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = Path(tmp.name)
        self.runs = self.cwd / "runs"
        self.cartella = self.runs / "cotti-ordini"
        self.cartella.mkdir(parents=True)

    def scrivi(self, fila: str, stato: str = ""):
        (self.cartella / "fila.txt").write_text(fila, encoding="utf-8")
        (self.cartella / "fila-stato.txt").write_text(stato, encoding="utf-8")

    def ordine(self, nome: str, testo: str = NUOVO):
        percorso = self.cartella / nome
        percorso.parent.mkdir(parents=True, exist_ok=True)
        percorso.write_text(testo, encoding="utf-8")


class SbloccoTest(Base):
    def test_dipendenza_con_estensione_ancora_in_fila(self):
        self.scrivi("c/1.txt\n# c/2.txt (IN ATTESA: dopo c/1.txt in main)\n", f"c-1: finito x {APPROVATO}\n")
        self.assertEqual(sblocca_attese.sblocca(self.runs, "- Unione PR 1 (ai-house/S1)", prova=True), ["c/2.txt"])

    def test_file_gia_in_main_anche_senza_approvazione(self):
        self.ordine("archivio-ordini-inutili-20261204/c/1.txt")
        self.scrivi("# c/2.txt (IN ATTESA: dopo c/1 in main)\n", "c-1: finito x ⛔ interrotta\n")
        self.assertEqual(sblocca_attese.sblocca(self.runs, "x", prova=True, leggi=lambda p: None), [])
        self.assertEqual(sblocca_attese.sblocca(self.runs, "x", prova=True, leggi=lambda p: "c'è"), ["c/2.txt"])

    def test_percorso_strano_non_si_legge(self):
        self.assertIsNone(sblocca_attese.testo_ordine(self.runs, "../fuori"))
        self.assertIsNone(sblocca_attese.testo_ordine(self.runs, "non/esiste"))

    def test_lettura_da_main(self):
        leggi = sblocca_attese.leggi_da_main(self.cwd)
        with mock.patch.object(subprocess, "run", return_value=mock.Mock(returncode=0, stdout="t")):
            self.assertEqual(leggi("a.py"), "t")
        with mock.patch.object(subprocess, "run", return_value=mock.Mock(returncode=1, stdout="")):
            self.assertIsNone(leggi("a.py"))
        with mock.patch.object(subprocess, "run", side_effect=OSError("no")):
            self.assertIsNone(leggi("a.py"))


class DiagnosiTest(Base):
    def test_motivi(self):
        self.scrivi("c/in-coda.txt\n"
                    "# c/a.txt (IN ATTESA: dopo c/in-coda in main)\n"
                    "# c/b.txt (IN ATTESA: dopo c/fallito in main)\n"
                    "# c/d.txt (IN ATTESA: dopo c/perso in main)\n"
                    "# c/e.txt (IN ATTESA: dopo c/sparito in main)\n"
                    "# c/f.txt (IN ATTESA: dopo c/sparito in main; completare)\n"
                    "# c/g.txt (IN ATTESA: dopo c/fallito in main; BLOCCATO-FINO-OK-GIANLUCA)\n"
                    "# c/h.txt (IN ATTESA: dopo c/corso in main)\n",
                    "c-fallito: finito x ⛔ interrotta\n"
                    f"c-perso: finito x {APPROVATO}\n"
                    "c-corso: avviato x\n")
        ferme = dict(attese_ferme.diagnosi(self.runs, "niente"))
        self.assertEqual(sorted(ferme), ["c/b.txt", "c/d.txt", "c/e.txt", "c/f.txt"])
        self.assertIn("senza approvazione", ferme["c/b.txt"])
        self.assertIn("non è in main", ferme["c/d.txt"])
        self.assertIn("non si trova", ferme["c/e.txt"])
        self.assertIn("a mano", ferme["c/f.txt"])

    def test_senza_fila(self):
        self.assertEqual(attese_ferme.diagnosi(self.runs, "x"), [])
        self.assertEqual(attese_ferme.passo(self.cwd, applica=True), [])


class PassoTest(Base):
    FILA = "# c/2.txt (IN ATTESA: dopo c/1 in main)\n# c/9.txt (IN ATTESA: dopo c/sparito in main)\n"

    def test_sblocca_e_segnala_una_volta_sola(self):
        self.scrivi(self.FILA, f"c-1: finito x {APPROVATO}\n")
        log = "- Unione PR 1 (ai-house/S1)"
        prova = attese_ferme.passo(self.cwd, log_main=log, leggi=lambda p: None)
        self.assertTrue(prova[0].startswith("Rimetterei"))
        self.assertFalse((self.cartella / attese_ferme.ELENCO).exists())
        righe = attese_ferme.passo(self.cwd, applica=True, log_main=log, leggi=lambda p: None)
        self.assertEqual(len(righe), 2)
        self.assertIn("c/9.txt", (self.cartella / attese_ferme.ELENCO).read_text(encoding="utf-8"))
        self.assertEqual(attese_ferme.passo(self.cwd, applica=True, log_main=log, leggi=lambda p: None), [])

    def test_git_muto_non_tocca_niente(self):
        self.scrivi(self.FILA)
        with mock.patch.object(sblocca_attese, "log_di_main", return_value=""):
            self.assertEqual(attese_ferme.passo(self.cwd, applica=True), [])


if __name__ == "__main__":
    unittest.main()
