"""K95 (nota 2): con il controllo della firma acceso, i percorsi con cui la casa pubblica scrivono il foglio nuovo
del Revisore («versione»: 2) PRIMA del land, così la casa continua a pubblicare.

- Pubblicazione dei rami locali (tools/rami_locali_pubblica.sh): girata davvero in una casa finta, con lo script
  vero, il Revisore vero (tools/revisore_cli.py, solo la risposta del modello e i controlli lunghi sono finti) e il
  land vero. Un lavoro approvato si pubblica, uno bocciato no.
- Unione delle richieste (tools/unione_pr.py, passi_pr): nella ricetta il Revisore viene prima del land, sullo stesso
  lavoro.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from tools import revisione_firma, unione_pr  # noqa: E402
from tests import lavoro_della_casa  # noqa: E402  (G63: il giro prende solo i lavori della casa)
from tests.ambiente_della_casa import senza_claude  # noqa: E402  (G50: land della casa, senza Claude)
from tests.nel_recinto import serve_fuori_dal_recinto  # noqa: E402

CHIAVE = b"c" * 32
ATTREZZI = ("session_sync.sh", "land_senza_rifare.py", "verde_pubblico_prova.py", "percorso_sicuro.py",
            "revisione_land_firmata.py", "revisione_firma.py", "rami_locali_pubblica.sh")
# Il Python finto della casa: per il Revisore e per l'elenco dei rami usa gli attrezzi veri del progetto, con la sola
# risposta del modello finta (FINTO_VERDETTO); ogni altro comando lo passa al Python vero, così com'è.
# G58: alla domanda «qual è la cartella di casa vera?» del land risponde con la casa finta della prova (HOME).
FINTO = textwrap.dedent(f"""\
    import os, runpy, sys
    argomenti = sys.argv[1:]
    if argomenti[:2] == ["-I", "-c"] and "getpwuid" in argomenti[2]:
        print(os.environ["HOME"])
        sys.exit(0)
    senza_p = [a for a in argomenti if a != "-P"]
    if senza_p[:1] != ["-m"] or senza_p[1] not in ("tools.revisore_cli", "tools.rami_locali"):
        os.execv(sys.executable, [sys.executable, *argomenti])
    sys.path.insert(0, {str(REPO)!r})
    modulo = senza_p[1]
    if modulo == "tools.revisore_cli":
        from tools import revisore_controlli, revisore_revisiona
        revisore_revisiona.chiama_claude = lambda ruolo, messaggi: os.environ["FINTO_VERDETTO"]
        revisore_controlli.raccogli = lambda *a, **k: "Controlli automatici superati."
    sys.argv = [modulo, *senza_p[2:]]
    runpy.run_module(modulo, run_name="__main__", alter_sys=True)
""")


def git(cwd, *args) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


@serve_fuori_dal_recinto("chiavi")
class RamiLocaliConControlloAcceso(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="k95-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.origin = self.tmp / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        self.root = self.tmp / "root"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.root)], check=True, capture_output=True)
        for cfg in (("user.email", "t@t"), ("user.name", "t")):
            git(self.root, "config", *cfg)
        (self.root / "tools").mkdir()
        for nome in ATTREZZI:
            shutil.copy(REPO / "tools" / nome, self.root / "tools" / nome)
        (self.root / "tools" / "__init__.py").write_text("")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "base")
        git(self.root, "push", "-q", "origin", "HEAD:main")
        self.base = git(self.root, "rev-parse", "HEAD").strip()
        (self.root / "runs" / "cotti-ordini").mkdir(parents=True)
        (self.root / "runs" / "cotti-ordini" / "EMERGENZA.txt").write_text("prova\n")  # comandi finti del land
        (self.root / "runs" / "revisione-land.txt").write_text("acceso\n")
        finto = self.tmp / "finto_python.py"
        finto.write_text(FINTO)
        python = self.root / ".venv" / "bin" / "python"
        python.parent.mkdir(parents=True)
        python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{finto}" "$@"\n')
        python.chmod(0o755)
        comandi = self.tmp / "comandi"  # la casa vera non sta lavorando: pgrep non trova start_house.py
        comandi.mkdir()
        (comandi / "pgrep").write_text("#!/bin/sh\nexit 1\n")
        (comandi / "pgrep").chmod(0o755)
        self.casa = self.tmp / "casa"
        chiave = self.casa / revisione_firma.CHIAVE_PREDEFINITA.removeprefix("~/")
        chiave.parent.mkdir(parents=True)
        chiave.write_bytes(CHIAVE)
        self.env = {k: v for k, v in senza_claude().items() if k not in ("REVISORE_CHIAVE", "PYTHONPATH")}
        self.env.update({"HOME": str(self.casa), "CASA_RADICE": str(self.root), "RAMO_BASE": "main",
                         "PATH": f"{comandi}:{os.environ['PATH']}", "DOC_CMD": "true", "CHECK_CMD": "true",
                         "TEST_CMD": "true", "REGOLE_CMD": "true", "SONAR_CORREZIONE": "1"})
        ramo = lavoro_della_casa.ramo_della_casa(git, self.root, 21, "nuovo.txt", "lavoro nuovo\n", "main")
        subprocess.run([str(self.root / "tools" / "session_sync.sh"), "start", "pr-21"], check=True,
                       capture_output=True, text=True, cwd=self.root, env=self.env)
        self.wt = self.root / "work" / "pr-21"
        lavoro_della_casa.unisci(git, self.wt, 21, ramo)
        # per un lavoro della casa il Revisore vuole anche il sì della sessione che l'ha fatto (tools/unione_giudizio.py)
        (self.root / "runs" / "cotti-ordini" / "fila-stato.txt").write_text(
            "ordine: finito 2026-12-08 13:39:40 ✅ approvato dopo 4 cicli (sessione 'prova-21')\n", encoding="utf-8")
        self.commit = git(self.wt, "rev-parse", "HEAD").strip()

    def pubblica_rami(self, approvato: bool) -> subprocess.CompletedProcess:
        verdetto = json.dumps({"approved": approvato, "feedback": "giudizio finto", "issues": []})
        return subprocess.run(["bash", str(self.root / "tools" / "rami_locali_pubblica.sh")], capture_output=True,
                              text=True, cwd=self.root, env={**self.env, "FINTO_VERDETTO": verdetto}, timeout=300)

    def pubblicato(self) -> bool:
        return git(self.root, "ls-remote", str(self.origin), "refs/heads/main").split()[0] != self.base

    def stato(self) -> str:
        return (self.root / "runs" / "cotti-ordini" / "rami-stato.txt").read_text()

    def foglio(self) -> dict:
        return json.loads((self.root / revisione_firma.CARTELLA / "pr-21.json").read_text())

    def test_approvato_si_pubblica_con_il_foglio_nuovo(self):
        esito = self.pubblica_rami(True)
        self.assertIn("pr-21: pubblicato in main", self.stato(), esito.stdout + esito.stderr)
        self.assertTrue(self.pubblicato())
        foglio = self.foglio()
        self.assertEqual((foglio["versione"], foglio["commit"], foglio["esito"]["approvato"]),
                         (revisione_firma.VERSIONE, self.commit, True))
        registro = (self.root / "runs" / "land-esiti.log").read_text()
        self.assertIn("pubblicato", registro)
        self.assertNotIn("avviso, revisione", registro, "il foglio c'era già prima del land")

    def test_bocciato_non_si_pubblica(self):
        esito = self.pubblica_rami(False)
        self.assertIn("pr-21: il Revisore non ha approvato", self.stato(), esito.stdout + esito.stderr)
        self.assertFalse(self.pubblicato())
        self.assertEqual((self.foglio()["versione"], self.foglio()["esito"]["approvato"]),
                         (revisione_firma.VERSIONE, False))
        land = subprocess.run([str(self.root / "tools" / "session_sync.sh"), "land", "pr-21"], capture_output=True,
                              text=True, cwd=self.root, env=self.env, timeout=300)
        self.assertNotEqual(land.returncode, 0)
        self.assertIn("il Revisore ha bocciato", land.stderr)
        self.assertFalse(self.pubblicato(), "da acceso anche il land da solo si ferma")


class UnioneRichiesteRevisorePrimaDelLand(unittest.TestCase):
    def test_il_revisore_scrive_prima_del_land_sullo_stesso_lavoro(self):
        passi = unione_pr.passi_pr(12, "ai/qualcosa", "/casa", "richiesta")
        nomi = [passo["nome"] for passo in passi]
        revisione, pubblica = passi[nomi.index("revisione firmata")], passi[nomi.index("pubblica")]
        self.assertLess(nomi.index("revisione firmata"), nomi.index("pubblica"))
        self.assertEqual(revisione["comando"][1:4], ["-m", "tools.revisore_cli", "pr-12"])
        self.assertEqual(revisione["cartella"], "/casa/work/pr-12")
        self.assertEqual(pubblica["comando"][-3:], ["tools/session_sync.sh", "land", "pr-12"])


if __name__ == "__main__":
    unittest.main()
