"""Casi di attesa e di errore di archivio, rami su GitHub e rotta /api/archivio."""
import contextlib
import io
import json
import runpy
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.test_archivio_destino import Base
from tools import archivio_destino_lavoro as lavoro
from tools import pulizia_rami_remoti as remoti
from tools import pulizia_sessioni_archivia as pa
from tools import visual_office


def risposta(codice=0, uscita=""):
    return lambda cmd, **_kw: subprocess.CompletedProcess(cmd, codice, uscita, "")


class GiroAttesaTest(Base):
    def test_con_una_rilavorazione_in_corso_si_aspetta(self):
        (self.ordini / "fila.txt").write_text("rilavora-arch-altra.txt\n", encoding="utf-8")
        self.voce()
        self.assertEqual(self.giro(), [])

    def test_ordine_in_fila_si_aspetta(self):
        (self.ordini / "fila.txt").write_text("ordine-a.txt\n", encoding="utf-8")
        self.voce()
        self.assertEqual(self.giro(), [])

    def test_al_massimo_due_spezzature_per_giro(self):
        for numero in (1, 2, 3):
            self.voce(ordine=f"rilavora-pr-{numero}", sessione=f"Casa-2026120{numero}-101010")
        with mock.patch.object(pa, "spezza_ordine", return_value="spezzato in 2 ordini") as finta:
            self.assertEqual(len(self.giro()), 2)
        self.assertEqual(finta.call_count, 2)


class GiaFattoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = Path(tmp.name).resolve()

    def fatto(self, ordine, stato=()):
        voce = {"sessione": "s", "ordine": ordine}
        return lavoro.gia_fatto(self.cwd, voce, list(stato), risposta(1))

    def test_indice_non_leggibile(self):
        patch = self.cwd / "p.patch"
        patch.write_text("x", encoding="utf-8")
        self.assertFalse(lavoro.gia_dentro(self.cwd, patch, risposta(1)))

    def test_modifiche_gia_nel_codice(self):
        with mock.patch.object(lavoro, "gia_dentro", return_value=True):
            self.assertIn("modifiche", self.fatto("ordine-a"))

    def test_senza_ordine_non_si_sa(self):
        self.assertEqual(self.fatto(""), "")

    def test_ordine_approvato(self):
        self.assertIn("approvato", self.fatto("ordine-a", ["ordine-a: finito ✅ approvato"]))

    def test_ordine_spezzato(self):
        self.assertIn("spezzato", self.fatto("ordine-a", ["ordine-a: spezzato in 2"]))

    def test_ordine_pubblicato(self):
        with mock.patch.object(pa, "ordine_pubblicato", return_value=True):
            self.assertIn("già nel codice", self.fatto("ordine-a"))


class RamiErroriTest(unittest.TestCase):
    cwd = Path(".")

    def test_git_non_risponde(self):
        self.assertIsNone(remoti._sul_remoto(risposta(1), self.cwd, "refs/heads/x"))
        self.assertIsNone(remoti.rami_remoti(self.cwd, risposta(1)))

    def test_gh_risponde_male(self):
        self.assertIsNone(remoti.rami_di_pr_aperte(self.cwd, risposta(0, "non json")))

    def test_tag_che_non_si_salva(self):
        self.assertEqual(remoti._salva_tag(risposta(0), self.cwd, "archivio/x", "abc"), "")
        self.assertIn("salvare il tag", remoti.togli(risposta(0), self.cwd, "archivio/x", "abc", "m"))

    def test_tag_occupati_da_altri_lavori(self):
        with mock.patch.object(remoti, "_sul_remoto", return_value="altro"):
            self.assertEqual(remoti._salva_tag(risposta(0), self.cwd, "archivio/x", "abc"), "")

    def test_ramo_cambiato(self):
        with mock.patch.object(remoti, "_salva_tag", return_value="archivio/x"), \
                mock.patch.object(remoti, "_sul_remoto", return_value="nuovo"):
            self.assertIn("cambiato", remoti.togli(risposta(0), self.cwd, "archivio/x", "abc", "m"))

    def test_cancellazione_non_riuscita(self):
        with mock.patch.object(remoti, "_salva_tag", return_value="archivio/x"), \
                mock.patch.object(remoti, "_sul_remoto", return_value="abc"):
            self.assertIn("Non ho potuto", remoti.togli(risposta(1), self.cwd, "archivio/x", "abc", "m"))

    def test_lanciato_da_solo_mostra_soltanto(self):
        uscita = io.StringIO()
        with mock.patch.object(subprocess, "run", risposta(1)), contextlib.redirect_stdout(uscita):
            runpy.run_path(remoti.__file__, run_name="__main__")
        self.assertIn("non tolgo niente", uscita.getvalue())


class RottaArchivioTest(unittest.TestCase):
    def test_elenco_vuoto(self):
        with tempfile.TemporaryDirectory() as tmp:
            office = SimpleNamespace(runs_dir=Path(tmp))
            server = visual_office.ThreadingHTTPServer(
                ("127.0.0.1", 0), visual_office.make_handler(office, Path("templates")))
            filo = threading.Thread(target=server.serve_forever, daemon=True)
            filo.start()
            try:
                indirizzo = f"http://127.0.0.1:{server.server_address[1]}/api/archivio"
                with urllib.request.urlopen(indirizzo, timeout=5) as resp:
                    self.assertEqual(json.loads(resp.read()), [])
            finally:
                server.shutdown()
                server.server_close()
                filo.join(timeout=1)


if __name__ == "__main__":
    unittest.main()
