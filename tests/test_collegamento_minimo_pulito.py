import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
FOGLIO = RADICE / ".claude" / "collegamento-minimo.txt"


def percorsi_mancanti(testo):
    """Ritorna i percorsi nominati fuori dai commenti che non esistono nel progetto."""
    mancanti = []
    for riga in testo.splitlines():
        pulita = riga.strip()
        if not pulita or pulita.startswith("#"):
            continue
        if not (RADICE / pulita.rstrip("/")).exists():
            mancanti.append(pulita)
    return mancanti


class TestCollegamentoMinimoPulito(unittest.TestCase):
    def test_ogni_file_del_foglio_esiste(self):
        testo = FOGLIO.read_text(encoding="utf-8")
        self.assertEqual(percorsi_mancanti(testo), [], "nel foglio dei permessi c'è un file che non esiste")

    def test_il_controllo_avvisa_se_una_riga_nomina_un_file_finto(self):
        with tempfile.TemporaryDirectory() as cartella:
            finto = Path(cartella) / "foglio.txt"
            finto.write_text("# commento\ntools/non_esiste.py\n", encoding="utf-8")
            trovati = percorsi_mancanti(finto.read_text(encoding="utf-8"))
        self.assertEqual(trovati, ["tools/non_esiste.py"])


if __name__ == "__main__":
    unittest.main()
