"""Scelta delle prove per land e promozione (tools/prove_senza_suite.py): mai la suite intera."""
import tempfile
import unittest
from pathlib import Path

from tools import prove_senza_suite as ps


class Scegli(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.wt = Path(cartella.name)
        for nome in ("tools/alfa.py", "tools/solo.py", "tools/avvia.sh", "elenco.txt", "x.plist", "tools/__init__.py"):
            self.scrivi(nome, "")
        self.scrivi("tests/test_alfa.py", "from tools import alfa\n")
        self.scrivi("tests/test_script.py", 'S = "tools/avvia.sh"\n')
        self.scrivi("tests/test_regola.py", "# prova-di-regola\n")

    def scrivi(self, nome, testo):
        file = self.wt / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo)

    def test_ogni_file_porta_le_sue_prove_e_i_controlli_rapidi(self):
        s = ps.scegli(self.wt, ["tools/alfa.py", "tools/avvia.sh", "tools/__init__.py", "n.md"])
        self.assertEqual(s.moduli, ["test_alfa", "test_regola", "test_script"])
        self.assertEqual((s.bloccanti, s.senza_prove, s.motivo_blocco()), ([], [], None))

    def test_pacchetto_non_vuoto_e_nome_senza_estensione(self):
        self.scrivi("alfa/__init__.py", "X = 1\n")
        self.scrivi("com.casa.fila.plist", "")
        self.scrivi("tests/test_servizio.py", 'ETICHETTA = "com.casa.fila"\n')
        s = ps.scegli(self.wt, ["alfa/__init__.py", "com.casa.fila.plist"])
        self.assertEqual(s.moduli, ["test_alfa", "test_regola", "test_servizio"])
        self.assertEqual((s.bloccanti, s.senza_prove), ([], []))

    def test_file_non_python_senza_prove_si_segnala_soltanto(self):
        s = ps.scegli(self.wt, ["elenco.txt", "x.plist", "tools/tolto.py"])
        self.assertEqual(s.moduli, ["test_regola"])
        self.assertEqual(s.senza_prove, ["elenco.txt", "x.plist", "tools/tolto.py"])
        self.assertIsNone(s.motivo_blocco())
        self.assertIn("Senza prove", "\n".join(s.righe()))

    def test_python_senza_prove_ferma_e_lo_dice(self):
        s = ps.scegli(self.wt, ["tools/solo.py", "tools/alfa.py"])
        self.assertEqual(s.bloccanti, ["tools/solo.py"])
        self.assertIn("tools/solo.py", s.motivo_blocco())
        self.assertTrue(s.righe()[-1].startswith("ATTENZIONE"))

    def test_oltre_il_limite_parte_solo_una_parte(self):
        for i in range(ps.MASSIMO + 5):
            self.scrivi(f"tests/test_m{i:03}.py", "from tools import alfa\n")
        s = ps.scegli(self.wt, ["tools/alfa.py", "tools/avvia.sh", "tests/test_alfa.py"])
        self.assertEqual(len(s.moduli), ps.MASSIMO + 1)  # più il controllo rapido
        self.assertTrue({"test_alfa", "test_script", "test_regola"} <= set(s.moduli))
        self.assertGreater(s.tagliate, 0)
        self.assertIn("lasciate a GitHub", "\n".join(s.righe()))


if __name__ == "__main__":
    unittest.main()
