"""ramo_base.file_interruttore chiede a git dalla cartella giusta.

Nato dall'avviso della notte del 17/12/2026 (runs/mutazioni-critici.json): cambiando «cartella or ...» in
«cartella and ...» nessuna prova se ne accorgeva. Qui si guarda da dove parte git, con e senza cartella.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import ramo_base

_GIT_ALTROVE = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


def _risposta(stdout: str = "/repo/.git\n") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=["git"], returncode=0, stdout=stdout, stderr="")


class CartellaDiGitTest(unittest.TestCase):
    def _cwd_usata(self, *argomenti) -> object:
        with mock.patch.object(ramo_base.subprocess, "run", return_value=_risposta()) as finto:
            ramo_base.file_interruttore(*argomenti)
        return finto.call_args.kwargs["cwd"]

    def test_con_la_cartella_git_parte_da_quella(self):
        self.assertEqual(self._cwd_usata("/una/cartella"), "/una/cartella")

    def test_senza_cartella_git_parte_dalla_casa_del_modulo(self):
        self.assertEqual(self._cwd_usata(), Path(ramo_base.__file__).resolve().parent)
        self.assertEqual(self._cwd_usata(None), Path(ramo_base.__file__).resolve().parent)

    def test_con_un_vero_git_trova_il_foglio_della_cartella_data(self):
        # niente GIT_DIR & co. ereditati (per esempio se le prove girano dentro un gancio di git)
        pulito = {k: v for k, v in os.environ.items() if k not in _GIT_ALTROVE}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, pulito, clear=True):
            casa = Path(tmp).resolve() / "casa"
            casa.mkdir()
            env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
            subprocess.run(["git", "init", "-q", str(casa)], check=True, capture_output=True, env=env)
            trovato = ramo_base.file_interruttore(str(casa))
            self.assertIsNotNone(trovato)
            self.assertEqual(Path(trovato).resolve(), casa / "runs" / "ramo-base.txt")


if __name__ == "__main__":
    unittest.main()
