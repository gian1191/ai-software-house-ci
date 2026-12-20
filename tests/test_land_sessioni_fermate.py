"""G50: `session_sync.sh land` è solo della casa. Una sessione di Claude non pubblica mai con land.

Il land si ferma, prima di ogni altro controllo, quando lo lancia una sessione di Claude (si riconosce dalle variabili
che Claude Code mette nell'ambiente) o quando il ramo è quello di una sessione (`ai/<Lnn>-…`), con la frase
«le sessioni consegnano con una richiesta verso sviluppo». Il land della casa (ambiente senza Claude, ramo della
casa) passa questo controllo e va avanti come prima.

Casa finta in una cartella temporanea: git vero, lo script vero, nessun worktree. Se il controllo manca, il land
va avanti e si ferma più tardi con un altro motivo («manca il worktree», «tema non valido»): la prova diventa rossa.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.ambiente_della_casa import senza_claude

REPO = Path(__file__).resolve().parent.parent
FRASE = "le sessioni consegnano con una richiesta verso sviluppo"


class LandSessioniFermate(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="g50-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "root"
        (self.root / "tools").mkdir(parents=True)
        (self.root / "runs").mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.root)], check=True)
        shutil.copy(REPO / "tools" / "session_sync.sh", self.root / "tools" / "session_sync.sh")
        self.casa = self.tmp / "casa"  # cartella di casa finta: niente avvisi veri
        self.casa.mkdir()

    def land(self, tema, **altre):
        env = {**senza_claude(), "HOME": str(self.casa), "RAMO_BASE": "main", **altre}
        return subprocess.run(["bash", str(self.root / "tools" / "session_sync.sh"), "land", tema],
                              capture_output=True, text=True, cwd=str(self.root), env=env, timeout=60)

    def registro(self) -> str:
        percorso = self.root / "runs" / "land-esiti.log"
        return percorso.read_text(encoding="utf-8") if percorso.exists() else ""

    def fermato(self, esito, motivo, tema):
        self.assertEqual(esito.returncode, 1, esito.stdout + esito.stderr)
        self.assertIn(FRASE, esito.stderr)
        self.assertIn(motivo, esito.stderr)
        self.assertNotIn("manca il worktree", esito.stderr, "si ferma prima di ogni altro controllo")
        self.assertNotIn("tema non valido", esito.stderr, "si ferma prima di ogni altro controllo")
        self.assertIn(f"land {tema}: NON pubblicato: {FRASE}", self.registro())

    def test_sessione_di_claude_fermata(self):
        self.fermato(self.land("pr-207", CLAUDECODE="1"), "lanciato da una sessione di Claude", "pr-207")

    def test_sessione_riconosciuta_anche_dall_altra_variabile(self):
        self.fermato(self.land("pr-207", CLAUDE_CODE_ENTRYPOINT="cli"), "lanciato da una sessione di Claude",
                     "pr-207")

    def test_ramo_di_una_sessione_fermato_anche_senza_claude(self):
        self.fermato(self.land("l275-lavoro"), "il ramo ai/l275-lavoro è di una sessione", "l275-lavoro")

    def test_ramo_di_una_sessione_con_la_lettera_maiuscola(self):
        self.fermato(self.land("L12-foglietti"), "il ramo ai/L12-foglietti è di una sessione", "L12-foglietti")

    def test_fermata_prima_anche_del_controllo_del_nome(self):
        """Anche con un nome non valido la prima risposta è quella delle sessioni."""
        self.fermato(self.land("../fuori", CLAUDECODE="1"), "lanciato da una sessione di Claude", "../fuori")

    def test_land_della_casa_passa_questo_controllo(self):
        """Ambiente senza Claude e ramo della casa: va avanti e si ferma solo più tardi, qui sul worktree che manca."""
        for tema in ("pr-207", "lavoro-l275", "l-senza-numero"):
            with self.subTest(tema=tema):
                esito = self.land(tema)
                self.assertNotIn(FRASE, esito.stderr)
                self.assertIn("manca il worktree", esito.stderr)

    def test_variabili_vuote_non_contano(self):
        esito = self.land("pr-207", CLAUDECODE="", CLAUDE_CODE_ENTRYPOINT="")
        self.assertNotIn(FRASE, esito.stderr)
        self.assertIn("manca il worktree", esito.stderr)


if __name__ == "__main__":
    unittest.main()
