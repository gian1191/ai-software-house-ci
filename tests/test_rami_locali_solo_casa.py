"""Ordine G63: il giro dei rami locali prende solo i lavori della casa, riconosciuti in positivo.

Git vero: una casa con origin e, in work/, un lavoro della casa (`pr-30`) e un lavoro di sessione con nomi
qualunque, anche uguali a quelli della casa. Il Revisore e `session_sync.sh` sono finti: approvano tutto e scrivono in
un registro chi li ha chiamati, così si vede subito se un lavoro che non doveva partire è arrivato fin lì.
"""
import io
import os
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tests import lavoro_della_casa
from tests.ambiente_della_casa import senza_claude
from tools import rami_locali

RADICE = Path(__file__).resolve().parent.parent
SCRIPT = "tools/rami_locali_pubblica.sh"
CASA = "pr-30"
PASSA = [f"revisore {CASA}", f"sync land {CASA}", f"sync finish {CASA}"]
REVISORE = """import os, sys
with open(os.environ["REGISTRO_PROVA"], "a", encoding="utf-8") as f:
    f.write("revisore " + sys.argv[-1] + "\\n")
"""


def _eseguibile(percorso: Path, testo: str) -> None:
    percorso.write_text(testo, encoding="utf-8")
    percorso.chmod(percorso.stat().st_mode | stat.S_IEXEC)


class SoloLavoriDellaCasa(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="g63-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.casa = self.dir / "casa"
        self.registro = self.dir / "registro.log"
        self.registro.write_text("", encoding="utf-8")
        self.env = {**senza_claude(), "GIT_AUTHOR_NAME": "prova", "GIT_AUTHOR_EMAIL": "p@p",
                    "GIT_COMMITTER_NAME": "prova", "GIT_COMMITTER_EMAIL": "p@p", "GIT_CONFIG_NOSYSTEM": "1",
                    "HOME": str(self.dir)}
        for nome in ("PYTHONPATH", "SONAR_CORREZIONE"):
            self.env.pop(nome, None)
        self._prepara_casa()

    def git(self, cartella: Path, *argomenti: str) -> str:
        r = subprocess.run(["git", *argomenti], cwd=str(cartella), env=self.env, capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, f"git {' '.join(argomenti)}: {r.stderr}")
        return r.stdout.strip()

    def salva(self, cartella: Path, file: str, messaggio: str) -> None:
        (cartella / file).write_text(f"{file}\n", encoding="utf-8")
        self.git(cartella, "add", "-A")
        self.git(cartella, "commit", "-q", "-m", messaggio)

    def _prepara_casa(self) -> None:
        origine = self.dir / "origine.git"
        self.git(self.dir, "init", "-q", "--bare", "-b", "main", str(origine))
        c = self.casa
        (c / "tools").mkdir(parents=True)
        self.git(c, "init", "-q", "-b", "main")
        self.git(c, "remote", "add", "origin", str(origine))
        for nome in ("rami_locali.py", "ramo_in_main.py", "ramo_base.py", "rami_locali_pubblica.sh"):
            shutil.copy(RADICE / "tools" / nome, c / "tools" / nome)
        (c / "tools" / "__init__.py").write_text("", encoding="utf-8")
        (c / "tools" / "revisore_cli.py").write_text(REVISORE, encoding="utf-8")
        _eseguibile(c / "tools" / "session_sync.sh", f'#!/bin/bash\necho "sync $*" >> "{self.registro}"\n')
        (c / ".gitignore").write_text("work/\nruns/\n.venv/\n__pycache__/\n", encoding="utf-8")
        self.salva(c, "leggimi.txt", "casa")
        self.git(c, "branch", "sviluppo")
        self.git(c, "push", "-q", "origin", "main", "sviluppo")
        lavoro_della_casa.prepara(self.git, c, 30, "casa.txt", "lavoro della casa\n")
        (c / "runs" / "cotti-ordini").mkdir(parents=True)
        (c / ".venv" / "bin").mkdir(parents=True)
        _eseguibile(c / ".venv" / "bin" / "python", f'#!/bin/bash\nexec "{sys.executable}" "$@"\n')
        finti = self.dir / "bin"
        finti.mkdir()
        _eseguibile(finti / "pgrep", "#!/bin/bash\nexit 1\n")  # la casa non sta lavorando
        self.env.update({"PATH": f"{finti}:{os.environ['PATH']}", "CASA_RADICE": str(c), "RAMO_BASE": "sviluppo",
                         "REGISTRO_PROVA": str(self.registro)})

    def cartella(self, tema: str) -> Path:
        percorso = self.casa / "work" / tema
        self.git(self.casa, "worktree", "add", "-q", "-b", f"ai/{tema}", str(percorso), "sviluppo")
        return percorso

    def lancia(self, **altre: str) -> tuple[str, str]:
        r = subprocess.run(["bash", str(self.casa / SCRIPT)], cwd=str(self.casa), env={**self.env, **altre},
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        stato = (self.casa / "runs" / "cotti-ordini" / "rami-stato.txt").read_text(encoding="utf-8")
        return self.registro.read_text(encoding="utf-8"), stato

    def solo_la_casa(self, tema: str) -> None:
        """`tema` non arriva né al Revisore né a land, resta solo una riga nel registro; il lavoro della casa passa."""
        chiamate, stato = self.lancia()
        self.assertEqual(chiamate.splitlines(), PASSA)
        self.assertIn(f"non sono lavori della casa, li lascio alle richieste: {tema}\n", stato)
        self.assertFalse((self.casa / "runs" / "cotti-ordini" / "rami-da-rivedere.txt").exists())

    def test_il_lavoro_della_casa_passa_come_prima(self):
        chiamate, stato = self.lancia()
        self.assertEqual(chiamate.splitlines(), PASSA)
        self.assertIn(f"{CASA}: pubblicato in main", stato)
        self.assertNotIn("li lascio alle richieste", stato)

    def test_il_lavoro_della_casa_passa_anche_se_sviluppo_e_andato_avanti(self):
        self.git(self.casa, "checkout", "-q", "sviluppo")
        self.salva(self.casa, "altro.txt", "sviluppo va avanti")
        self.git(self.casa, "push", "-q", "origin", "sviluppo")
        self.assertEqual(self.lancia()[0].splitlines(), PASSA)

    def test_sessione_con_un_nome_qualunque(self):
        self.salva(self.cartella("nome-qualunque"), "s.txt", "lavoro di una sessione")
        self.solo_la_casa("nome-qualunque")

    def test_sessione_con_il_nome_di_un_lavoro_della_casa(self):
        self.salva(self.cartella("pr-31"), "s.txt", "lavoro di una sessione")
        self.solo_la_casa("pr-31")

    def test_sessione_con_il_messaggio_della_casa_e_altro_contenuto(self):
        ramo = lavoro_della_casa.ramo_della_casa(self.git, self.casa, 32, "vero.txt", "vero\n", "sviluppo")
        self.salva(self.cartella("pr-32"), "s.txt", f"Unione PR 32 ({ramo})")
        self.solo_la_casa("pr-32")

    def test_messaggio_della_casa_ma_il_ramo_della_casa_non_esiste(self):
        self.salva(self.cartella("pr-33"), "s.txt", "Unione PR 33 (ai-house/mai-esistito)")
        self.solo_la_casa("pr-33")

    def test_sessione_che_aggiunge_un_salvataggio_al_lavoro_della_casa(self):
        cartella = lavoro_della_casa.prepara(self.git, self.casa, 34, "vero.txt", "vero\n")
        self.salva(cartella, "s.txt", "aggiunta di una sessione")
        self.solo_la_casa("pr-34")

    def test_sessione_che_mette_il_suo_salvataggio_sotto_quello_della_casa(self):
        """In cima c'è un salvataggio della casa vero, ma sotto c'è il lavoro di una sessione: non basta la cima."""
        ramo = lavoro_della_casa.ramo_della_casa(self.git, self.casa, 37, "vero.txt", "vero\n", "sviluppo")
        cartella = self.cartella("pr-37")
        self.salva(cartella, "s.txt", "lavoro di una sessione")
        lavoro_della_casa.unisci(self.git, cartella, 37, ramo)
        self.solo_la_casa("pr-37")

    def test_salvataggio_della_casa_fatto_da_un_ramo_di_sessione(self):
        """Tutto uguale alla casa (nome, numero, titolo, contenuto), ma il ramo portato dentro è ai/…, non ai-house/…"""
        lavoro = self.cartella("nome-qualunque")
        self.salva(lavoro, "s.txt", "lavoro di una sessione")
        self.git(lavoro, "push", "-q", "origin", "ai/nome-qualunque")
        lavoro_della_casa.unisci(self.git, self.cartella("pr-40"), 40, "ai/nome-qualunque")
        self.solo_la_casa("nome-qualunque pr-40")

    def test_un_salvataggio_senza_titolo_non_ferma_il_giro(self):
        """Il ramo strano resta fermo, ma il lavoro della casa parte lo stesso."""
        lavoro = self.cartella("senza-titolo")
        (lavoro / "s.txt").write_text("s\n", encoding="utf-8")
        self.git(lavoro, "add", "-A")
        self.git(lavoro, "commit", "-q", "--allow-empty-message", "-m", "")
        self.solo_la_casa("senza-titolo")

    def test_numero_del_messaggio_e_nome_del_ramo_devono_coincidere(self):
        ramo = lavoro_della_casa.ramo_della_casa(self.git, self.casa, 35, "vero.txt", "vero\n", "sviluppo")
        lavoro_della_casa.unisci(self.git, self.cartella("pr-36"), 35, ramo)
        self.solo_la_casa("pr-36")

    def test_se_land_direbbe_no_il_revisore_non_parte(self):
        """Lanciato da una sessione, o con Sonar peggiorato: land si fermerebbe, quindi non si chiama nessuno."""
        blocco = self.casa / "runs" / "sonar-blocco.txt"
        for nome, ambiente, sonar, frase in (
                ("sessione", {"CLAUDECODE": "1"}, False, "lanciato da una sessione di Claude"),
                ("altra variabile", {"CLAUDE_CODE_ENTRYPOINT": "cli"}, False, "lanciato da una sessione di Claude"),
                ("sonar", {}, True, "Sonar è peggiorato")):
            with self.subTest(nome):
                if sonar:
                    blocco.write_text("prova\n", encoding="utf-8")
                chiamate, stato = self.lancia(**ambiente)
                self.assertEqual(chiamate, "")
                self.assertIn(frase, stato.splitlines()[-1])

    def test_correzione_di_sonar_passa_come_fa_land(self):
        (self.casa / "runs" / "sonar-blocco.txt").write_text("prova\n", encoding="utf-8")
        self.assertEqual(self.lancia(SONAR_CORREZIONE="1")[0].splitlines(), PASSA)

    def test_elenco_dice_chi_e_della_casa(self):
        self.salva(self.cartella("nome-qualunque"), "s.txt", "lavoro di una sessione")
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            rami = rami_locali.elenco(self.casa)
        self.assertEqual({r["tema"]: r["casa"] for r in rami}, {CASA: True, "nome-qualunque": False})

    def test_due_salvataggi_non_sono_un_lavoro_della_casa(self):
        cartella = lavoro_della_casa.prepara(self.git, self.casa, 38, "vero.txt", "vero\n")
        self.assertTrue(rami_locali.della_casa(self.casa, "pr-38", "origin/sviluppo"))
        self.salva(cartella, "s.txt", "aggiunta di una sessione")
        self.assertFalse(rami_locali.della_casa(self.casa, "pr-38", "origin/sviluppo"))

    def programma(self, opzione: str) -> str:
        """Il programma lanciato come fa il giro, con la sua opzione: quello che stampa."""
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.casa)
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}), redirect_stdout(io.StringIO()) as uscita, \
                mock.patch.object(sys, "argv", ["rami_locali", opzione]):
            runpy.run_path(str(RADICE / "tools" / "rami_locali.py"), run_name="__main__")
        return uscita.getvalue()

    def test_le_due_opzioni_del_programma(self):
        self.salva(self.cartella("nome-qualunque"), "s.txt", "lavoro di una sessione")
        self.git(self.casa, "update-ref", "refs/heads/ai/-x", "sviluppo")
        self.assertEqual(self.programma("--lasciati"), "nome-qualunque\n")
        self.assertEqual(self.programma("--non-validi"), "-x\n")


class SceltaSenzaGit(unittest.TestCase):
    PRONTO = {"tema": "x", "commit": 1, "modifiche": 0, "conflitto": False, "cartella": True}

    def test_senza_il_segno_non_si_pubblica(self):
        self.assertEqual(rami_locali.pubblicabili([self.PRONTO]), [])
        self.assertEqual(rami_locali.pubblicabili([{**self.PRONTO, "casa": False}]), [])
        self.assertEqual(rami_locali.pubblicabili([{**self.PRONTO, "casa": True}]), ["x"])

    def test_lasciati_solo_i_lavori_pronti_e_non_della_casa(self):
        rami = [self.PRONTO, {**self.PRONTO, "tema": "y", "casa": True}, {**self.PRONTO, "tema": "z", "commit": 0}]
        self.assertEqual(rami_locali.lasciati(rami), ["x"])


class RegoleScritte(unittest.TestCase):
    def test_agents_dice_la_stessa_cosa_di_claude_md(self):
        testo = (RADICE / "AGENTS.md").read_text(encoding="utf-8")
        self.assertNotIn("land per pubblicare", testo)
        self.assertIn("CLAUDE.md", testo)
        self.assertIn("richiesta di unione", testo)


if __name__ == "__main__":
    unittest.main()
