"""K04: i controlli del land li fa sempre una copia fidata (la base), mai il lavoro stesso.

Le prove del land usano git vero: un «origin» finto, una casa (il checkout condiviso) e un worktree
`work/<tema>` con il suo ramo. I moduli in tools/ sono finti e piccoli: nella base fanno il loro dovere,
nel ramo il lavoro li cambia per dire sempre «ok» (rilievo R2-8.1: un `return 0` in tools/load_guard.py
faceva pubblicare una prova rossa). Il land deve usare comunque la versione della base e bloccare.
"""
from __future__ import annotations

import contextlib
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tests.test_orchestrator_controlli_finti import nodi, ok, stato
from tools import land_automatico as la
from tools import land_checks
from tests.ambiente_della_casa import senza_claude  # noqa: E402  (G50: land della casa, senza Claude)

QUI = Path(__file__).resolve().parents[1]
SCRIPT = QUI / "tools" / "session_sync.sh"
TEMA = "finto"

# Moduli finti della BASE: fanno il controllo vero (in piccolo).
LOAD_GUARD_BASE = """import subprocess, sys
argv = sys.argv[sys.argv.index("--") + 1:]
sys.exit(subprocess.run(argv).returncode)
"""
LAND_CHECKS_BLOCCA = 'print("Sonar: problema nelle righe nuove"); raise SystemExit(1)\n'
PASSA = "raise SystemExit(0)\n"
TEST_MIRATI_BASE = """import subprocess, sys
sys.exit(subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."]).returncode)
"""
REGOLE_BASE = """from pathlib import Path
raise SystemExit(1 if Path("VIETATO").exists() else 0)
"""
# Le misure che guardano la loro cartella (copertura_js, copertura_shell, sonar_copertura) devono vedere il lavoro.
RADICE_COL_LAVORO = """from pathlib import Path
radice = Path(__file__).resolve().parent.parent
ok = (radice / "tests").is_dir() and radice.parent.name == "work"
raise SystemExit(0 if ok else 1)
"""
# G15: la misura degli script (in piccolo): ogni tools/**/*.sh della copia deve essere nominato da una prova.
SCRIPT_CON_PROVA = """from pathlib import Path
radice = Path(__file__).resolve().parent.parent
prove = " ".join(p.read_text() for p in (radice / "tests").glob("test_*.py"))
senza = sorted(p.name for p in (radice / "tools").rglob("*.sh") if p.name != "session_sync.sh" and p.name not in prove)
print("script senza prova: " + " ".join(senza) if senza else "script tutti provati")
raise SystemExit(1 if senza else 0)
"""
# G15: un git che, dopo aver scritto la copia (checkout-index --prefix=…), ne toglie un file.
GIT_CHE_TOGLIE = """#!/bin/bash
"$GIT_VERO" "$@"; esito=$?
for a in "$@"; do
  case "$a" in --prefix=*) [[ $esito == 0 ]] && rm -f "${a#--prefix=}docs/nota.md" ;; esac
done
exit $esito
"""
# Moduli finti del RAMO: il lavoro li cambia per dire sempre «ok».
OK_SEMPRE = 'print("ok"); raise SystemExit(0)\n'
# G16: gli attrezzi piccoli del land (avvisi, sovrapposizioni, Sonar dopo il land, attesa del lucchetto) lasciano un
# file segno «<chi>-<attrezzo>» nella cartella SEGNO_DIR: «base» se gira la versione approvata, «lavoro» se gira la sua.
ATTREZZI_PICCOLI = ("notifica_esito", "sovrapposizioni", "sonar_dopo_land", "avviso_attesa")
SEGNO = """import os
from pathlib import Path
cartella = os.environ.get("SEGNO_DIR")
if cartella:
    Path(cartella, "{chi}-{attrezzo}").write_text("x", encoding="utf-8")
"""


def segni(chi: str) -> dict[str, str]:
    return {f"tools/{a}.py": SEGNO.format(chi=chi, attrezzo=a) for a in ATTREZZI_PICCOLI}


def _git(cartella: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cartella), *args], capture_output=True, text=True, check=True).stdout.strip()


def _scrivi(radice: Path, file: dict[str, str]) -> None:
    for nome, testo in file.items():
        percorso = radice / nome
        percorso.parent.mkdir(parents=True, exist_ok=True)
        percorso.write_text(testo, encoding="utf-8")


class LandConCopiaFidata(unittest.TestCase):
    """Il land con git vero: il ramo cambia i controlli, il land usa quelli della base."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="k04-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def prepara(self, base_land_checks: str = PASSA, base_copertura_shell: str = RADICE_COL_LAVORO) -> None:
        origin, casa = self.tmp / "origin.git", self.tmp / "casa"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "sviluppo", str(origin)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "sviluppo", str(casa)], check=True)
        _git(casa, "config", "user.email", "prova@example.invalid")
        _git(casa, "config", "user.name", "Prova")
        _git(casa, "config", "commit.gpgsign", "false")
        (casa / "tools").mkdir()
        shutil.copy(SCRIPT, casa / "tools" / "session_sync.sh")
        shutil.copy(QUI / "tools" / "verde_pubblico_prova.py", casa / "tools")  # K07: il land chiede il verde
        _scrivi(casa, {
            "tools/__init__.py": "", "tools/load_guard.py": LOAD_GUARD_BASE, "tools/land_checks.py": base_land_checks,
            "tools/test_mirati_land.py": TEST_MIRATI_BASE, "tools/prove_di_regola.py": REGOLE_BASE,
            "tools/doc_obbligatoria.py": PASSA, "tools/doc_costanti.py": PASSA, "tools/non_rompere.py": PASSA,
            "tools/copertura_js.py": RADICE_COL_LAVORO, "tools/copertura_shell.py": base_copertura_shell,
            "tools/sonar_copertura.py": RADICE_COL_LAVORO, **segni("base"),
            "tests/__init__.py": "", "tests/test_base.py": "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n",
            ".gitignore": ".venv/\nruns/\nwork/\n",
        })
        _git(casa, "add", "-A")
        _git(casa, "commit", "-q", "-m", "base")
        _git(casa, "remote", "add", "origin", str(origin))
        _git(casa, "push", "-q", "origin", "sviluppo")
        _git(casa, "fetch", "-q", "origin")
        (casa / ".venv" / "bin").mkdir(parents=True)
        (casa / ".venv" / "bin" / "python").symlink_to(sys.executable)
        self.casa, self.origin = casa, origin
        self.wt = casa / "work" / TEMA
        _git(casa, "worktree", "add", "-q", "-b", f"ai/{TEMA}", str(self.wt), "origin/sviluppo")
        self.base_sha = _git(origin, "rev-parse", "sviluppo")

    def lavoro(self, file: dict[str, str], togli: tuple[str, ...] = ()) -> str:
        _scrivi(self.wt, file)
        for nome in togli:
            (self.wt / nome).unlink()
        _git(self.wt, "add", "-A")
        _git(self.wt, "commit", "-q", "-m", "lavoro")
        return _git(self.wt, "rev-parse", "HEAD")

    def land(self, cartella: Path | None = None, **in_piu: str) -> subprocess.CompletedProcess:
        ambiente = {k: v for k, v in senza_claude().items()
                    if k not in {"CHECK_CMD", "TEST_CMD", "DOC_CMD", "REGOLE_CMD", "SKIP_CHECKS", "SKIP_TESTS",
                                 "LOAD_GUARD_DIR", "LOAD_GUARD_AVVISI", "PYTHONPATH", "GIT_DIR", "GIT_WORK_TREE",
                                 "SEGNO_DIR", "SONAR_SU_SVILUPPO", "SONAR_CORREZIONE"}}
        ambiente["RAMO_BASE"] = "sviluppo"
        ambiente["LOAD_GUARD_DIR"] = str(self.tmp / "coda")  # non la coda del computer: può avere una suite vera
        ambiente.update(in_piu)
        return subprocess.run(["bash", str(self.casa / "tools" / "session_sync.sh"), "land", TEMA],
                              cwd=cartella or self.casa, env=ambiente, capture_output=True, text=True, timeout=120,
                              check=False)

    def pubblicato(self) -> str:
        return _git(self.origin, "rev-parse", "sviluppo")

    def test_controllore_cambiato_dal_lavoro_non_conta(self):
        """Criterio di K04: nel ramo tools/land_checks.py stampa «ok» ed esce con 0; vale la base, che blocca."""
        self.prepara(base_land_checks=LAND_CHECKS_BLOCCA)
        self.lavoro({"tools/land_checks.py": OK_SEMPRE, "docs/nota.md": "nota\n"})
        esito = self.land()
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("controlli di qualità non superati", esito.stderr)
        self.assertIn("Sonar: problema", esito.stdout)
        self.assertEqual(self.pubblicato(), self.base_sha)

    def test_load_guard_che_dice_sempre_si_non_fa_passare_una_prova_rossa(self):
        """R2-8.1: un `return 0` in tools/load_guard.py del ramo non salta più le prove."""
        self.prepara()
        self.lavoro({"tools/load_guard.py": "import sys\nsys.exit(0)\n",
                     "tests/test_rosso.py": "import unittest\nclass R(unittest.TestCase):\n    def test_rosso(self):\n        self.fail('rossa')\n"})
        esito = self.land()
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("test falliti", esito.stderr)
        self.assertEqual(self.pubblicato(), self.base_sha)

    def test_togliere_le_prove_di_regola_non_le_salta(self):
        """Il ramo toglie tools/prove_di_regola.py: si guarda la copia fidata, che c'è, e le prove girano."""
        self.prepara()
        self.lavoro({"VIETATO": "x\n"}, togli=("tools/prove_di_regola.py",))
        esito = self.land()
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("prove di regola fallite", esito.stderr)
        self.assertEqual(self.pubblicato(), self.base_sha)

    def test_lavoro_pulito_si_pubblica_e_la_copia_sparisce(self):
        """Controllo di confronto: senza trucchi il land pubblica; le misure vedono il lavoro; niente resta in work/."""
        self.prepara()
        testa = self.lavoro({"docs/nota.md": "nota\n"})
        esito = self.land()
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertEqual(self.pubblicato(), testa)
        self.assertEqual(sorted(p.name for p in (self.casa / "work").iterdir()), [TEMA])

    # G15: il foglietto .gitattributes del lavoro non toglie file alla copia dei controlli.

    def test_script_senza_prova_fermato_anche_senza_foglietto(self):
        """Confronto: senza trucchi lo script senza prova ferma il land."""
        self.prepara(base_copertura_shell=SCRIPT_CON_PROVA)
        self.lavoro({"tools/nuovo.sh": "echo nuovo\n"})
        esito = self.land()
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("script senza prova: nuovo.sh", esito.stdout)
        self.assertEqual(self.pubblicato(), self.base_sha)

    def test_export_ignore_non_nasconde_lo_script_ai_controlli(self):
        """Criterio di G15: con «tools/nuovo.sh export-ignore» il land ferma il lavoro come senza quella riga."""
        self.prepara(base_copertura_shell=SCRIPT_CON_PROVA)
        self.lavoro({"tools/nuovo.sh": "echo nuovo\n", ".gitattributes": "tools/nuovo.sh export-ignore\n"})
        esito = self.land()
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("controlli di qualità non superati", esito.stderr)
        self.assertIn("script senza prova: nuovo.sh", esito.stdout)
        self.assertEqual(self.pubblicato(), self.base_sha)

    def test_export_ignore_su_un_documento_lo_lascia_nella_copia(self):
        """Il foglietto non cambia la copia: il lavoro pulito con export-ignore si pubblica, e nessun file manca."""
        self.prepara()
        testa = self.lavoro({"docs/nota.md": "nota\n", ".gitattributes": "docs/nota.md export-ignore\n"})
        esito = self.land()
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertEqual(self.pubblicato(), testa)

    def test_un_file_tolto_dalla_copia_ferma_il_land_con_il_suo_nome(self):
        self.prepara()
        self.lavoro({"docs/nota.md": "nota\n"})
        finto = self.tmp / "bin"
        finto.mkdir()
        (finto / "git").write_text(GIT_CHE_TOGLIE, encoding="utf-8")
        (finto / "git").chmod(0o755)
        esito = self.land(PATH=f"{finto}{os.pathsep}{os.environ['PATH']}", GIT_VERO=shutil.which("git"))
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("nella copia per i controlli mancano dei file (docs/nota.md): non pubblico", esito.stderr)
        self.assertEqual(self.pubblicato(), self.base_sha)

    # G16: anche gli attrezzi piccoli del land girano dalla copia approvata, mai dalla cartella del lavoro.

    def segni_lasciati(self) -> list[str]:
        return sorted(p.name for p in self.segni.iterdir())

    def land_con_segni(self, **in_piu: str) -> subprocess.CompletedProcess:
        """Come land_automatico: lo script della casa, lanciato stando nella cartella del lavoro."""
        self.segni = self.tmp / "segni"
        self.segni.mkdir()
        return self.land(cartella=self.wt, SEGNO_DIR=str(self.segni), **in_piu)

    def test_land_riuscito_non_fa_girare_gli_attrezzi_del_lavoro(self):
        """Criterio di G16: il lavoro cambia avvisi, sovrapposizioni e Sonar dopo il land; girano quelli approvati."""
        self.prepara()
        testa = self.lavoro({**segni("lavoro"), "docs/nota.md": "nota\n"})
        esito = self.land_con_segni(SONAR_SU_SVILUPPO="1")
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertEqual(self.pubblicato(), testa)
        self.assertEqual(self.segni_lasciati(), ["base-notifica_esito", "base-sonar_dopo_land", "base-sovrapposizioni"])

    def test_land_fermato_non_fa_girare_gli_attrezzi_del_lavoro(self):
        """Il land si ferma ai controlli: l'avviso «non pubblicato» parte dalla copia approvata."""
        self.prepara(base_land_checks=LAND_CHECKS_BLOCCA)
        self.lavoro({**segni("lavoro"), "docs/nota.md": "nota\n"})
        esito = self.land_con_segni()
        self.assertNotEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("controlli di qualità non superati", esito.stderr)
        self.assertEqual(self.pubblicato(), self.base_sha)
        self.assertEqual(self.segni_lasciati(), ["base-notifica_esito", "base-sovrapposizioni"])

    def test_land_fermato_prima_della_copia_avvisa_con_gli_attrezzi_della_casa(self):
        """Fermato prima che la copia fidata esista (blocco Sonar): l'avviso usa tools/ della casa, non del lavoro."""
        self.prepara()
        self.lavoro({**segni("lavoro"), "docs/nota.md": "nota\n"})
        (self.casa / "runs").mkdir()
        (self.casa / "runs" / "sonar-blocco.txt").write_text("motivo\n", encoding="utf-8")
        esito = self.land_con_segni()
        self.assertEqual(esito.returncode, 1, esito.stdout + esito.stderr)
        self.assertIn("Sonar è peggiorato", esito.stderr)
        self.assertEqual(self.segni_lasciati(), ["base-notifica_esito"])

    def test_attesa_del_lucchetto_avvisa_con_gli_attrezzi_della_casa(self):
        """Un altro land tiene il lucchetto: l'avviso d'attesa parte da tools/ della casa, non del lavoro."""
        self.prepara()
        testa = self.lavoro({**segni("lavoro"), "docs/nota.md": "nota\n"})
        altro = subprocess.Popen(["sleep", "30"])
        self.addCleanup(altro.kill)
        lucchetto = Path(_git(self.casa, "rev-parse", "--path-format=absolute", "--git-common-dir")) / "session-sync.lock"
        lucchetto.mkdir()
        (lucchetto / "pid").write_text(f"{altro.pid}\n", encoding="utf-8")
        (lucchetto / "chi").write_text("altro-tema\n", encoding="utf-8")
        tempo = threading.Timer(1.0, lambda: (altro.kill(), altro.wait()))
        tempo.start()
        self.addCleanup(tempo.cancel)
        esito = self.land_con_segni()
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("Aspetto che finisca il land di altro-tema", esito.stdout)
        self.assertEqual(self.pubblicato(), testa)
        self.assertEqual(self.segni_lasciati(), ["base-avviso_attesa", "base-notifica_esito", "base-sovrapposizioni"])


class GateDellaCasa(unittest.TestCase):
    """orchestrator: il cancello si apre solo con «tutto bene» e usa il controllore della casa."""

    def corri(self, gate: dict) -> tuple[dict, list[str]]:
        n = nodi()
        n.fail = orch.HouseNodes.fail
        comandi: list[str] = []
        risposte = [gate, ok()]

        def run_tests(_cartella, comando, *_a, **_k):
            comandi.append(comando)
            return risposte.pop(0)

        with contextlib.ExitStack() as pila:
            pila.enter_context(mock.patch.object(orch.HouseNodes, "quick_checks", return_value=None))
            pila.enter_context(mock.patch.object(orch, "visual_office", mock.MagicMock()))
            pila.enter_context(mock.patch.object(orch.workspace, "install_command", return_value=None))
            pila.enter_context(mock.patch.object(orch.workspace, "run_tests", side_effect=run_tests))
            pila.enter_context(mock.patch.object(orch.test_mirati, "comando_mirato", return_value=None))
            pila.enter_context(mock.patch.object(orch.riscrittura_sicura, "nessun_test", return_value=False))
            pila.enter_context(mock.patch.object(orch, "test_code_quality_sonar",
                                                 return_value={"passed": True, "quality_gate": "OK"}))
            pila.enter_context(mock.patch.object(n, "safety_net", return_value=None))
            return n.checks(stato()), comandi

    def test_codice_due_ferma_il_lavoro(self):
        esito, _ = self.corri({"exit_code": 2, "output": "Traceback: il controllo si è piantato"})
        self.assertTrue(esito["checks_failed"])
        self.assertIn("non è riuscito", esito["feedback"])
        self.assertIn("si è piantato", esito["feedback"])

    def test_tempo_scaduto_ferma_il_lavoro(self):
        esito, _ = self.corri({"exit_code": None, "output": "Test interrotti dopo 300 secondi."})
        self.assertTrue(esito["checks_failed"])
        self.assertIn("non è riuscito", esito["feedback"])

    def test_problemi_sonar_come_prima(self):
        esito, _ = self.corri({"exit_code": 1, "output": "S1234"})
        self.assertIn("Sonar segnala", esito["feedback"])

    def test_controllore_della_casa_con_repo(self):
        esito, comandi = self.corri({"exit_code": 0, "output": ""})
        self.assertFalse(esito["checks_failed"])
        gate = comandi[0]
        self.assertIn(f"cd {shlex.quote(str(orch.HOUSE_DIR))} &&", gate)
        self.assertIn(" -P -m tools.land_checks --repo /tmp/wt base", gate)


class LandChecksConRepo(unittest.TestCase):
    """tools/land_checks.py --repo: i comandi git guardano la cartella data, non quella da cui si parte."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="k04-repo-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        repo = self.tmp / "repo"
        subprocess.run(["git", "init", "-q", "-b", "sviluppo", str(repo)], check=True)
        for chiave, valore in (("user.email", "prova@example.invalid"), ("user.name", "Prova"), ("commit.gpgsign", "false")):
            _git(repo, "config", chiave, valore)
        (repo / "a.txt").write_text("a\n", encoding="utf-8")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base")
        self.repo = repo

    def lancia(self, *argomenti: str) -> subprocess.CompletedProcess:
        ambiente = {**os.environ, "PYTHONPATH": str(QUI)}
        return subprocess.run([sys.executable, "-P", "-m", "tools.land_checks", *argomenti], cwd=self.tmp,
                              env=ambiente, capture_output=True, text=True, timeout=120, check=False)

    def test_problema_nel_repo_dato_blocca(self):
        (self.repo / "b.sh").write_text("if [ -n x ]; then echo; fi\n", encoding="utf-8")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", "Aggiunge b")
        esito = self.lancia("--repo", str(self.repo), "HEAD~1")
        self.assertEqual(esito.returncode, 1, esito.stdout + esito.stderr)
        self.assertIn("b.sh:1", esito.stdout)

    def test_repo_senza_cambi_passa_e_base_prima_o_dopo(self):
        self.assertEqual(self.lancia("HEAD", "--repo", str(self.repo)).returncode, 0)
        self.assertEqual(self.lancia("--repo", str(self.repo), "HEAD").returncode, 0)

    def test_repo_mancante_non_passa(self):
        esito = self.lancia("--repo", str(self.tmp / "non-c-e"), "HEAD")
        self.assertEqual(esito.returncode, 2)
        self.assertEqual(land_checks.leggi_argomenti(["--repo"]), (None, None, "manca la cartella dopo --repo"))


class LandChecksMainNelloStessoProcesso(unittest.TestCase):
    """Le stesse strade di main(), misurate dalla copertura (i sottoprocessi sopra non contano)."""

    def setUp(self):
        dove = os.getcwd()
        self.addCleanup(os.chdir, dove)
        self.tmp = Path(tempfile.mkdtemp(prefix="k04-main-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_manca_la_cartella(self):
        with mock.patch("builtins.print") as stampa:
            self.assertEqual(land_checks.main("HEAD", "--repo"), 2)
        self.assertIn("manca la cartella", stampa.call_args[0][0])

    def test_cartella_che_non_c_e(self):
        with mock.patch("builtins.print") as stampa:
            self.assertEqual(land_checks.main("--repo", str(self.tmp / "non-c-e"), "HEAD"), 2)
        self.assertIn("non posso entrare", stampa.call_args[0][0])

    def test_entra_nel_repo_e_controlla(self):
        with mock.patch.object(land_checks, "controlla", return_value=0) as finto:
            self.assertEqual(land_checks.main("--repo", str(self.tmp), "base", "altro"), 0)
        finto.assert_called_once_with("base")
        self.assertEqual(Path(os.getcwd()).resolve(), self.tmp.resolve())

    def test_senza_repo_resta_dove_sta(self):
        with mock.patch.object(land_checks, "controlla", return_value=1) as finto:
            self.assertEqual(land_checks.main(), 1)
        finto.assert_called_once_with(None)


class LandAutomaticoUsaLoScriptDellaRadice(unittest.TestCase):
    def test_pubblica_lancia_lo_script_della_radice(self):
        chiamate = []

        def esegui(cmd, **kw):
            chiamate.append((cmd, kw))
            return subprocess.CompletedProcess(cmd, 0, "", "")

        la.pubblica(TEMA, Path("/finto/work/tema"), esegui)
        cmd, _ = chiamate[0]
        self.assertEqual(cmd, [str(la.RADICE / "tools" / "session_sync.sh"), "land", TEMA])


if __name__ == "__main__":
    unittest.main()
