# prova-di-regola
"""B76b: il difetto noto di Pillow vale perché la casa non usa ImageMath. Se compare, la prova diventa rossa."""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import pacchetti_difetti as pd

RADICE = Path(__file__).resolve().parent.parent
CODICE = "GHSA-rr9w-vmjp-9cg9"
USO = re.compile(r"\bImageMath\b")
SALTA = {".git", ".venv", "node_modules", "work", "tests", "__pycache__"}


def usi_di_imagemath(radice, file_elencati=None):
    """I programmi (non le prove) che nominano ImageMath: (file, numero di riga)."""
    if file_elencati is None:
        uscita = subprocess.run(["git", "-C", str(radice), "ls-files", "-z", "*.py"],
                                capture_output=True, text=True, check=True).stdout
        file_elencati = [radice / f for f in uscita.split("\0") if f]
    trovati = []
    for percorso in file_elencati:
        relativo = percorso.relative_to(radice)
        if SALTA & set(relativo.parts) or not percorso.is_file():
            continue
        for numero, riga in enumerate(percorso.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if USO.search(riga):
                trovati.append((str(relativo), numero))
    return trovati


class DifettoNotoDiPillow(unittest.TestCase):
    def test_la_casa_non_usa_imagemath(self):
        trovati = usi_di_imagemath(RADICE)
        self.assertEqual(trovati, [],
                         f"ImageMath è usato in {trovati}: il difetto {CODICE} di Pillow non è più «inoffensivo». "
                         "Rileggi la riga nel foglio tools/pacchetti_difetti_noti.txt e decidi di nuovo.")

    def test_un_file_finto_con_imagemath_fa_rosso(self):
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            finto = radice / "programma.py"
            finto.write_text("from PIL import ImageMath\nImageMath.eval('a+1', a=1)\n", encoding="utf-8")
            pulito = radice / "altro.py"
            pulito.write_text("from PIL import Image\n", encoding="utf-8")
            self.assertEqual(usi_di_imagemath(radice, [finto, pulito]), [("programma.py", 1), ("programma.py", 2)])

    def test_le_prove_e_le_cartelle_da_saltare_non_contano(self):
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            (radice / "tests").mkdir()
            prova = radice / "tests" / "test_x.py"
            prova.write_text("ImageMath\n", encoding="utf-8")
            self.assertEqual(usi_di_imagemath(radice, [prova, radice / "non_esiste.py"]), [])

    def test_il_foglio_dei_noti_ha_il_difetto_di_pillow(self):
        testo = pd.FOGLIO_NOTI.read_text(encoding="utf-8")
        noti = pd.leggi_noti(testo)
        self.assertIn((CODICE, "pillow"), noti)
        self.assertIn(("CVE-2026-137940", "pillow"), noti)
        riga = next(r for r in testo.splitlines() if r.startswith(CODICE))
        self.assertIn("ImageMath", riga)


if __name__ == "__main__":
    unittest.main()
