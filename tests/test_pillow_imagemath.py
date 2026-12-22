# prova-di-regola
"""B76b: il difetto noto di Pillow vale perché la casa non usa ImageMath. Se compare, la prova diventa rossa."""
import os
import re
import tempfile
import unittest
from pathlib import Path

from tools import pacchetti_difetti as pd

RADICE = Path(__file__).resolve().parent.parent
CODICE = "GHSA-rr9w-vmjp-9cg9"
USO = re.compile(r"\bImageMath\b")
POTA = {".git", ".venv", "node_modules", "work", "runs", "__pycache__"}  # a qualunque profondità
SALTA_IN_CIMA = {"tests"}  # solo in cima al progetto: le prove della casa


def _da_saltare(parti):
    return bool(POTA & set(parti[:-1])) or (len(parti) > 1 and parti[0] in SALTA_IN_CIMA)


def _programmi(radice):
    """Tutti i .py sotto la radice, senza git: la promozione prova in una cartella che non è un progetto git."""
    for cartella, sotto, nomi in os.walk(radice):
        relativa = Path(cartella).relative_to(radice)
        sotto[:] = sorted(d for d in sotto
                          if d not in POTA and not (relativa == Path(".") and d in SALTA_IN_CIMA))
        for nome in sorted(nomi):
            if nome.endswith(".py"):
                yield Path(cartella) / nome


def usi_di_imagemath(radice, file_elencati=None):
    """I programmi (non le prove) che nominano ImageMath: (file, numero di riga)."""
    radice = Path(radice)
    if file_elencati is None:
        file_elencati = _programmi(radice)
    trovati = []
    for percorso in file_elencati:
        relativo = percorso.relative_to(radice)
        if _da_saltare(relativo.parts) or not percorso.is_file():
            continue
        for numero, riga in enumerate(percorso.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if USO.search(riga):
                trovati.append((relativo.as_posix(), numero))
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

    def test_funziona_in_una_cartella_senza_git(self):
        # La promozione della casa lancia le prove in una copia che non è un progetto git.
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            (radice / "tools" / "tests").mkdir(parents=True)
            (radice / "tools" / "finto.py").write_text("from PIL import ImageMath\n", encoding="utf-8")
            (radice / "tools" / "tests" / "dentro.py").write_text("ImageMath\n", encoding="utf-8")
            (radice / "pulito.py").write_text("from PIL import Image\n", encoding="utf-8")
            for nascosta in ("tests", ".venv", "work", "runs", "node_modules"):
                (radice / nascosta / "pkg").mkdir(parents=True)
                (radice / nascosta / "pkg" / "x.py").write_text("ImageMath\n", encoding="utf-8")
            (radice / "tools" / "nota.txt").write_text("ImageMath\n", encoding="utf-8")
            self.assertFalse((radice / ".git").exists())
            self.assertEqual(usi_di_imagemath(radice),
                             [("tools/finto.py", 1), ("tools/tests/dentro.py", 1)])


if __name__ == "__main__":
    unittest.main()
