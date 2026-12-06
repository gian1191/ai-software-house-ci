import tempfile
import unittest
from pathlib import Path

from tools import archivio_ordine_sostituito as lavoro


class SostituitoInFila(unittest.TestCase):
    def fila(self, testo: str) -> Path:
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        cartella = Path(temporanea.name)
        (cartella / "fila.txt").write_text(testo, encoding="utf-8")
        return cartella

    def test_tolto_perche_gia_fatto(self):
        cartella = self.fila("# analisi-fable/ci-0b-eccezione-ci.txt (5/12: tolto, lavoro già fatto)\n")
        self.assertIn("già fatto", lavoro.sostituito_in_fila(cartella, "analisi-fable-ci-0b-eccezione-ci"))

    def test_tolto_come_doppione_non_conta(self):
        cartella = self.fila("# riscritti_0112/casa_precontrollo-1b1_codice.txt (5/12: tolto, superato o doppione)\n")
        self.assertEqual("", lavoro.sostituito_in_fila(cartella, "riscritti_0112-casa_precontrollo-1b1_codice"))

    def test_versione_bis_attiva_in_fila(self):
        cartella = self.fila("timeout-suite/3-default-orchestrator-bis.txt\n")
        self.assertIn("riscritta", lavoro.sostituito_in_fila(cartella, "timeout-suite-1-default-orchestrator"))

    def test_bis_commentata_non_conta(self):
        cartella = self.fila("# timeout-suite/3-default-orchestrator-bis.txt (5/12: tolto)\n")
        self.assertEqual("", lavoro.sostituito_in_fila(cartella, "timeout-suite-1-default-orchestrator"))

    def test_altro_ordine_bis_non_conta(self):
        cartella = self.fila("timeout-suite/4-esempio-config-bis.txt\n")
        self.assertEqual("", lavoro.sostituito_in_fila(cartella, "timeout-suite-1-default-orchestrator"))


if __name__ == "__main__":
    unittest.main()
