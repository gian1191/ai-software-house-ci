import tempfile
import unittest
from pathlib import Path

from tools import pulizia_fila

ORDINE_NUOVO = "SPIEGAZIONE\nFILE NUOVO tools/uno.py\nFILE NUOVO: tests/test_uno.py\n"
ORDINE_MODIFICA = "FILE: tools/due.py\n<<<<<<< SEARCH\nvecchio = 1\n=======\nnuovo = 2\n>>>>>>> REPLACE\n"


def main_finto(file: dict):
    return lambda percorso: file.get(percorso)


class PuliziaFilaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        self.cartella = self.cwd / "runs" / "cotti-ordini"
        self.cartella.mkdir(parents=True)

    def metti(self, fila: str, ordini: dict):
        (self.cartella / "fila.txt").write_text(fila, encoding="utf-8")
        for nome, testo in ordini.items():
            (self.cartella / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.cartella / nome).write_text(testo, encoding="utf-8")

    def test_ordine_con_file_in_main_si_toglie(self):
        leggi = main_finto({"tools/uno.py": "x", "tests/test_uno.py": "y"})
        self.assertTrue(pulizia_fila.gia_in_main(ORDINE_NUOVO, leggi)[0])

    def test_file_mancante_in_main_si_tiene(self):
        fatto, motivo = pulizia_fila.gia_in_main(ORDINE_NUOVO, main_finto({"tools/uno.py": "x"}))
        self.assertFalse(fatto)
        self.assertIn("tests/test_uno.py", motivo)

    def test_modifica_applicata_si_toglie_non_applicata_si_tiene(self):
        self.assertTrue(pulizia_fila.gia_in_main(ORDINE_MODIFICA, main_finto({"tools/due.py": "nuovo = 2"}))[0])
        self.assertFalse(pulizia_fila.gia_in_main(ORDINE_MODIFICA, main_finto({"tools/due.py": "vecchio = 1"}))[0])

    def test_ordine_senza_prove_si_tiene(self):
        self.assertFalse(pulizia_fila.gia_in_main("Solo parole", main_finto({}))[0])

    def test_senza_applica_non_tocca_niente(self):
        self.metti("a.txt\n", {"a.txt": ORDINE_NUOVO})
        leggi = main_finto({"tools/uno.py": "x", "tests/test_uno.py": "y"})
        righe = pulizia_fila.passo(self.cwd, "20261121", leggi=leggi)
        self.assertEqual(len(righe), 1)
        self.assertTrue((self.cartella / "a.txt").exists())
        self.assertEqual((self.cartella / "fila.txt").read_text(encoding="utf-8"), "a.txt\n")

    def test_con_applica_archivia_toglie_riga_e_file_e_lascia_commenti_e_altri(self):
        fila = "# commento\na.txt\nb.txt\n# a.txt (IN ATTESA: ...)\n"
        self.metti(fila, {"a.txt": ORDINE_NUOVO, "b.txt": ORDINE_NUOVO + "FILE NUOVO tools/ancora_no.py\n"})
        leggi = main_finto({"tools/uno.py": "x", "tests/test_uno.py": "y"})
        registrate: list[str] = []
        righe = pulizia_fila.passo(self.cwd, "20261121", applica=True, leggi=leggi, registra=registrate.extend)
        self.assertEqual(len(righe), 1)
        self.assertEqual(righe, registrate)
        self.assertFalse((self.cartella / "a.txt").exists())
        self.assertTrue((self.cartella / "b.txt").exists())
        archivio = self.cartella / "archivio-ordini-inutili-20261121"
        self.assertTrue((archivio / "a.txt").is_file())
        self.assertEqual((archivio / "fila.prima-pulizia.txt").read_text(encoding="utf-8"), fila)
        self.assertEqual((self.cartella / "fila.txt").read_text(encoding="utf-8"), "# commento\nb.txt\n# a.txt (IN ATTESA: ...)\n")

    def test_riga_senza_file_resta(self):
        self.metti("manca.txt\n", {})
        self.assertEqual(pulizia_fila.passo(self.cwd, "20261121", applica=True, leggi=main_finto({}), registra=lambda r: None), [])
        self.assertEqual((self.cartella / "fila.txt").read_text(encoding="utf-8"), "manca.txt\n")

    def test_percorso_fuori_dalla_cartella_non_si_tocca(self):
        self.metti("../fuori.txt\n", {})
        (self.cartella.parent / "fuori.txt").write_text(ORDINE_NUOVO, encoding="utf-8")
        leggi = main_finto({"tools/uno.py": "x", "tests/test_uno.py": "y"})
        self.assertEqual(pulizia_fila.passo(self.cwd, "20261121", applica=True, leggi=leggi, registra=lambda r: None), [])
        self.assertTrue((self.cartella.parent / "fuori.txt").exists())


    def test_applica_rifiuta_nomi_che_escono_dalla_cartella(self):
        (self.cartella.parent / "fuori.txt").write_text("da non toccare", encoding="utf-8")
        self.metti("ok.txt\n../fuori.txt\n", {"ok.txt": ORDINE_NUOVO})
        tolti = pulizia_fila._applica(self.cartella, {"ok.txt", "../fuori.txt", "/etc/hosts"}, "2026-01-01")
        self.assertEqual(tolti, {"ok.txt"})
        self.assertTrue((self.cartella.parent / "fuori.txt").exists())
        self.assertFalse((self.cartella / "archivio-ordini-inutili-2026-01-01" / "fuori.txt").exists())

    def test_dentro_cartella(self):
        self.assertIsNotNone(pulizia_fila._dentro_cartella(self.cartella, "a/b.txt"))
        self.assertIsNone(pulizia_fila._dentro_cartella(self.cartella, "../x.txt"))
        self.assertIsNone(pulizia_fila._dentro_cartella(self.cartella, "/etc/hosts"))
        self.assertIsNone(pulizia_fila._dentro_cartella(self.cartella, "."))


if __name__ == "__main__":
    unittest.main()
