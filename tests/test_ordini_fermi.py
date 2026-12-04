import tempfile
import unittest
from pathlib import Path

from tools import ordini_fermi as of

NON_PRONTI = "finito 2026-11-23 21:00:00 ❌ Servizi non pronti: sistemali e rilancia."


def _casa(d, stato, fila="", ordini=("uno.txt",)):
    c = Path(d)
    for o in ordini:
        (c / o).write_text("ordine", encoding="utf-8")
    (c / "fila-stato.txt").write_text(stato, encoding="utf-8")
    (c / "fila.txt").write_text(fila, encoding="utf-8")
    return c


class TestOrdiniFermi(unittest.TestCase):
    def test_non_superato_si_rimette_in_fila(self):
        with tempfile.TemporaryDirectory() as d:
            c = _casa(d, f"uno: {NON_PRONTI}\n")
            superati, rimettere = of.piano(c, lambda _: None)
            self.assertEqual((superati, rimettere), ([], ["uno.txt"]))

    def test_gia_in_fila_anche_commentato_non_si_ripete(self):
        with tempfile.TemporaryDirectory() as d:
            c = _casa(d, f"uno: {NON_PRONTI}\n", fila="# uno.txt (IN PAUSA)\n")
            self.assertEqual(of.piano(c, lambda _: None), ([], []))

    def test_file_sparito_e_superato(self):
        with tempfile.TemporaryDirectory() as d:
            c = _casa(d, f"sparito: {NON_PRONTI}\n", ordini=())
            superati, rimettere = of.piano(c, lambda _: None)
            self.assertEqual([n for n, _ in superati], ["sparito"])
            self.assertEqual(rimettere, [])

    def test_al_massimo_due_per_giro(self):
        with tempfile.TemporaryDirectory() as d:
            nomi = ("a.txt", "b.txt", "c.txt")
            stato = "".join(f"{n[:-4]}: {NON_PRONTI}\n" for n in nomi)
            c = _casa(d, stato, ordini=nomi)
            self.assertEqual(len(of.piano(c, lambda _: None)[1]), 2)

    def test_approvato_e_gia_noto_non_si_tocca(self):
        self.assertFalse(of.e_fermo("finito 2026-11-23 ✅ approvato dopo 1 cicli"))
        self.assertFalse(of.e_fermo("finito 2026-11-23 non serve più: x"))
        self.assertTrue(of.e_fermo("finito 2026-11-24 22:01:35"))

    def test_applica_archivia_e_rimette(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = Path(d)
            c = cwd / "runs" / "cotti-ordini"
            c.mkdir(parents=True)
            _casa(c, f"uno: {NON_PRONTI}\nsparito: {NON_PRONTI}\n")
            of.passo(cwd, "20261126", applica=True, leggi=lambda _: None)
            self.assertIn("uno.txt", (c / "fila.txt").read_text(encoding="utf-8"))
            self.assertIn("sparito: finito", (c / "fila-stato.txt").read_text(encoding="utf-8").splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
