import tempfile
import unittest
from pathlib import Path

from tools import promuovi

RADICE = Path(__file__).resolve().parent.parent
FOGLIO = RADICE / ".claude" / "collegamento-minimo.txt"


def percorsi_mancanti(testo, radice=RADICE):
    """Ritorna i percorsi nominati fuori dai commenti che non esistono nel progetto.

    Quelli che il manifesto lascia fuori dalla copia pubblica si controllano solo dove c'è docs/architettura/."""
    manifesto = (RADICE / promuovi.MANIFESTO).read_text(encoding="utf-8")
    progetto_intero = (radice / "docs" / "architettura").is_dir()
    mancanti = []
    for riga in testo.splitlines():
        pulita = riga.strip()
        if not pulita or pulita.startswith("#"):
            continue
        if not progetto_intero and not promuovi.filtra([pulita], manifesto):
            continue
        if not (radice / pulita.rstrip("/")).exists():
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

    def test_senza_cartella_architettura_le_pagine_tecniche_si_saltano(self):
        with tempfile.TemporaryDirectory() as cartella:
            trovati = percorsi_mancanti("docs/architettura/x.md\ntools/non_esiste.py\n", Path(cartella))
        self.assertEqual(trovati, ["tools/non_esiste.py"])

    def test_con_cartella_architettura_la_pagina_assente_manca(self):
        with tempfile.TemporaryDirectory() as cartella:
            (Path(cartella) / "docs" / "architettura").mkdir(parents=True)
            trovati = percorsi_mancanti("docs/architettura/x.md\n", Path(cartella))
        self.assertEqual(trovati, ["docs/architettura/x.md"])


if __name__ == "__main__":
    unittest.main()
