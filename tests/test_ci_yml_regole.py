# prova-di-regola
"""K14: i controlli automatici fermano i segreti e gli errori nuovi, e la chiave di Sonar resta lontana dalle prove."""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from tests.senza_pulizie_di_git import FOGLIO

RADICE = Path(__file__).resolve().parent.parent
CI = RADICE / ".github" / "workflows" / "ci.yml"


def passi(testo: str) -> list[str]:
    """I passi del lavoro, uno per pezzo (senza le righe di commento)."""
    pulito = "\n".join(r for r in testo.splitlines() if not r.lstrip().startswith("#"))
    return re.split(r"(?m)^      - ", pulito.split("    steps:\n", 1)[1])[1:]


def comandi(passo: str) -> str:
    """Il testo del blocco «run: |» di un passo, senza il rientro."""
    return textwrap.dedent(passo.split("        run: |\n", 1)[1])


class Base(unittest.TestCase):
    def setUp(self):
        self.testo = CI.read_text(encoding="utf-8")
        self.passi = passi(self.testo)

    def passo(self, nome: str) -> str:
        trovati = [p for p in self.passi if p.startswith(f"name: {nome}")]
        self.assertEqual(len(trovati), 1, nome)
        return trovati[0]


class RegoleDelFile(Base):
    def test_la_chiave_di_sonar_sta_in_un_solo_passo(self):
        con_chiave = [p for p in self.passi if "SONAR_TOKEN" in p]
        self.assertEqual(con_chiave, [self.passo("Analisi SonarCloud con copertura")])
        self.assertIn("SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}", con_chiave[0])
        self.assertNotIn("SONAR_TOKEN", self.testo.split("    steps:\n", 1)[0])
        self.assertEqual(self.testo.count("secrets."), 1)

    def test_il_progetto_scaricato_non_tiene_la_chiave_di_github(self):
        scarico = next(p for p in self.passi if "actions/checkout@" in p)
        self.assertIn("persist-credentials: false", scarico)

    def test_ogni_azione_e_fissata_e_gitleaks_non_e_un_azione(self):
        usi = re.findall(r"(?m)^\s*(?:- )?uses:\s*(\S+)", self.testo)
        self.assertEqual(len(usi), self.testo.count("uses:"))
        for uso in usi:
            self.assertRegex(uso, r"^[^@]+@[0-9a-f]{40}$")
            self.assertNotIn("gitleaks-action", uso)

    def test_gitleaks_e_bandit_ci_sono_e_fermano(self):
        gitleaks, bandit = self.passo("Segreti nel codice (gitleaks)"), self.passo("Errori di sicurezza nelle righe nuove")
        for passo in (gitleaks, bandit, self.passo("Tipi (mypy)")):
            self.assertNotIn("continue-on-error", passo)
            self.assertNotIn("        if:", passo)
        self.assertRegex(gitleaks, r'VERSIONE: "\d+\.\d+\.\d+"')
        self.assertRegex(gitleaks, r"IMPRONTA: [0-9a-f]{64}\n")
        self.assertLess(gitleaks.index("sha256sum --check --strict"), gitleaks.index("tar -xzf"))
        self.assertIn("dir . --redact", gitleaks)
        self.assertIn("bandit -r tools orchestrator.py model_gateway.py -ll", bandit)
        self.assertIn("--require-hashes", bandit)
        self.assertIn("ruff check . --extend-select S", bandit)

    def test_i_segreti_si_cercano_prima_delle_prove(self):
        nomi = [p.splitlines()[0] for p in self.passi]
        prove = next(i for i, n in enumerate(nomi) if n.startswith("name: Test con misura"))
        segreti = next(i for i, n in enumerate(nomi) if "gitleaks" in n)
        self.assertLess(segreti, prove)

    def test_il_giudizio_di_sonar_si_aspetta_anche_su_main(self):
        self.assertIn("-Dsonar.qualitygate.wait=true", self.passo("Analisi SonarCloud con copertura"))

    def test_il_tetto_di_mypy_e_un_numero(self):
        self.assertRegex((RADICE / "tools" / "mypy_tetto.txt").read_text(encoding="utf-8"), r"^\d+\n$")


@unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "servono bash e git")
class PassiEseguiti(Base):
    """I comandi scritti in ci.yml, eseguiti davvero in un progetto finto (senza rete)."""

    def setUp(self):
        super().setUp()
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.fuori = Path(cartella.name).resolve()
        self.repo = self.fuori / "repo"
        (self.repo / "tools").mkdir(parents=True)
        self.ambiente = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                         "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **FOGLIO, "RUNNER_TEMP": str(self.fuori),
                         "PYTHONPATH": str(RADICE), "GITHUB_ENV": str(self.fuori / "env")}
        self.git("init", "-q", "-b", "sviluppo")

    def git(self, *argomenti: str) -> str:
        return subprocess.run(["git", "-c", "user.name=p", "-c", "user.email=p@example.com", *argomenti], cwd=self.repo,
                              env=self.ambiente, capture_output=True, text=True, check=True).stdout.strip()

    def salva(self, **file: str) -> str:
        for nome, testo in file.items():
            (self.repo / "tools" / nome.replace("__", ".")).write_text(testo, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def lancia(self, comando: list[str], **variabili: str) -> subprocess.CompletedProcess:
        return subprocess.run(comando, cwd=self.repo, env={**self.ambiente, **variabili},
                              capture_output=True, text=True, check=False)

    def base(self, prima: str) -> str:
        (self.fuori / "env").write_text("", encoding="utf-8")
        esito = self.lancia(["bash", "-e", "-c", comandi(self.passo("Da dove partono le righe nuove"))], PRIMA=prima)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        return (self.fuori / "env").read_text(encoding="utf-8").strip().removeprefix("BASE_CONTROLLI=")

    def test_la_base_e_quella_di_prima_dell_invio_o_il_primo_genitore(self):
        primo, secondo, _ = self.salva(), self.salva(), self.salva()
        self.assertEqual(self.base(""), secondo)
        self.assertEqual(self.base(primo), primo)
        self.assertEqual(self.base("0" * 40), secondo)

    def test_senza_una_base_il_passo_si_ferma(self):
        self.salva()
        esito = self.lancia(["bash", "-e", "-c", comandi(self.passo("Da dove partono le righe nuove"))], PRIMA="")
        self.assertNotEqual(esito.returncode, 0)

    def filtra(self, base: str, bandit: list, ruff: list, errori: list | None = None) -> subprocess.CompletedProcess:
        (self.fuori / "bandit.json").write_text(json.dumps({"results": bandit, "errors": errori or []}), encoding="utf-8")
        (self.fuori / "ruff.json").write_text(json.dumps(ruff), encoding="utf-8")
        programma = comandi(self.passo("Errori di sicurezza nelle righe nuove")).split("python - <<'FINE'\n", 1)[1]
        return self.lancia([sys.executable, "-c", programma.split("\nFINE\n", 1)[0]], BASE_CONTROLLI=base)

    def test_solo_le_righe_nuove_fanno_rosso(self):
        base = self.salva(a__py="uno\ndue\n")
        self.salva(a__py="uno\ndue\ntre\n")

        def bandit(riga):
            return [{"filename": "./tools/a.py", "line_range": [riga], "test_id": "B324", "issue_text": "debole"}]

        def ruff(da, a):
            return [{"filename": str(self.repo / "tools" / "a.py"), "code": "S105", "message": "chiave scritta",
                     "location": {"row": da}, "end_location": {"row": a}}]

        vecchio = self.filtra(base, bandit(1), ruff(1, 2))
        self.assertEqual(vecchio.returncode, 0, vecchio.stdout + vecchio.stderr)
        for caso, atteso in ((self.filtra(base, bandit(3), []), "tools/a.py:3: B324"),
                             (self.filtra(base, [], ruff(2, 3)), "tools/a.py:2: S105")):
            self.assertEqual(caso.returncode, 1, caso.stderr)
            self.assertIn(atteso, caso.stdout)

    def test_un_file_che_bandit_non_legge_fa_rosso(self):
        self.salva()
        esito = self.filtra(self.salva(), [], [], [{"filename": "tools/a.py", "reason": "sintassi"}])
        self.assertEqual(esito.returncode, 1, esito.stderr)
        self.assertIn("non letto da bandit: tools/a.py", esito.stdout)

    def mypy(self, base: str, errori: int, uscita: int = 1) -> subprocess.CompletedProcess:
        finto = self.fuori / "bin" / "python"
        finto.parent.mkdir(exist_ok=True)
        finto.write_text("#!/bin/sh\n" + "echo 'a.py:1: error: x'\n" * errori + f"exit {uscita}\n", encoding="utf-8")
        finto.chmod(finto.stat().st_mode | stat.S_IXUSR)
        return self.lancia(["bash", "-e", "-c", comandi(self.passo("Tipi (mypy)"))], BASE_CONTROLLI=base,
                           PATH=f"{finto.parent}{os.pathsep}{os.environ['PATH']}")

    def test_gli_errori_di_tipo_non_possono_aumentare(self):
        senza_tetto = self.salva()
        base = self.salva(mypy_tetto__txt="2\n")
        self.assertEqual(self.mypy(senza_tetto, 2).returncode, 0)
        self.assertEqual(self.mypy(base, 0, uscita=0).returncode, 0)
        self.assertNotEqual(self.mypy(base, 3).returncode, 0)
        self.salva(mypy_tetto__txt="9\n")  # un lavoro non alza il tetto da solo
        self.assertNotEqual(self.mypy(base, 3).returncode, 0)
        self.salva(mypy_tetto__txt="1\n")  # ma può abbassarlo
        self.assertNotEqual(self.mypy(base, 2).returncode, 0)

    def test_mypy_che_si_rompe_non_passa(self):
        self.assertNotEqual(self.mypy(self.salva(mypy_tetto__txt="2\n"), 0, uscita=2).returncode, 0)

    def test_chi_spegne_gitleaks_con_un_file_viene_fermato(self):
        (self.repo / ".gitleaksignore").write_text("x\n", encoding="utf-8")
        esito = self.lancia(["bash", "-e", "-c", comandi(self.passo("Segreti nel codice (gitleaks)"))])
        self.assertEqual(esito.returncode, 1)
        self.assertIn("non è ammesso", esito.stdout)


if __name__ == "__main__":
    unittest.main()
