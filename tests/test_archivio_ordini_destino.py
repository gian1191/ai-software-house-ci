import tempfile
import unittest
from pathlib import Path

from tools import archivio_ordini_destino as destino
from tools.archivio_destino_regole import FATTO, RILAVORA, SCARTA, SPEZZA

NUOVI = "FILE NUOVO: tools/uno.py\ntesto\nFILE NUOVO: tests/test_uno.py\n"
BOCCIATO = "lavoro-spezzato-2-due: finito 2026-12-01 10:00:00 ⚠️ non approvato"


class DestinoOrdini(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.cartella = Path(temporanea.name)

    def ordine(self, relativo: str, testo: str) -> Path:
        file = self.cartella / relativo
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo, encoding="utf-8")
        return file

    def test_file_nuovi_tutti_presenti_gia_fatto(self):
        file = self.ordine("a.txt", NUOVI)
        esito = destino.destino_ordine(file, {"tools/uno.py", "tests/test_uno.py"}, [])
        self.assertEqual(esito, (FATTO, "i file nuovi sono già in main"))

    def test_file_nuovi_mancanti_rilavorazione(self):
        file = self.ordine("a.txt", NUOVI)
        self.assertEqual(destino.destino_ordine(file, set(), [])[0], RILAVORA)
        parziale = destino.destino_ordine(file, {"tools/uno.py"}, [])
        self.assertEqual(parziale[0], RILAVORA)
        self.assertIn("parziale", parziale[1])

    def test_spezzato_senza_bocciature_rilavorazione(self):
        self.ordine("rilavora-spezzato/2-due.txt", "piccolo")
        righe = destino.rapporto(self.cartella, set(), [])
        self.assertEqual(righe[0][1], RILAVORA)

    def test_spezzato_scartato_solo_dopo_due_bocciature(self):
        self.ordine("lavoro-spezzato/2-due.txt", "piccolo")
        self.assertEqual(destino.rapporto(self.cartella, set(), [BOCCIATO])[0][1], RILAVORA)
        self.assertEqual(destino.rapporto(self.cartella, set(), [BOCCIATO, BOCCIATO])[0][1], SCARTA)

    def test_troppi_file_spezzatore(self):
        file = self.ordine("grande.txt", " ".join(f"tools/f{n}.py" for n in range(6)))
        self.assertEqual(destino.destino_ordine(file, set(), [])[0], SPEZZA)

    def test_file_che_non_si_legge_scartato(self):
        self.assertEqual(destino.destino_ordine(self.cartella / "manca.txt", set(), [])[0], SCARTA)

    def test_rapporto_ordinato_senza_gli_elenchi(self):
        self.ordine("z.txt", "z")
        self.ordine("b/a.txt", "a")
        self.ordine("righe-tolte-dalla-fila.txt", "# x.txt")
        self.assertEqual([r[0] for r in destino.rapporto(self.cartella, set(), [])], ["b/a.txt", "z.txt"])

    def test_elenco_dei_superati_del_leggimi(self):
        self.ordine("LEGGIMI.md", "## Già fatti in main o superati (1)\n- x/a.txt\n\n## Idee (1)\n- b.txt\n")
        self.ordine("x/a.txt", "a")
        self.ordine("b.txt", "b")
        self.assertEqual([r[1] for r in destino.rapporto(self.cartella, set(), [])], [RILAVORA, FATTO])

    def test_scrivi_rapporto_con_totali(self):
        uscita = self.cartella / "sotto" / "r.md"
        destino.scrivi_rapporto([("a.txt", FATTO, "x"), ("b.txt", RILAVORA, "y")], uscita)
        testo = uscita.read_text(encoding="utf-8")
        self.assertIn("| a.txt | già fatto | x |", testo)
        self.assertIn("Totale: 2 (già fatto: 1, rilavorazione: 1)", testo)
        destino.scrivi_rapporto([], uscita)
        self.assertIn("Totale: 0\n", uscita.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
