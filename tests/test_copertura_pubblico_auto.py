import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import copertura_pubblico_auto as cpa
from tools import sonar_copertura
from tools.controlli_pubblici import Esito


def file_sonar(path, nuove):
    return {"key": "k:" + path, "path": path, "measures": [{"periods": [{"value": str(nuove)}]}]}


RIGHE = {"sources": [{"line": 3, "isNew": True, "lineHits": 0}, {"line": 4, "isNew": True, "lineHits": 2},
                     {"line": 5, "isNew": False, "lineHits": 0}]}


def toppe(files, righe=RIGHE):
    return (mock.patch.object(sonar_copertura, "_file_della_pr", return_value=files),
            mock.patch.object(sonar_copertura, "_chiedi", return_value=righe))


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.runs = Path(d.name)
        self.fila = self.runs / "cotti-ordini" / "fila.txt"
        self.fila.parent.mkdir()
        self.fila.write_text("# commento\nuno.txt\n", encoding="utf-8")

    def corregge(self, files, ramo="sviluppo", numero=12):
        a, b = toppe(files)
        with a, b:
            return cpa.correggi(ramo, numero, self.runs, "t")


class TestCorreggi(Base):
    def test_scrive_ordine_e_lo_mette_in_cima(self):
        nome = self.corregge([file_sonar("tools/a.py", 2), file_sonar("tools/b.py", 0)])
        self.assertEqual(nome, "rilavora-copertura-sviluppo-1")
        self.assertEqual(self.fila.read_text().splitlines()[:2], ["# commento", "rilavora-copertura-sviluppo-1.txt"])
        testo = (self.fila.parent / f"{nome}.txt").read_text()
        self.assertIn("tools/a.py: righe 3", testo)
        self.assertNotIn("tools/b.py", testo)
        self.assertEqual(json.loads((self.runs / cpa.STATO).read_text())["sviluppo"]["tentativi"], 1)

    def test_non_ripete_se_ancora_in_fila(self):
        self.corregge([file_sonar("tools/a.py", 1)])
        self.assertIsNone(self.corregge([file_sonar("tools/a.py", 1)]))

    def test_dopo_che_e_uscito_dalla_fila_ne_scrive_un_altro_fino_al_tetto(self):
        for n in range(1, cpa.TENTATIVI_MASSIMI + 1):
            self.fila.write_text("uno.txt\n")
            self.assertEqual(self.corregge([file_sonar("tools/a.py", 1)]), f"rilavora-copertura-sviluppo-{n}")
        self.fila.write_text("uno.txt\n")
        self.assertIsNone(self.corregge([file_sonar("tools/a.py", 1)]))

    def test_massimo_cinque_file(self):
        files = [file_sonar(f"tools/m{i}.py", 1) for i in range(8)]
        testo = (self.fila.parent / f"{self.corregge(files)}.txt").read_text()
        self.assertEqual(testo.count("- tools/"), cpa.FILE_PER_ORDINE)

    def test_nessuna_riga_scoperta_non_scrive(self):
        self.assertIsNone(self.corregge([file_sonar("tools/a.py", 0)]))
        self.assertIsNone(self.corregge([{"key": "k", "path": "p", "measures": []}]))
        a, b = toppe([file_sonar("tools/a.py", 1)], {"sources": [{"line": 1, "isNew": False, "lineHits": 0}]})
        with a, b:
            self.assertIsNone(cpa.correggi("sviluppo", 12, self.runs, "t"))

    def test_spenta_o_senza_pr(self):
        (self.runs / cpa.SPENTA).write_text("")
        self.assertIsNone(self.corregge([file_sonar("tools/a.py", 1)]))
        (self.runs / cpa.SPENTA).unlink()
        self.assertIsNone(self.corregge([file_sonar("tools/a.py", 1)], numero=0))

    def test_stato_rotto_e_fila_mancante(self):
        (self.runs / cpa.STATO).write_text("non json")
        self.fila.unlink()
        self.assertEqual(self.corregge([file_sonar("tools/a.py", 1)], ramo="casa/Ab-1.x"), "rilavora-copertura-casa-ab-1-x-1")
        self.assertTrue(self.fila.is_file())

    def test_misura_senza_periodi(self):
        self.assertEqual(cpa._nuove_scoperte({"measures": [{"value": "2"}]}), 2)
        self.assertEqual(cpa._nuove_scoperte({"measures": [{"period": {"value": "3"}}]}), 3)


class TestDopoEsame(Base):
    def test_solo_se_rosso_e_analizzato(self):
        with mock.patch.object(cpa, "correggi", return_value="x") as c:
            self.assertIsNone(cpa.dopo_esame(Esito("verde", "", 1, True), "sviluppo"))
            self.assertIsNone(cpa.dopo_esame(Esito("rosso", "", 1, False), "sviluppo"))
            self.assertEqual(cpa.dopo_esame(Esito("rosso", "", 1, True), "sviluppo", self.runs, "t"), "x")
            c.assert_called_once_with("sviluppo", 1, self.runs, "t")

    def test_errori_non_nascondono_il_rosso(self):
        for errore in (sonar_copertura.CoperturaNonLetta("no"), OSError("x"), KeyError("k")):
            with mock.patch.object(cpa, "correggi", side_effect=errore):
                self.assertIsNone(cpa.dopo_esame(Esito("rosso", "", 1, True), "sviluppo"))


if __name__ == "__main__":
    unittest.main()
