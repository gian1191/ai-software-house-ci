"""Un GitHub finto per le prove di O24: risponde a `gh api` e a `git ls-remote`, e tiene i commenti ricevuti."""
import json
import re
from datetime import UTC, datetime
from types import SimpleNamespace

from tools import controlli_pubblici
from tools.verde_per_unire import COPIA, PRIVATO

SHA, ALTRO, COMMIT, MAIN = "a" * 40, "b" * 40, "c" * 40, "d" * 40
INIZIO = 1_800_000_000.0
SONAR_PULITO = ("[0 New issues](https://x) [0 Accepted issues](https://x) [0 Security Hotspots](https://x) "
                "[100.0% Coverage on New Code](https://x) [0.0% Duplication on New Code](https://x)")
REGISTRO_ROSSO = """2026-12-29T09:22:23.5646767Z FAIL: test_due (tests.test_x.Uno.test_due)
2026-12-29T09:22:23.5648499Z ----------------------------------------------------------------------
2026-12-29T09:22:23.5650554Z   File "/home/runner/work/ci/ci/tools/x.py", line 7, in prima
2026-12-29T09:22:23.5650554Z   File "/home/runner/work/ci/ci/tests/test_x.py", line 185, in test_due
2026-12-29T09:22:23.5650554Z   File "/home/runner/work/ci/ci/tools/x.py", line 9, in dopo
2026-12-29T09:22:23.5650554Z   File "/usr/lib/python3.14/unittest/case.py", line 3, in fuori
2026-12-29T09:22:23.5655171Z AssertionError: 1 != 2
2026-12-29T09:22:23.5646767Z ERROR: test_tre (tests.test_x.Uno.test_tre)
"""


def ora(quando: float) -> str:
    return datetime.fromtimestamp(quando, UTC).isoformat()


class GitHubFinto:
    """Le risposte stanno nei suoi campi: ogni prova cambia quello che le serve."""

    def __init__(self):
        self.richieste: list[dict] = []
        self.file: dict[int, list[dict]] = {}
        self.giri: list[dict] = []
        self.controlli: dict[str, list[dict]] = {}
        self.commenti: dict[int, list[str]] = {}
        self.note: list[dict] = []
        self.registro = REGISTRO_ROSSO
        self.passi = [{"name": "Test con misura della copertura", "conclusion": "failure"}]
        self.main_copia, self.dietro = f"Stato di main (copia anonimizzata) {MAIN[:8]}", 0
        self.arrivi: dict[str, float] = {}
        self.guasti: set[str] = set()  # pezzi di percorso a cui GitHub risponde con un errore
        self.chieste: list[str] = []

    # --- per preparare la scena
    def richiesta(self, numero=1, ramo="ai/l1-tema", sha=SHA, **cambi):
        pr = {"number": numero, "head": {"ref": ramo, "sha": sha, "repo": {"full_name": PRIVATO}}, "base": {"ref": "sviluppo"}, "labels": []}
        pr["head"].update(cambi.pop("head", {}))
        self.richieste.append(pr | cambi)
        self.arrivi.setdefault(sha, INIZIO)

    def giro(self, ramo="ai/l1-tema", commit=COMMIT, stato="completed", fine="success", sonar=SONAR_PULITO, voto="success", quando=INIZIO + 60):
        gemello = controlli_pubblici.ramo_copia(ramo)
        self.giri.append({"id": 100 + len(self.giri), "head_branch": gemello, "event": "pull_request", "head_sha": commit,
                          "status": stato, "conclusion": fine, "created_at": ora(quando)})
        self.controlli[commit] = [
            {"id": 1, "name": "Test e controlli", "app": {"slug": "github-actions"}, "status": stato, "conclusion": fine, "output": {}},
            {"id": 2, "name": "SonarCloud Code Analysis", "app": {"slug": "sonarqubecloud"}, "status": "completed", "conclusion": voto,
             "output": {"summary": sonar}}]

    # --- quello che chiamano i programmi
    def __call__(self, comando, input=None, **_):
        if comando[0] == "git":
            gemello = comando[-1].removeprefix("refs/heads/")
            punte = [giro["head_sha"] for giro in self.giri if giro["head_branch"] == gemello]
            return SimpleNamespace(returncode=0, stdout=f"{punte[-1]}\trefs/heads/{gemello}\n" if punte else "", stderr="")
        percorso = next(parola for parola in comando if parola.startswith("repos/"))
        self.chieste.append(percorso)
        if any(guasto in percorso for guasto in self.guasti):
            return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 403")
        if "POST" in comando:
            self.commenti.setdefault(int(percorso.split("/")[4]), []).append(json.loads(input)["body"])
            return SimpleNamespace(returncode=0, stdout="{}", stderr="")
        risposta = self.risposta(percorso)
        return SimpleNamespace(returncode=0, stdout=risposta if isinstance(risposta, str) else json.dumps(risposta), stderr="")

    def risposta(self, percorso):
        privato, copia = f"repos/{PRIVATO}/", f"repos/{COPIA}/"
        if percorso.startswith(privato + "pulls?"):
            return self.richieste
        if trovato := re.match(privato + r"pulls/(\d+)/files\?per_page=100&page=(\d+)", percorso):
            da = (int(trovato[2]) - 1) * 100
            return self.file.get(int(trovato[1]), [{"filename": "tools/x.py"}])[da:da + 100]
        if trovato := re.fullmatch(privato + r"pulls/(\d+)", percorso):
            return next(pr for pr in self.richieste if pr["number"] == int(trovato[1]))
        if trovato := re.match(privato + r"issues/(\d+)/comments", percorso):
            return [{"body": testo} for testo in self.commenti.get(int(trovato[1]), [])]
        if percorso == privato + "commits/main":
            return {"sha": MAIN}
        if percorso.startswith(privato + "commits/"):
            return {"commit": {"committer": {"date": ora(INIZIO - 60)}}}
        if percorso.startswith(privato + "activity?"):
            return [{"after": sha, "timestamp": ora(quando)} for sha, quando in self.arrivi.items()]
        if percorso == copia + "commits/main":
            return {"commit": {"message": self.main_copia}}
        if trovato := re.match(copia + r"commits/(\w+)/check-runs", percorso):
            return {"check_runs": self.controlli.get(trovato[1], [])}
        if percorso.startswith(copia + "compare/main..."):
            return {"behind_by": self.dietro}
        if percorso.startswith(copia + "actions/runs?"):
            return {"workflow_runs": self.giri}
        if percorso.endswith("/jobs?per_page=100"):
            return {"jobs": [{"id": 5, "conclusion": "success"}, {"id": 6, "conclusion": "failure", "steps": self.passi}]}
        if percorso.endswith("/logs"):
            return self.registro
        if "/annotations?" in percorso:
            return self.note
        raise AssertionError(percorso)
