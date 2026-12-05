import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import sviluppo_rosso as s

ROSSO = {"databaseId": 5, "headSha": "abcdef1234", "status": "completed", "conclusion": "failure"}


def finto(giri):
    def esegui(comando):
        if comando[1:3] == ["run", "list"]:
            uscita = json.dumps(giri)
        elif comando[1] == "pr":
            uscita = '[{"number": 9}]'
        else:
            uscita = "Quality Gate FAILED"
        return SimpleNamespace(returncode=0, stdout=uscita)
    return esegui


def sonar(richiesta, timeout):
    dati = {"issues": [{"rule": "S1", "component": "p:modulo", "line": 3, "message": "guaio"}]}
    return io.BytesIO(json.dumps(dati).encode())


class SviluppoRossoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        spento = mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": "0"})  # non dipende da runs/ del Mac
        spento.start()
        self.addCleanup(spento.stop)
        self.radice = Path(tmp.name).resolve()
        qui = contextlib.chdir(self.radice)
        qui.__enter__()
        self.addCleanup(qui.__exit__, None, None, None)
        self.cartella = s.cartella_ordini(self.radice / "runs")
        self.cartella.mkdir(parents=True)
        self.fila = self.cartella / "fila.txt"
        self.fila.write_text("altro.txt\n", encoding="utf-8")
        (self.radice / ".env").write_text('SONAR_TOKEN="x"\n', encoding="utf-8")

    def test_rosso_va_in_testa_una_volta_sola(self):
        self.assertEqual(len(s.passo(self.radice, finto([ROSSO]), sonar)), 1)
        self.assertEqual(self.fila.read_text(encoding="utf-8"), "rilavora-sviluppo-abcdef12.txt\naltro.txt\n")
        ordine = (self.cartella / "rilavora-sviluppo-abcdef12.txt").read_text(encoding="utf-8")
        self.assertIn("S1 in modulo riga 3: guaio", ordine)
        self.assertIn("Quality Gate FAILED", ordine)
        self.assertEqual(s.passo(self.radice, finto([ROSSO]), sonar), [])
        nuovo = dict(ROSSO, headSha="99999999ff")
        self.assertEqual(s.passo(self.radice, finto([nuovo]), sonar), [])

    def test_copia_pubblica_accesa_nessun_ordine(self):
        chiamate = []

        def esegui(comando):
            chiamate.append(comando)
            return finto([ROSSO])(comando)
        with mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": "1"}):
            self.assertEqual(s.passo(self.radice, esegui, sonar), [])
        self.assertEqual(chiamate, [])
        self.assertEqual(self.fila.read_text(encoding="utf-8"), "altro.txt\n")

    def test_copia_pubblica_spenta_come_prima(self):
        with mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": "0"}):
            self.assertEqual(s.giro_rosso(finto([ROSSO])), ROSSO)
            self.assertEqual(len(s.passo(self.radice, finto([ROSSO]), sonar)), 1)

    def test_verde_o_in_corso_non_fa_niente(self):
        in_corso = dict(ROSSO, status="in_progress", conclusion="")
        verde = dict(ROSSO, conclusion="success")
        for giri in ([], [verde, ROSSO], [in_corso, ROSSO]):
            self.assertEqual(s.passo(self.radice, finto(giri), sonar), [])
        self.assertEqual(self.fila.read_text(encoding="utf-8"), "altro.txt\n")

    def test_cartella_fuori_da_quella_di_lavoro(self):
        with tempfile.TemporaryDirectory() as fuori:
            self.assertEqual(s.passo(Path(fuori), finto([ROSSO]), sonar), [])

    def test_annullato_si_salta(self):
        annullato = dict(ROSSO, conclusion="cancelled")
        self.assertEqual(s.giro_rosso(finto([annullato, ROSSO])), ROSSO)

    def test_correzione_finita_lascia_posto_alla_successiva(self):
        fila = "rilavora-sviluppo-11111111.txt\n"
        stato = ["rilavora-sviluppo-11111111: avviato 2026-01-01 10:00:00"]
        self.assertTrue(s.gia_in_carico("22222222", fila, stato))
        stato.append("rilavora-sviluppo-11111111: finito 2026-01-01 11:00:00 ✅ approvato")
        self.assertFalse(s.gia_in_carico("22222222", fila, stato))

    def test_risposte_illeggibili_e_senza_fila(self):
        self.assertEqual(s._elenco("non json"), [])
        with mock.patch.dict("os.environ", {"SONAR_TOKEN": "y"}):
            self.assertEqual(s.leggi_token(self.radice), "y")
        with mock.patch.dict("os.environ", {"SONAR_TOKEN": ""}):
            self.assertEqual(s.leggi_token(self.radice / "manca"), "")
            (self.radice / ".env").write_text("ALTRO=1\n", encoding="utf-8")
            self.assertEqual(s.leggi_token(self.radice), "")
        self.fila.unlink()
        self.assertEqual(s.passo(self.radice, finto([ROSSO]), sonar), [])

    def test_sonar_muto(self):
        def guasto(richiesta, timeout):
            raise OSError("rete")
        self.assertEqual(s.segnalazioni(9, "x", guasto), [])


if __name__ == "__main__":
    unittest.main()
