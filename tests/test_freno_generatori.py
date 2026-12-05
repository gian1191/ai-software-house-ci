import contextlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import copertura_non_peggiora as c, freno_generatori as f, sviluppo_rosso as s

P = "rilavora-sviluppo-"


class FrenoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.radice = Path(tmp.name).resolve()
        self.cartella = s.cartella_ordini(self.radice / "runs")
        self.cartella.mkdir(parents=True)
        self.avvisi = []

    def crea(self, nome, segnale="FAIL: x 12", approva=True):
        fatto = f.scrivi_ordine(self.cartella, f"{P}{nome}.txt", "testo", P, segnale, self.avvisi.append)
        if fatto and approva:
            with (self.cartella / "fila-stato.txt").open("a", encoding="utf-8") as stato:
                stato.write(f"{P}{nome}: finito oggi ✅ approvato\n" * 2)
        return fatto

    def test_il_terzo_non_viene_scritto(self):
        self.assertTrue(self.crea("a"))
        self.assertTrue(self.crea("b", "FAIL: x 99"))
        self.assertFalse(self.crea("c"))
        self.assertFalse(self.crea("d"))
        self.assertFalse((self.cartella / f"{P}c.txt").exists())
        self.assertEqual(len(self.avvisi), 1)
        self.assertTrue((self.radice / "runs" / "avvisi" / "freno-rilavora-sviluppo.txt").is_file())
        self.assertTrue(self.crea("e", "FAIL: altro"))
        f.azzera(self.cartella, P)
        f.azzera(self.cartella, P)
        self.assertTrue(self.crea("g"))

    def test_non_approvati_non_contano_e_nome_sbagliato(self):
        for nome in "abc":
            self.assertTrue(self.crea(nome, approva=False))
        with self.assertRaises(ValueError):
            f.scrivi_ordine(self.cartella, "../x.txt", "t", P, "s")

    def test_notifica(self):
        chiamate = []
        f.notifica("ciao", lambda comando, **k: chiamate.append(comando))
        self.assertEqual(chiamate[0][-1], "ciao")

        def rotto(*a, **k):
            raise OSError
        self.assertIsNone(f.notifica("ciao", rotto))

    def test_copertura_frenata_non_scrive(self):
        (self.cartella / "fila.txt").write_text("", encoding="utf-8")
        esegui = mock.Mock(return_value=SimpleNamespace(returncode=0, stdout="9\n"))
        with mock.patch.dict("os.environ", {"SONAR_TOKEN": "x"}), contextlib.chdir(self.radice), \
                mock.patch.object(c, "scoperte", return_value={"tools/a.py": 3}), \
                mock.patch.object(f, "frenato", return_value=True), mock.patch.object(f.subprocess, "run"):
            self.assertIn("freno attivo", c.passo(self.radice, esegui)[0])
        self.assertEqual((self.cartella / "fila.txt").read_text(encoding="utf-8"), "")

    def test_sviluppo_rosso_si_ferma_e_riparte_col_verde(self):
        (self.cartella / "fila.txt").write_text("", encoding="utf-8")
        stato_giro = {"headSha": "", "conclusion": "failure"}

        def esegui(comando):
            if comando[1:3] == ["run", "list"]:
                return SimpleNamespace(returncode=0, stdout=json.dumps([dict(stato_giro, databaseId=1, status="completed")]))
            return SimpleNamespace(returncode=0, stdout="job\tpasso\t2026-01-01T00:00:00Z FAIL: test_y" if "view" in comando else "[]")

        def giro(sha, approva=True):
            stato_giro["headSha"] = sha
            righe = s.passo(self.radice, esegui)
            if approva:
                with (self.cartella / "fila-stato.txt").open("a", encoding="utf-8") as stato:
                    stato.write(f"{P}{sha}: avviato x\n{P}{sha}: finito x ✅ approvato\n")
            return righe
        with mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": "0", "SONAR_TOKEN": ""}), \
                mock.patch.object(f.subprocess, "run"), contextlib.chdir(self.radice):
            giro("11111111")
            giro("22222222")
            self.assertIn("freno attivo", giro("33333333", False)[0])
            self.assertNotIn("33333333", (self.cartella / "fila.txt").read_text(encoding="utf-8"))
            stato_giro["conclusion"] = "success"
            giro("44444444", False)
            stato_giro["conclusion"] = "failure"
            self.assertIn("messo in testa", giro("55555555", False)[0])


if __name__ == "__main__":
    unittest.main()
