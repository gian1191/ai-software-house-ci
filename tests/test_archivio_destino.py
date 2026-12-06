"""Il giro che dà una fine al lavoro archiviato: cartelle vere, gh e git finti."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import archivio_destino as ad
from tools import pulizia_sessioni_archivia as pa

S = "Casa-20261201-094622"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = Path(tmp.name).resolve()
        self.runs = self.cwd / "runs"
        self.ordini = self.runs / "cotti-ordini"
        self.ordini.mkdir(parents=True)
        (self.ordini / "fila.txt").write_text("# nota\naltro.txt\n", encoding="utf-8")
        self.aperte = "0"

    def esegui(self, cmd, **_kw):
        if cmd[0] == "gh":
            return subprocess.CompletedProcess(cmd, 0, self.aperte, "")
        return subprocess.CompletedProcess(cmd, 1, "", "")

    def voce(self, ordine="ordine-a", testo="fai questo", tipo=pa.SCARTATA, sessione=S):
        if testo:
            (self.ordini / "archivio-ordini-x").mkdir(exist_ok=True)
            (self.ordini / "archivio-ordini-x" / f"{ordine}.txt").write_text(testo, encoding="utf-8")
        voce = {"sessione": sessione, "ordine": ordine, "motivo": "m", "tipo": tipo, "commit": "c",
                "archiviata": "20261201", "scadenza": "20261231", "stato": pa.IN_ARCHIVIO}
        pa.scrivi_registro(self.runs, pa.leggi_registro(self.runs) + [voce])

    def giro(self, applica=True, risposta=""):
        return ad.passo(self.cwd, "20261204", applica=applica, esegui=self.esegui, chiama=lambda _p: risposta)

    def fila(self):
        return (self.ordini / "fila.txt").read_text(encoding="utf-8").splitlines()


class GiroTest(Base):
    def test_piccolo_torna_in_cima_una_volta_sola(self):
        self.voce()
        self.assertIn("rilavorazione", self.giro()[0])
        self.assertEqual(self.fila()[1], "rilavora-arch-20261201-094622.txt")
        self.assertEqual(self.giro(), [])

    def test_in_fila_uscito_dalla_fila_viene_deciso(self):
        self.voce(tipo=pa.IN_FILA)
        self.assertIn("rilavorazione", self.giro()[0])

    def test_in_fila_ancora_in_fila_resta_fermo(self):
        self.voce(tipo=pa.IN_FILA)
        (self.ordini / "fila.txt").write_text("ordine-a.txt\n", encoding="utf-8")
        self.assertEqual(self.giro(), [])

    def test_prova_a_vuoto_non_scrive(self):
        self.voce()
        self.assertIn("sarebbe", self.giro(applica=False)[0])
        self.assertEqual(ad.lavoro.leggi_destini(self.runs), {})

    def test_una_rilavorazione_per_volta(self):
        self.voce()
        self.voce(ordine="ordine-b", sessione="Casa-20261202-101010")
        self.assertEqual(len(self.giro()), 1)

    def test_troppe_pr_si_aspetta(self):
        self.aperte = "5"
        self.voce()
        self.assertEqual(self.giro(), [])

    def test_senza_testo_si_scarta(self):
        self.voce(testo="")
        self.assertIn("scartato", self.giro()[0])

    def test_spezzatore_due_tentativi_poi_scartato(self):
        self.voce(ordine="rilavora-pr-9")
        self.assertIn("non riuscito", self.giro()[0])
        self.assertIn("non riuscito", self.giro()[0])
        self.assertIn("scartato", self.giro()[0])

    def test_spezzatore_riuscito(self):
        self.voce(ordine="rilavora-pr-9")
        with mock.patch.object(pa, "spezza_ordine", return_value="spezzato in 2 ordini"):
            self.assertIn("spezzatore", self.giro()[0])
        self.assertEqual(self.giro(), [])

    def test_rimetti_piccolo_intero(self):
        (self.runs / S).mkdir(parents=True)
        self.voce(tipo=pa.RIMESSA)
        self.assertIn("rifatto intero", ad.rimetti(self.cwd)(self.ordini, "ordine-a", []))

    def test_rimetti_gli_altri_si_spezzano(self):
        with mock.patch.object(pa, "spezza_ordine", return_value="spezzato in 3 ordini") as finta:
            self.assertEqual(ad.rimetti(self.cwd)(self.ordini, "x", []), "spezzato in 3 ordini")
        finta.assert_called_once()


if __name__ == "__main__":
    unittest.main()
