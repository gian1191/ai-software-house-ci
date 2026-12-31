"""Se allinea-tutto.sh dice «casa ancora al lavoro», unioni_automatiche.sh riprova dopo e non scrive STOP-UNIONI.txt."""

import os
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "unioni_automatiche.sh"


def _prepara(home: Path, riga_stato: str) -> Path:
    d = home / "Ai-Software-House" / "runs" / "cotti-ordini"
    d.mkdir(parents=True)
    (d / "stato-land.sh").write_text("#!/bin/bash\necho x\necho LIBERO:x\n")
    (d / "allinea-tutto.sh").write_text(
        f'#!/bin/bash\necho "$(date) {riga_stato}" >> "{d}/allinea-tutto-stato.txt"\nexit 1\n'
    )
    bindir = home / "bin"
    bindir.mkdir()
    for nome, corpo in {
        "gh": 'case "$*" in *"pr list"*) echo 3;; esac\nexit 0\n',
        "pgrep": "exit 1\n",
        "osascript": "exit 0\n",
    }.items():
        f = bindir / nome
        f.write_text("#!/bin/bash\n" + corpo)
        f.chmod(0o755)
    return d


class UnioniCasaAlLavoroTest(unittest.TestCase):
    def _lancia(self, riga_stato: str):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        d = _prepara(home, riga_stato)
        # la casa è quella in cui sta lo script: si lancia la copia, mai quello del progetto vero
        copia = d.parent.parent / "tools" / SCRIPT.name
        copia.parent.mkdir()
        shutil.copy(SCRIPT, copia)
        env = dict(
            os.environ,
            HOME=str(home),
            PATH=f"{home / 'bin'}:{os.environ['PATH']}",
            UNIONI_PREFISSO="",  # niente homebrew davanti: qui deve valere il gh finto
            UNIONI_LOCK=str(home / "unioni.lock"),  # mai il lock vero: durante un land c'è sempre un'unione in corso
        )
        env.pop("BASH_ENV", None)
        # evita i passi dopo allinea-tutto (python, rami locali): basta il lancio fino al punto che ci interessa
        r = subprocess.run(["bash", str(copia)], env=env, capture_output=True, text=True, timeout=60)
        return r, d

    def test_casa_al_lavoro_riprova_senza_stop(self):
        r, d = self._lancia("FERMO: PR 211 o la casa ancora al lavoro")
        self.assertEqual(r.returncode, 0)
        self.assertFalse((d / "STOP-UNIONI.txt").exists())
        self.assertIn("riprovo dopo", (d / "unioni-automatiche.log").read_text())

    def test_non_dipende_dal_lock_vero(self):
        # un lock «vero» già preso (percorso predefinito) non deve cambiare l'esito del test
        vero = Path(tempfile.mkdtemp()) / "vero.lock"
        vero.mkdir()
        self.addCleanup(shutil.rmtree, vero.parent, True)
        with unittest.mock.patch.dict(os.environ, {"UNIONI_LOCK_VERO": str(vero)}):
            r, d = self._lancia("FERMO: PR 211 o la casa ancora al lavoro")
        self.assertEqual(r.returncode, 0)
        self.assertIn("riprovo dopo", (d / "unioni-automatiche.log").read_text())

    def test_altro_fermo_resta_errore(self):
        r, d = self._lancia("FERMO: land non riuscito")
        self.assertEqual(r.returncode, 1)
        self.assertTrue((d / "STOP-UNIONI.txt").exists())


if __name__ == "__main__":
    unittest.main()
