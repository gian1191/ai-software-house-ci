import tempfile
import unittest
from pathlib import Path

from tools import archivio_ordini_giro as modulo
from tools.archivio_destino_regole import FATTO, RILAVORA, SCARTA, SPEZZA

GRANDE = " ".join(f"tools/f{n}.py" for n in range(6))


class GiroOrdini(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.ordini = Path(temporanea.name).resolve()
        self.archivio = self.ordini / "archivio"
        self.copia = self.ordini / "copia"
        self.archivio.mkdir()

    def ordine(self, relativo: str, testo: str) -> None:
        file = self.archivio / relativo
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo, encoding="utf-8")

    def giro(self, **altro) -> dict:
        righe = ["brutto: finito ⚠️ non approvato"] * 2
        return modulo.giro(self.archivio, self.ordini, self.copia, {"tools/c.py"}, righe, **altro)

    def tutti(self, testo: str) -> list[Path]:
        return [f for f in self.ordini.rglob("*.txt") if f.read_text(encoding="utf-8") == testo]

    def test_copia_sempre_e_il_gia_fatto_si_elimina(self):
        testi = {"fatto.txt": "FILE NUOVO: tools/c.py", "brutto.txt": "brutto", "x/piccolo.txt": "piccolo",
                 "grande.txt": GRANDE}
        for nome, testo in testi.items():
            self.ordine(nome, testo)
        esito = self.giro()
        self.assertEqual([esito[d] for d in (FATTO, SCARTA, RILAVORA, SPEZZA)], [1, 1, 1, 1])
        self.assertEqual(esito["da_mettere_in_fila"], ["rimessi/x/piccolo.txt"])
        for nome, testo in testi.items():
            self.assertEqual(len(self.tutti(testo)), 1 if nome == "fatto.txt" else 2)
        self.assertFalse((self.archivio / "fatto.txt").exists())
        self.assertEqual(len(list(self.copia.rglob("fatto.txt"))), 1)
        self.assertTrue((self.archivio / "scartati/brutto.txt").is_file())
        self.assertTrue((self.ordini / "da-spezzare/grande.txt").is_file())
        self.assertIn("fatto.txt", (self.archivio / modulo.STATO).read_text(encoding="utf-8"))

    def test_per_giro_e_pezzo_uno_prima(self):
        for numero in (10, 2, 1):
            self.ordine(f"a-spezzato/{numero}-p.txt", f"pezzo {numero}")
        for numero in range(3):
            self.ordine(f"g{numero}.txt", GRANDE + str(numero))
        esito = self.giro()
        self.assertEqual(esito["da_mettere_in_fila"],
                         ["rimessi/a-spezzato/1-p.txt", "rimessi/a-spezzato/2-p.txt"])
        self.assertEqual((esito[SPEZZA], esito["restano"]), (2, 2))

    def test_secondo_giro_non_rifa(self):
        self.ordine("fatto.txt", "FILE NUOVO: tools/c.py")
        self.ordine("piccolo.txt", "piccolo")
        self.giro()
        secondo = self.giro()
        self.assertEqual([secondo[d] for d in (FATTO, SCARTA, RILAVORA, SPEZZA)], [0, 0, 0, 0])
        self.assertEqual(secondo["da_mettere_in_fila"], [])

    def test_non_sovrascrive(self):
        for testo in ("primo", "secondo"):
            self.ordine("a.txt", testo)
            esito = self.giro()
        self.assertEqual(esito["da_mettere_in_fila"], ["rimessi/a.2.txt"])
        self.assertEqual((self.ordini / "rimessi/a.txt").read_text(encoding="utf-8"), "primo")
        self.assertEqual(len(list(self.copia.rglob("*.txt"))), 2)

    def test_archivio_assente(self):
        self.archivio.rmdir()
        self.assertEqual(self.giro()["restano"], 0)
        self.assertFalse(self.archivio.exists())


if __name__ == "__main__":
    unittest.main()
