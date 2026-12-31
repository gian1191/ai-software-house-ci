"""S19c: la riga «In attesa» della coda va nel canale degli errori, e la promozione la legge lì.

Le due parti si tengono insieme: se `load_guard` cambia canale e `promozione_passi` no, l'attesa resta muta.

S19d: dove il Mac vieta di mettere un lavoro in secondo piano, il lavoro parte lo stesso e l'avviso va nello stesso canale.
"""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tools import load_guard, promozione_passi as pp

RADICE = Path(__file__).resolve().parents[1]
FINTO = ["echo", "uscita-del-lavoro"]
AVVISO = "non permette di mettere il lavoro in secondo piano"

# load_guard.main vero, come se il computer fosse un Mac con un altro `taskpolicy`. La casa lo chiama con il percorso
# intero, quindi quello finto si mette lì e non nel PATH.
COME_SUL_MAC = """
import sys
from tools import load_guard
sys.platform = "darwin"
load_guard.TASKPOLICY = sys.argv[1]
sys.exit(load_guard.main(sys.argv[2:]))
"""
# I due `taskpolicy` finti scrivono ogni chiamata nel file `chiamate`, accanto a loro.
RIFIUTA = """#!/bin/sh
echo "$@" >> "$(dirname "$0")/chiamate"
echo "taskpolicy: setpriority(): Operation not permitted" >&2
exit 1
"""
ACCETTA = """#!/bin/sh
echo "$@" >> "$(dirname "$0")/chiamate"
shift
exec "$@"
"""
LAVORO = """echo partito >> "$1"
echo uscita-del-lavoro
exit 7
"""


class UnaCodaPropria(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        patch = mock.patch.dict(os.environ, {"LOAD_GUARD_DIR": tmp.name, "LOAD_GUARD_OFF": "",
                                             "LOAD_GUARD_MAX_LOAD": "100000", "LOAD_GUARD_MIN_FREE": "0"})
        patch.start()
        self.addCleanup(patch.stop)


class RigaAttesa(UnaCodaPropria):
    def occupa(self):
        """Tiene l'unico posto delle suite; chi arriva dopo resta in coda finché non si chiama `libera`."""
        posto = load_guard._try_take("suite")
        self.assertIsNotNone(posto)
        riserva = threading.Timer(30, posto.release)  # se la riga non arriva la prova è rossa, non appesa
        riserva.start()
        self.addCleanup(riserva.cancel)
        self.addCleanup(posto.release)
        return posto.release

    def test_la_coda_usata_a_mano_non_sporca_l_uscita_del_lavoro(self):
        libera = self.occupa()
        comando = [sys.executable, "-m", "tools.load_guard", "run", "suite", "--", *FINTO]
        with subprocess.Popen(comando, cwd=RADICE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as coda:
            riga = coda.stderr.readline()
            libera()
            uscita, _ = coda.communicate(timeout=60)
        self.assertIn("In attesa", riga)
        self.assertEqual(uscita, "uscita-del-lavoro\n")

    def test_la_promozione_mostra_ancora_l_attesa_della_coda_vera(self):
        libera = self.occupa()
        schermo = io.StringIO()

        def scrivi(testo):
            schermo.write(testo + "\n")
            if "In attesa" in testo:
                libera()

        comando = [sys.executable, "-m", "tools.load_guard", "run", "suite", "--", *FINTO]
        with mock.patch.object(pp, "scrivi", scrivi), contextlib.redirect_stdout(schermo):
            esito = pp.lancia_prove(comando, str(RADICE), timeout=60, battito=1)
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("⏳ In attesa", schermo.getvalue())
        self.assertNotIn("In attesa", esito.stdout)


class SecondoPianoVietato(UnaCodaPropria):
    def taskpolicy(self, testo: str) -> str:
        finto = self.tmp / "taskpolicy"
        finto.write_text(testo, encoding="utf-8")
        finto.chmod(0o755)
        return str(finto)

    def lancia(self, testo: str, *parole: str, tipo: str = "suite") -> "tuple[subprocess.CompletedProcess, list[str]]":
        """Un lavoro vero dalla fila; restituisce com'è finito e le chiamate arrivate al `taskpolicy` finto."""
        lavoro = self.tmp / "lavoro.sh"
        lavoro.write_text(LAVORO, encoding="utf-8")
        self.comando = f"{shutil.which('sh')} {lavoro} {self.tmp / 'partenze'}"
        esito = subprocess.run([sys.executable, "-c", COME_SUL_MAC, self.taskpolicy(testo), "run", tipo, *parole, "--",
                                *self.comando.split(" ")], cwd=RADICE, capture_output=True, text=True, timeout=60)
        chiamate = self.tmp / "chiamate"
        return esito, chiamate.read_text(encoding="utf-8").splitlines() if chiamate.exists() else []

    def finito_una_volta_sola(self, esito):
        self.assertEqual(esito.returncode, 7, esito.stderr)
        self.assertEqual(esito.stdout, "uscita-del-lavoro\n")
        self.assertEqual((self.tmp / "partenze").read_text(encoding="utf-8"), "partito\n")

    def test_se_e_vietato_il_lavoro_parte_lo_stesso_e_lo_dice_negli_errori(self):
        esito, chiamate = self.lancia(RIFIUTA)
        self.finito_una_volta_sola(esito)
        self.assertEqual(esito.stderr.count(AVVISO), 1, esito.stderr)
        self.assertEqual(chiamate, ["-b /usr/bin/true"])  # il lavoro non è mai passato da chi rifiuta

    def test_se_e_permesso_il_comando_e_quello_di_sempre_e_non_dice_niente(self):
        esito, chiamate = self.lancia(ACCETTA)
        self.finito_una_volta_sola(esito)
        self.assertNotIn(AVVISO, esito.stderr)
        self.assertEqual(chiamate, ["-b /usr/bin/true", f"-b nice -n 10 {self.comando}"])

    def test_in_primo_piano_resta_solo_la_priorita_di_nice(self):
        """C114: le prove della pubblicazione non chiedono mai il secondo piano, il resto della fila è uguale."""
        esito, chiamate = self.lancia(ACCETTA, load_guard.PRIMO_PIANO)
        self.finito_una_volta_sola(esito)
        self.assertEqual(chiamate, [])
        with mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "0"}):
            self.assertEqual(load_guard.niced_argv(["ls"], "suite", primo_piano=True), ["nice", "-n", "10", "ls"])

    def test_gli_altri_lavori_pesanti_restano_in_secondo_piano_anche_se_lo_chiedono(self):
        esito, chiamate = self.lancia(ACCETTA, load_guard.PRIMO_PIANO, tipo="pesante")
        self.finito_una_volta_sola(esito)
        self.assertEqual(chiamate, ["-b /usr/bin/true", f"-b nice -n 15 {self.comando}"])

    def argv(self, programma: str) -> "tuple[list[list[str]], str]":
        """Due comandi preparati di fila, come sul Mac, e quello che si legge nel canale degli errori."""
        errori = io.StringIO()
        with mock.patch.object(load_guard.sys, "platform", "darwin"), \
                mock.patch.object(load_guard, "TASKPOLICY", programma), contextlib.redirect_stderr(errori):
            return [load_guard.niced_argv(["ls"], "suite") for _ in range(2)], errori.getvalue()

    def test_l_avviso_si_dice_una_volta_sola_e_resta_la_priorita_di_nice(self):
        comandi, errori = self.argv(self.taskpolicy(RIFIUTA))
        self.assertEqual(comandi, [["nice", "-n", "10", "ls"]] * 2)
        self.assertEqual(errori.count(AVVISO), 1)

    def test_se_la_domanda_non_ha_risposta_il_lavoro_parte_senza(self):
        programma = self.taskpolicy(RIFIUTA)
        with mock.patch.object(load_guard.subprocess, "run", side_effect=subprocess.TimeoutExpired("taskpolicy", 10)):
            comandi, errori = self.argv(programma)
        self.assertEqual(comandi[0], ["nice", "-n", "10", "ls"])
        self.assertIn(AVVISO, errori)


if __name__ == "__main__":
    unittest.main()
