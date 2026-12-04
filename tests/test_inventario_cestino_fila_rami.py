"""inventario_casa, pulizia_cestino e pulizia_fila: rami rari in cartelle temporanee."""
import io
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tools import inventario_casa as inv, pulizia_cestino, pulizia_fila


class Inventario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def scrivi(self, testo):
        f = self.dir / "s.md"
        f.write_text(testo)
        return inv._legge_frontmatter(f)

    def test_frontmatter_rotto_o_assente(self):
        self.assertEqual(inv._legge_frontmatter(self.dir / "manca.md"), ("manca", ""))
        self.assertEqual(self.scrivi("niente"), ("s", ""))
        self.assertEqual(self.scrivi("---"), ("s", ""))
        self.assertEqual(self.scrivi("---\nname: x\n"), ("s", ""))

    def test_frontmatter_buono_senza_nome(self):
        self.assertEqual(self.scrivi("---\nname: 'a'\ndescription: \"b\"\n---\n"), ("a", "b"))
        self.assertEqual(self.scrivi("---\ndescription: d\n---\n"), ("s", "d"))

    def test_docstring_illeggibile_o_con_errore_di_sintassi(self):
        self.assertEqual(inv._docstring_modulo(self.dir / "manca.py"), "")
        (self.dir / "x.py").write_text("def (:\n")
        self.assertEqual(inv._docstring_modulo(self.dir / "x.py"), "")

    def test_inventario_con_skill_senza_descrizione_e_taglio(self):
        (self.dir / "skills").mkdir()
        (self.dir / "skills" / "a.md").write_text("---\nname: solo\n---\n")
        testo = inv.inventario(self.dir)
        self.assertIn("  solo\n", testo + "\n")
        corto = inv.inventario(self.dir, limite=10)
        self.assertTrue(corto.endswith(" [...]") or len(corto) <= 10)
        self.assertLessEqual(len(inv.inventario(self.dir, limite=3)), 3)


class Cestino(unittest.TestCase):
    def prepara(self, tmp, nome="20200101"):
        cartella = Path(tmp) / "runs" / "cestino-sessioni" / nome
        (cartella / "sess").mkdir(parents=True)
        return cartella

    def test_data_impossibile_e_nome_non_valido(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.prepara(tmp, "20201399")
            self.prepara(tmp, "abc")
            self.assertEqual(pulizia_cestino.da_svuotare(Path(tmp), "20260101", 7, lambda n: False), [])

    def test_errore_nel_cancellare_e_registro(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.prepara(tmp)
            registra = mock.Mock()
            with mock.patch.object(pulizia_cestino.shutil, "rmtree", side_effect=OSError("bloccata")):
                righe = pulizia_cestino.passo(Path(tmp), "20260101", applica=True, registra=registra, protetta=lambda n: False)
        self.assertIn("Non ho potuto svuotare", righe[0])
        registra.assert_called_once_with(righe)

    def test_main_senza_e_con_lavoro(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                self.assertEqual(pulizia_cestino.main(["--cwd", tmp]), 0)
            self.assertIn("Niente da svuotare.", out.getvalue())
            self.prepara(tmp)
            with mock.patch.object(pulizia_cestino, "sessione_protetta", return_value=False), \
                    mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                pulizia_cestino.main(["--cwd", tmp])
            self.assertIn("Toglierei", out.getvalue())


class Fila(unittest.TestCase):
    def test_senza_fila_non_toglie_nulla(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(pulizia_fila.da_togliere(Path(tmp), lambda p: None), [])

    def test_percorso_con_errore_non_e_dentro(self):
        with tempfile.TemporaryDirectory() as tmp:
            reale = Path(tmp).resolve()
            with mock.patch.object(Path, "resolve", side_effect=[reale, OSError("giro")]):
                self.assertIsNone(pulizia_fila._dentro_cartella(Path(tmp), "a.txt"))

    def test_main_senza_ordini_da_togliere(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pulizia_fila, "passo", return_value=[]) as passo, \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(pulizia_fila.main(["--cwd", tmp, "--esegui"]), 0)
        self.assertTrue(passo.call_args.kwargs["applica"])
        self.assertIn("Nessun ordine da togliere.", out.getvalue())

    def test_passo_usa_la_lettura_da_main_se_manca_leggi(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(pulizia_fila, "_leggi_da_main", return_value=lambda p: None) as leggi:
                self.assertEqual(pulizia_fila.passo(Path(tmp), "20260101"), [])
        leggi.assert_called_once()


if __name__ == "__main__":
    unittest.main()
