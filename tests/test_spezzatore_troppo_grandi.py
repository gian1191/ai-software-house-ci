import tempfile
import unittest
from pathlib import Path

from tools import spezzatore_troppo_grandi as stg


class TroppoGrandiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cartella = Path(self.tmp.name)

    def ordine(self, nome, righe):
        (self.cartella / nome).write_text("\n".join(righe) + "\n", encoding="utf-8")

    def test_quattro_file_segnalato(self):
        self.ordine("a.txt", [f"FILE: tools/f{i}.py" for i in range(4)])
        self.assertEqual(stg.troppo_grandi(self.cartella, ["a.txt"]), ["a.txt"])

    def test_tre_file_no(self):
        self.ordine("a.txt", [f"FILE: tools/f{i}.py" for i in range(3)])
        self.assertEqual(stg.troppo_grandi(self.cartella, ["a.txt"]), [])

    def test_file_nuovi_non_contano(self):
        self.ordine("a.txt", [f"FILE NUOVO: tools/f{i}.py" for i in range(6)])
        self.assertEqual(stg.troppo_grandi(self.cartella, ["a.txt"]), [])

    def test_nome_inesistente_ignorato(self):
        self.assertEqual(stg.troppo_grandi(self.cartella, ["non-c-e.txt"]), [])

    def test_ordine_della_coda(self):
        for nome in ("b.txt", "a.txt"):
            self.ordine(nome, [f"FILE: tools/f{i}.py" for i in range(4)])
        self.assertEqual(stg.troppo_grandi(self.cartella, ["b.txt", "a.txt"]), ["b.txt", "a.txt"])


if __name__ == "__main__":
    unittest.main()
