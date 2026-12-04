import tempfile
import unittest
from pathlib import Path

from tools import da_spezzare_elenco, spezzatore

SALTATO = "grande-1-a: SALTATO 2026-11-25 09:26:44 L'ordine cita 6 file diversi (massimo 5): spezzalo in ordini più piccoli."


class SpezzatoreSaltatiTest(unittest.TestCase):
    def test_saltato_per_troppi_file_va_spezzato(self):
        with tempfile.TemporaryDirectory() as d:
            stato = Path(d) / "fila-stato.txt"
            stato.write_text(SALTATO + "\n", encoding="utf-8")
            self.assertEqual(da_spezzare_elenco.da_spezzare(stato), ["grande-1-a"])

    def test_saltato_per_altro_motivo_non_si_spezza(self):
        with tempfile.TemporaryDirectory() as d:
            stato = Path(d) / "fila-stato.txt"
            stato.write_text("a-1: SALTATO 2026-11-25 02:36:33 freno serie, ultimi due bocciati\n", encoding="utf-8")
            self.assertEqual(da_spezzare_elenco.da_spezzare(stato), [])

    def test_trova_file_in_sottocartella(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d)
            (c / "freno-serie").mkdir()
            (c / "freno-serie" / "1-moduli.txt").write_text("x", encoding="utf-8")
            self.assertEqual(spezzatore.trova_file(c, "freno-serie-1-moduli"), c / "freno-serie" / "1-moduli.txt")
            self.assertIsNone(spezzatore.trova_file(c, "sparito"))

    def test_senza_file_non_occupa_i_posti(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d)
            (c / "b.txt").write_text("x", encoding="utf-8")
            self.assertEqual(spezzatore.con_file(["a", "b"], c), ["b"])

    def test_nome_gruppo_valido(self):
        g = spezzatore.nome_gruppo("pulizia_mac-1_modulo_worktree_finiti_molto_lungo")
        self.assertRegex(g, r"[a-z0-9][a-z0-9-]{0,40}")
        self.assertTrue(g.endswith("-spezzato"))
