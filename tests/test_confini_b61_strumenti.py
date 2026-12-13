"""Prove dei confini che nessuna prova guardava (B61, rilievi R2-4.13): ogni errore messo apposta deve far diventare rossa una prova."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import claude_al_lavoro as cal
from tools import controlli_pubblici as cp
from tools import copertura_js as cj

ALBERO = "a" * 40


def _git(cartella, *argomenti):
    return subprocess.run(["git", "-C", str(cartella), "-c", "user.email=a@b", "-c", "user.name=a", *argomenti],
                          capture_output=True, text=True, check=True).stdout


class CoperturaJsTolleranza(unittest.TestCase):
    def test_mezzo_punto_sotto_la_base_si_vede(self):
        copertura = {"templates/office/a.js": {n: (1 if n <= 179 else 0) for n in range(1, 201)}}  # 89,5%
        self.assertEqual(cj.sotto_la_base(copertura, {"templates/office/a.js": 90.0}, ["templates/office/a.js"]),
                         ["templates/office/a.js: copertura 89.5% sotto la base 90.0%"])

    def test_uguale_alla_base_passa(self):
        copertura = {"templates/office/a.js": {1: 1, 2: 0}}
        self.assertEqual(cj.sotto_la_base(copertura, {"templates/office/a.js": 50.0}, ["templates/office/a.js"]), [])


class VotoDiSonar(unittest.TestCase):
    def esame(self, voto):
        def esegui(comando, **kwargs):
            return subprocess.CompletedProcess(comando, 0, f"candidata: {'b' * 40}\npr: 7\nCI della copia VERDE\n", "")
        with mock.patch.object(cp.copia, "SCRIPT", Path(__file__)):
            return cp.esame(ALBERO, "casa/X", esegui, gate=lambda numero, commit: voto)

    def test_ogni_voto_diverso_da_ok_e_rosso(self):
        for voto in ("WARN", "NONE", "ERROR"):
            with self.subTest(voto=voto):
                esito = self.esame(voto)
                self.assertEqual(esito.stato, cp.ROSSO)
                self.assertIn(voto, esito.motivo)

    def test_ok_e_verde(self):
        self.assertEqual(self.esame("OK").stato, cp.VERDE)


class CodaDellaPubblicazione(unittest.TestCase):
    def test_modifiche_non_salvate_bastano_per_essere_in_coda(self):
        with tempfile.TemporaryDirectory() as t:
            o = Path(t) / "o"
            _git(t, "init", "-q", "-b", "main", "o")
            _git(o, "commit", "-q", "--allow-empty", "-m", "x")
            _git(o, "update-ref", "refs/remotes/origin/main", "HEAD")
            wt = o / "work" / "tema"
            _git(o, "worktree", "add", "-q", "-b", "ai/tema", str(wt))
            self.assertEqual(cal.publishing(o)["coda"], [])  # nessun commit in più e nessuna modifica: non c'è niente da pubblicare
            (wt / "nuovo.txt").write_text("a mano", encoding="utf-8")
            coda = cal.publishing(o)["coda"]
            self.assertEqual([(c["tema"], c["commit"], c["modifiche"]) for c in coda], [("tema", 0, 1)])


if __name__ == "__main__":
    unittest.main()
