import json
import tempfile
import unittest
from pathlib import Path

from tools import archivio_ordini_spezza as modulo
from tools import spezzatore_tetto

PEZZO = "SPIEGAZIONE SEMPLICE: x\nFILE NUOVO: tools/{0}.py\nunittest"
BUONA = json.dumps([{"nome": n, "testo": PEZZO.format(n)} for n in ("uno", "due")])


class SpezzaArchivio(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.ordini = Path(temporanea.name).resolve()
        self.archivio = self.ordini / "archivio"
        self.copia = self.ordini / "copia"
        self.grande = self.ordine("x/grande.txt")

    def ordine(self, relativo: str) -> Path:
        file = self.ordini / modulo.DA_SPEZZARE / relativo
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("grande", encoding="utf-8")
        return file

    def spezza(self, risposta: str) -> list[str]:
        return modulo.spezza(self.archivio, self.ordini, self.copia, lambda prompt: risposta)

    def test_spezzato_e_messo_in_fila(self):
        self.assertIn("spezzato in 2", self.spezza(BUONA)[0])
        fila = (self.ordini / "fila.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(fila[0], "x-grande-spezzato/1-uno.txt")
        self.assertIn("dopo x-grande-spezzato/1-uno.txt in main", fila[1])
        self.assertTrue((self.archivio / "spezzati/x/grande.txt").is_file())
        self.assertEqual(len(list(self.copia.rglob("grande.txt"))), 1)
        self.assertEqual(self.spezza(BUONA), [])

    def test_non_sovrascrive_un_gruppo(self):
        (self.ordini / "x-grande-spezzato").mkdir()
        self.spezza(BUONA)
        self.assertTrue((self.ordini / "x-grande-spezzato-2/1-uno.txt").is_file())
        self.assertEqual(list((self.ordini / "x-grande-spezzato").iterdir()), [])

    def test_scartato_al_secondo_fallimento(self):
        self.assertIn("riprovo", self.spezza("non è un elenco")[0])
        self.assertIn("scartato", self.spezza("non è un elenco")[0])
        self.assertTrue((self.archivio / "scartati/x/grande.txt").is_file())
        self.assertFalse(self.grande.exists())

    def test_senza_risposta_il_tentativo_non_conta(self):
        for _ in range(3):
            self.assertIn("nessuna risposta", self.spezza("")[0])
        self.assertTrue(self.grande.exists())

    def test_tetto_del_giorno(self):
        spezzatore_tetto.registra(self.ordini / "spezzatore-tetto", spezzatore_tetto.TETTO)
        self.assertEqual(self.spezza(BUONA), [])


if __name__ == "__main__":
    unittest.main()
