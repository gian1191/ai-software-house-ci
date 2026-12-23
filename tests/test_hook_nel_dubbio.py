"""Ordine B31: un guardiano che protegge qualcosa di importante, se cade, ferma il comando invece di lasciarlo passare.

`comune.esegui(da_evento, nel_dubbio=...)`: con "passa" (il valore di partenza) un errore dà uscita 0 come prima;
con "blocca" un errore o un evento illeggibile danno uscita 2 e una frase con il nome del guardiano e il tipo di
errore, mai il contenuto dell'evento. I guardiani che proteggono usano "blocca" e si provano come processi.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import warnings
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hook_come_processo import RADICE, lancia  # noqa: E402

sys.path.insert(0, str(RADICE / "tools" / "hooks"))
import comune  # noqa: E402

GUARDIANI_CHE_PROTEGGONO = ("revisione_land.py", "main_protetto.py", "revisione_protetta.py",
                            "comandi_distruttivi_hook.py", "cartella_condivisa.py")

# Con un altro filo acceso (le prove lanciate tutte insieme) Python 3.12+ avvisa che `os.fork` è rischioso: non è il
# guardiano che scrive. Si spegne solo quell'avviso: qualunque altra lettera su stderr resta e fa rossa la prova.
AVVISO_FORK = r".*multi-threaded, use of fork\(\)"


def esegui(da_evento, testo, **opzioni):
    """(uscita, stdout, stderr) di `comune.esegui` con `testo` come evento."""
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(sys, "stdin", io.StringIO(testo)), mock.patch.object(sys, "stdout", out), \
            mock.patch.object(sys, "stderr", err), mock.patch.object(sys, "argv", ["tools/hooks/finto.py"]):
        with warnings.catch_warnings(), self_raises_exit() as uscita:
            warnings.filterwarnings("ignore", message=AVVISO_FORK, category=DeprecationWarning)
            comune.esegui(da_evento, **opzioni)
    return uscita.code, out.getvalue(), err.getvalue()


class self_raises_exit:  # noqa: N801 - piccolo aiuto per leggere il codice di uscita
    code = None

    def __enter__(self):
        return self

    def __exit__(self, tipo, valore, traccia):
        if tipo is SystemExit:
            self.code = valore.code
            return True
        return False


def cade(evento):
    if evento.get("tool_name") != "Bash":
        return None  # un altro strumento: il guardiano non deve decidere niente
    raise KeyError("segreto-dell-evento")


EVENTO_BASH = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                          "tool_input": {"command": "segreto-dell-evento"}})
EVENTO_ALTRO = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {}})


class NelDubbio(unittest.TestCase):
    def test_passa_come_oggi(self):
        self.assertEqual(esegui(cade, EVENTO_BASH)[0], 0)
        self.assertEqual(esegui(cade, EVENTO_BASH, nel_dubbio="passa")[0], 0)
        self.assertEqual(esegui(cade, "non è json", nel_dubbio="passa")[0], 0)

    def test_blocca_dice_fermo_con_nome_e_tipo(self):
        uscita, out, err = esegui(cade, EVENTO_BASH, nel_dubbio="blocca")
        self.assertEqual(uscita, 2)
        self.assertEqual(out, "")
        self.assertIn("Il guardiano finto non è riuscito a controllare (KeyError): per sicurezza fermo. "
                      "Riprova, e se continua dillo a Titolare", err)
        self.assertNotIn("segreto-dell-evento", err)

    def test_blocca_evento_illeggibile(self):
        for testo in ("non è json", "[1, 2]", ""):
            with self.subTest(testo=testo):
                uscita, _, err = esegui(cade, testo, nel_dubbio="blocca")
                self.assertEqual(uscita, 2)
                self.assertIn("per sicurezza fermo", err)

    def test_altro_strumento_passa_sempre(self):
        for modo in ("passa", "blocca"):
            with self.subTest(modo=modo):
                self.assertEqual(esegui(cade, EVENTO_ALTRO, nel_dubbio=modo), (0, "", ""))

    def test_risposta_normale_non_cambia(self):
        self.assertEqual(esegui(lambda e: ("blocca", "no"), EVENTO_BASH, nel_dubbio="blocca"), (2, "", "no\n"))
        self.assertEqual(esegui(lambda e: None, EVENTO_BASH, nel_dubbio="blocca"), (0, "", ""))

    def test_l_avviso_di_python_sul_fork_non_conta(self):
        basta = threading.Event()
        filo = threading.Thread(target=basta.wait)
        filo.start()
        self.addCleanup(filo.join)
        self.addCleanup(basta.set)
        with warnings.catch_warnings():
            warnings.simplefilter("always")  # acceso come quando gira sotto unittest, con qualunque lanciatore
            self.assertEqual(esegui(lambda e: None, EVENTO_BASH, nel_dubbio="blocca"), (0, "", ""))

    def test_valore_sconosciuto_rifiutato(self):
        with self.assertRaises(ValueError):
            comune.esegui(cade, nel_dubbio="forse")


class GuardianiComeProcesso(unittest.TestCase):
    def setUp(self):
        self._cartella = tempfile.TemporaryDirectory()
        self.cartella = os.path.realpath(self._cartella.name)
        self.addCleanup(self._cartella.cleanup)

    def _lancia(self, file, evento, ambiente=None):
        return lancia(sys.executable, file, evento, self.cartella, ambiente)

    def _fermo(self, file, uscita):
        self.assertEqual(uscita.returncode, 2, uscita.stderr)
        self.assertIn(f"Il guardiano {file[:-3]} non è riuscito a controllare", uscita.stderr)

    def test_usano_blocca(self):
        for file in GUARDIANI_CHE_PROTEGGONO:
            with self.subTest(file=file):
                testo = (RADICE / "tools" / "hooks" / file).read_text(encoding="utf-8")
                self.assertIn('comune.esegui(da_evento, nel_dubbio="blocca")', testo)

    def test_evento_illeggibile_ferma_ogni_guardiano_che_protegge(self):
        for file in GUARDIANI_CHE_PROTEGGONO:
            with self.subTest(file=file):
                uscita = subprocess.run([sys.executable, str(RADICE / "tools" / "hooks" / file)],
                                        input="{non json", cwd=self.cartella, capture_output=True, text=True,
                                        timeout=60, check=False, env={"PATH": "/usr/bin:/bin", "HOME": self.cartella})
                self._fermo(file, uscita)

    def test_main_protetto_cartella_illeggibile(self):
        evento = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": 123,
                  "tool_input": {"command": "git push origin main"}}
        self._fermo("main_protetto.py", self._lancia("main_protetto.py", evento))

    def test_revisione_protetta_comando_illeggibile(self):
        evento = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": self.cartella,
                  "tool_input": {"command": {"non": "testo"}}}
        self._fermo("revisione_protetta.py", self._lancia("revisione_protetta.py", evento))

    def test_revisione_land_chiave_che_non_si_legge(self):
        chiave = os.path.join(self.cartella, "revisore.key")
        os.mkdir(chiave)  # è una cartella: non si legge
        evento = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": self.cartella,
                  "tool_input": {"command": "tools/session_sync.sh land tema-prova"}}
        uscita = self._lancia("revisione_land.py", evento, {"REVISORE_CHIAVE": chiave, "RAMO_BASE": "main"})
        self.assertEqual(uscita.returncode, 2, uscita.stderr)

    def test_altri_strumenti_passano(self):
        for file in GUARDIANI_CHE_PROTEGGONO:
            with self.subTest(file=file):
                evento = {"hook_event_name": "PreToolUse", "tool_name": "Glob", "cwd": self.cartella,
                          "tool_input": {"pattern": "*.py"}}
                uscita = self._lancia(file, evento)
                self.assertEqual(uscita.returncode, 0, uscita.stderr)


if __name__ == "__main__":
    unittest.main()
