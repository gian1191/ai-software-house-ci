"""Test per tools/elenco_bloccate.py – copre bloccate() e main()."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import elenco_bloccate, fila_casa

FILA = (
    "a.txt\n"
    "# b.txt (IN ATTESA: dopo a in main; BLOCCATO-FINO-OK-TITOLARE)\n"
    "# c.txt (IN ATTESA: dopo a in main)\n"
    "# nota libera BLOCCATO-FINO-OK-TITOLARE\n"
)

# Radice del progetto (due livelli sopra questo file test)
ROOT = Path(__file__).resolve().parent.parent


class TestBloccate(unittest.TestCase):
    """Test unitari per la funzione bloccate()."""

    def test_senza_fila_restituisce_lista_vuota(self):
        with tempfile.TemporaryDirectory() as temporanea:
            runs = Path(temporanea)
            self.assertEqual(elenco_bloccate.bloccate(runs), [])

    def test_elenca_solo_le_attese_marcate(self):
        with tempfile.TemporaryDirectory() as temporanea:
            runs = Path(temporanea)
            cartella = runs / fila_casa.CARTELLA
            cartella.mkdir()
            fila = cartella / "fila.txt"
            fila.write_text(FILA, encoding="utf-8")
            self.assertEqual(elenco_bloccate.bloccate(runs), ["b.txt"])
            # la fila non viene modificata
            self.assertEqual(fila.read_text(encoding="utf-8"), FILA)

    def test_ignora_righe_non_in_attesa(self):
        """Righe senza '(IN ATTESA:' vengono saltate anche se contengono la marcatura."""
        with tempfile.TemporaryDirectory() as temporanea:
            runs = Path(temporanea)
            cartella = runs / fila_casa.CARTELLA
            cartella.mkdir()
            fila = cartella / "fila.txt"
            fila.write_text("# nota libera BLOCCATO-FINO-OK-TITOLARE\n", encoding="utf-8")
            self.assertEqual(elenco_bloccate.bloccate(runs), [])

    def test_ignora_attese_senza_marcatura(self):
        """Ordini IN ATTESA senza la marcatura non compaiono nell'elenco."""
        with tempfile.TemporaryDirectory() as temporanea:
            runs = Path(temporanea)
            cartella = runs / fila_casa.CARTELLA
            cartella.mkdir()
            fila = cartella / "fila.txt"
            fila.write_text("# c.txt (IN ATTESA: dopo a in main)\n", encoding="utf-8")
            self.assertEqual(elenco_bloccate.bloccate(runs), [])

    def test_piu_ordini_con_marcatura(self):
        """Più ordini con la marcatura vengono elencati tutti nell'ordine della fila."""
        with tempfile.TemporaryDirectory() as temporanea:
            runs = Path(temporanea)
            cartella = runs / fila_casa.CARTELLA
            cartella.mkdir()
            fila = cartella / "fila.txt"
            contenuto = (
                "a.txt\n"
                "# b.txt (IN ATTESA: dopo a in main; BLOCCATO-FINO-OK-TITOLARE)\n"
                "# c.txt (IN ATTESA: dopo a in main; BLOCCATO-FINO-OK-TITOLARE)\n"
                "# d.txt (IN ATTESA: dopo a in main)\n"
            )
            fila.write_text(contenuto, encoding="utf-8")
            self.assertEqual(elenco_bloccate.bloccate(runs), ["b.txt", "c.txt"])


class TestMain(unittest.TestCase):
    """Test di integrazione per main() – lancia il modulo come script."""

    def test_main_stampa_nessun_ordine_quando_vuoto(self):
        runs_dir = ROOT / "runs"
        cartella = runs_dir / fila_casa.CARTELLA
        cartella.mkdir(parents=True, exist_ok=True)
        fila = cartella / "fila.txt"
        fila.write_text("", encoding="utf-8")
        try:
            esito = subprocess.run(
                [sys.executable, "-m", "tools.elenco_bloccate"],
                capture_output=True,
                text=True,
                cwd=ROOT,
            )
        finally:
            fila.unlink(missing_ok=True)
        self.assertEqual(esito.returncode, 0)
        self.assertEqual(esito.stdout.strip(), "nessun ordine bloccato a mano")

    def test_main_stampa_ordini_bloccati(self):
        runs_dir = ROOT / "runs"
        cartella = runs_dir / fila_casa.CARTELLA
        cartella.mkdir(parents=True, exist_ok=True)
        fila = cartella / "fila.txt"
        fila.write_text(FILA, encoding="utf-8")
        try:
            esito = subprocess.run(
                [sys.executable, "-m", "tools.elenco_bloccate"],
                capture_output=True,
                text=True,
                cwd=ROOT,
            )
        finally:
            fila.write_text("", encoding="utf-8")
        self.assertEqual(esito.returncode, 0)
        self.assertEqual(esito.stdout.strip(), "b.txt")


if __name__ == "__main__":
    unittest.main()
