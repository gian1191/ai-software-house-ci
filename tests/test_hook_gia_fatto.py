"""Il guardiano «già fatto»: un controllo già verde sullo stesso codice non si rifà, in ogni dubbio si lascia passare (S36)."""
# prova-di-regola
import contextlib
import hashlib
import io
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import controlli_pubblici, workspace
from tools.hooks import gia_fatto as g

GUARDIANO = Path(g.__file__).resolve()
TESTATA = "casa/claude-l1-prova"
VERDE = "..\n" + "-" * 70 + "\nRan 2 tests in 0.012s\n\nOK"  # come lo scrive unittest
LINK = "https://github.com/copia/actions/runs/7"
STILE = "python -m ruff check ."


def git(cartella, *argomenti):
    fatto = subprocess.run(["git", "-C", str(cartella), "-c", "user.name=p", "-c", "user.email=p@example.invalid",
                            "-c", "commit.gpgsign=false", *argomenti], capture_output=True, text=True, check=True)
    return fatto.stdout.strip()


class Lettura(unittest.TestCase):
    def test_riconosce_i_controlli_del_giro(self):
        for comando, atteso in {
            "python3 -m unittest discover -s tests": [("suite", "")],
            "SUITE_COMPLETA=1 .venv/bin/python -m tools.load_guard run suite -- python -m unittest discover": [("suite", "")],
            "python -m unittest -v tests.test_b tests/test_a.py 2>&1 | tail -5": [("prova", "tests.test_a"), ("prova", "tests.test_b")],
            "ruff check . && python -m mypy tools orchestrator.py model_gateway.py": [("stile", ""), ("tipi", "")],
            "timeout 600 python -m tools.sonar_copertura righe origin/sviluppo": [("righe", "origin/sviluppo")],
            "python -m tools.controlli_pubblici pr ai/l1-prova sviluppo": [("giro", "ai/l1-prova")],
            "python -m tools.prove_di_regola\n": [("regola", "")],
        }.items():
            with self.subTest(comando=comando):
                self.assertEqual(g.leggi(comando, "/x")[1], atteso)

    def test_cartella_e_motivo(self):
        self.assertEqual(g.leggi("cd work/a && RIFARE='prova ballerina' ruff check .", "/x"),
                         ("/x/work/a", [("stile", "")], "prova ballerina"))

    def test_quello_che_non_capisce_passa(self):
        for comando in ("", None, "git status", "ruff check tools", "ruff check . --fix", "python -m unittest tests.test_a.Classe",
                        "python -m unittest", "python -m unittest $PROVE", "echo $(ruff check .)", "ruff check . > esito.txt",
                        "ruff check . | grep errore", "ruff check . | grep x ; ls", "ruff check . || true", "ruff check . 'x",
                        "FOO=1 ruff check .", "ls; ruff check .", "python -m tools.load_guard run suite --", "cd a b && ruff check .",
                        "python -m tools.controlli_pubblici base sviluppo", "RIFARE=x", "cd ruff", "python ruff.py"):
            with self.subTest(comando=comando):
                self.assertIsNone(g.leggi(comando, "/x"))


class ConLaCasa(unittest.TestCase):
    """Una casa piccola con un GitHub finto sul disco: `origin` è un git vero, `gh` è una funzione."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.base = Path(cartella.name).resolve()
        self.origine, self.casa = self.base / "origine.git", self.base / "casa"
        ambiente = mock.patch.dict(os.environ, {"HOOK_STATO": str(self.base / "stato"), "GIT_CONFIG_GLOBAL": os.devnull})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        subprocess.run(["git", "init", "-q", "--bare", str(self.origine)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "sviluppo", str(self.casa)], check=True)
        git(self.casa, "remote", "add", "origin", str(self.origine))
        self.scrivi("tools/orologio.py", "import sys\nsys.platform\n")
        self.scrivi("tests/test_uguale.py", "from tools import conti\n")
        self.scrivi("tests/test_mac.py", "sistema = 'darwin'\n")
        self.scrivi("tests/test_attrezzo.py", "from tools import conti, orologio as o\n")
        self.salva("inizio")
        git(self.casa, "push", "-q", "origin", "sviluppo")
        git(self.casa, "checkout", "-q", "-b", "ai/l1-prova")
        self.scrivi("tools/conti.py", "uno = 1\n")
        self.salva("lavoro")
        git(self.casa, "push", "-q", "origin", "ai/l1-prova")
        self.giro = {"id": 7, "name": "CI", "head_branch": TESTATA, "event": "pull_request", "conclusion": "success",
                     "created_at": "2099-01-01T00:00:00Z", "head_sha": "a" * 40, "html_url": LINK}
        self.copia = {nome: self.impronta(nome) for nome in git(self.casa, "ls-files").splitlines()}
        self.domande = []
        self.sistema = "Linux"
        for nome, finto in (("_api", self.api), ("RADICE", self.casa)):
            pezza = mock.patch.object(g, nome, finto)
            pezza.start()
            self.addCleanup(pezza.stop)
        pezza = mock.patch.object(g.platform, "system", lambda: self.sistema)
        pezza.start()
        self.addCleanup(pezza.stop)

    def scrivi(self, nome, testo):
        (self.casa / nome).parent.mkdir(parents=True, exist_ok=True)
        (self.casa / nome).write_text(testo, encoding="utf-8")

    def salva(self, messaggio):
        git(self.casa, "add", "-A")
        git(self.casa, "commit", "-q", "-m", messaggio)

    def impronta(self, nome):
        dati = (self.casa / nome).read_bytes()
        return hashlib.sha1(b"blob %d\0" % len(dati) + dati, usedforsecurity=False).hexdigest()

    def api(self, percorso):
        self.domande.append(percorso)
        if percorso.startswith("actions/runs"):
            return {"workflow_runs": [self.giro] if self.giro else []}
        return {"truncated": False, "tree": [{"path": nome, "sha": sha, "type": "blob"} for nome, sha in self.copia.items()]}

    def prima(self, comando, uso="u1"):
        return g.da_evento({"hook_event_name": "PreToolUse", "cwd": str(self.casa), "tool_use_id": uso,
                            "tool_input": {"command": comando}})

    def dopo(self, comando, uscita, uso="u1", **altro):
        return g.da_evento({"hook_event_name": "PostToolUse", "cwd": str(self.casa), "tool_use_id": uso,
                            "tool_input": {"command": comando}, "tool_response": {"stdout": uscita, "stderr": "", **altro}})

    def segni(self):
        return sorted(riga.split("/", 3)[3] for riga in git(self.origine, "for-each-ref", "--format=%(refname)", g.SEGNI).splitlines())

    def altro_computer(self, sistema):
        """Un secondo computer: stesso GitHub, nessun ricordo sul disco."""
        self.sistema = sistema
        os.environ["HOOK_STATO"] = str(self.base / f"stato-{sistema}-{time.monotonic_ns()}")


class GiroPubblico(ConLaCasa):
    def test_giro_verde_sullo_stesso_codice_ferma_con_il_link(self):
        for comando in (STILE, "python -m unittest discover", "python -m unittest tests.test_uguale tests.test_mac",
                        "mypy tools orchestrator.py model_gateway.py", "python -m tools.sonar_copertura righe sviluppo"):
            with self.subTest(comando=comando):
                azione, motivo = self.prima(comando)
                self.assertEqual(azione, "blocca")
                self.assertIn(LINK, motivo)

    def test_la_risposta_si_ricorda(self):
        self.prima(STILE)
        quante = len(self.domande)
        self.prima(STILE)
        self.assertEqual(len(self.domande), quante)

    def test_in_ogni_dubbio_passa(self):
        def rosso():
            self.giro["conclusion"] = "failure"

        def vecchio():
            self.giro["created_at"] = "2001-01-01T00:00:00Z"

        def nessuno():
            self.giro = None

        def altri_file():
            self.copia["tools/conti.py"] = "b" * 40

        def niente_di_mio():
            del self.copia["tools/conti.py"]

        def altro_ramo():
            git(self.casa, "checkout", "-q", "-b", "prova")
            git(self.casa, "push", "-q", "origin", "prova")

        def non_salvato():
            self.scrivi("nuovo.txt", "x")

        def nuovo_nascosto():
            git(self.casa, "config", "status.showUntrackedFiles", "no")
            self.scrivi("nuovo.txt", "x")

        def cambiato_nascosto():
            git(self.casa, "update-index", "--skip-worktree", "tools/conti.py")
            self.scrivi("tools/conti.py", "rotto(\n")

        def altro_progetto():
            pezza = mock.patch.object(g, "RADICE", self.origine)
            pezza.start()
            self.addCleanup(pezza.stop)

        def non_spinto():
            self.scrivi("nuovo.txt", "x")
            self.salva("ancora")

        def sviluppo_avanti():
            git(self.casa, "checkout", "-q", "sviluppo")
            self.scrivi("altro.txt", "x")
            self.salva("di un altro")
            git(self.casa, "push", "-q", "origin", "sviluppo")
            git(self.casa, "checkout", "-q", "ai/l1-prova")

        def rete_giu():
            pezza = mock.patch.object(g, "_api", side_effect=OSError)
            pezza.start()
            self.addCleanup(pezza.stop)

        def github_sparito():
            git(self.casa, "remote", "set-url", "origin", str(self.base / "non-c-e"))

        for guasto in (rosso, vecchio, nessuno, altri_file, niente_di_mio, altro_ramo, non_salvato, nuovo_nascosto,
                       cambiato_nascosto, altro_progetto, non_spinto, sviluppo_avanti, rete_giu,
                       github_sparito):
            with self.subTest(guasto=guasto.__name__):
                self.doCleanups()
                self.setUp()
                guasto()
                self.assertIsNone(self.prima(STILE))

    def test_sviluppo_avanti_senza_file_nuovi_e_lo_stesso_codice(self):
        """La promozione muove `sviluppo` con un salvataggio che non cambia nessun file."""
        git(self.casa, "checkout", "-q", "sviluppo")
        git(self.casa, "commit", "-q", "--allow-empty", "-m", "promozione")
        git(self.casa, "push", "-q", "origin", "sviluppo")
        git(self.casa, "checkout", "-q", "ai/l1-prova")
        self.assertIsNotNone(self.prima(STILE))

    def test_quello_che_il_giro_non_fa_passa(self):
        self.copia.pop("tests/test_uguale.py")
        for comando in ("python -m tools.prove_di_regola", "python -m tools.sonar_copertura righe HEAD",
                        "python -m tools.sonar_copertura righe non-esiste", "python -m unittest tests.test_uguale",
                        f"{STILE} && python -m tools.prove_di_regola"):
            with self.subTest(comando=comando):
                self.assertIsNone(self.prima(comando))

    def test_il_giro_non_si_rilancia_se_il_foglietto_del_verde_c_e(self):
        comando = "python -m tools.controlli_pubblici pr ai/l1-prova sviluppo"
        self.assertIsNone(self.prima(comando))  # senza foglietto deve poter leggere il verde
        foglietto = self.casa / "runs" / "verde-pubblico" / "l1-prova.ok"
        (self.casa / ".git" / "info" / "exclude").write_text("runs/\n", encoding="utf-8")
        foglietto.parent.mkdir(parents=True)
        foglietto.write_text(git(self.casa, "rev-parse", "HEAD"), encoding="utf-8")
        self.assertIn("il giro pubblico", self.prima(comando)[1])
        self.assertIsNone(self.prima("python -m tools.controlli_pubblici pr ai/altro sviluppo"))

    def test_sul_mac_si_rifa_solo_cio_che_cambia(self):
        self.sistema = "Darwin"
        self.assertIsNotNone(self.prima("python -m unittest tests.test_uguale"))
        self.assertIsNotNone(self.prima("python -m unittest discover"))
        self.assertIsNone(self.prima("python -m unittest tests.test_mac"))
        self.assertIsNone(self.prima("python -m unittest tests.test_attrezzo"))
        self.assertEqual(g.elenco(self.casa), ["tests.test_attrezzo", "tests.test_mac"])

    def test_chi_ha_un_motivo_passa_e_resta_nel_diario(self):
        self.assertIsNone(self.prima(f"RIFARE='prova ballerina' {STILE}"))
        self.assertIn("prova ballerina", (self.base / "stato" / "gia-fatto" / "diario.txt").read_text(encoding="utf-8"))
        self.assertIsNotNone(self.prima(f"RIFARE= {STILE}"))

    def test_fuori_dalla_casa_passa(self):
        self.assertIsNone(self.prima(f"cd tools && {STILE}"))
        self.assertIsNone(self.prima(f"cd /non-c-e && {STILE}"))


class AltriComputer(ConLaCasa):
    def setUp(self):
        super().setUp()
        self.giro = None

    def fatto(self, comando, uscita, **altro):
        self.assertIsNone(self.prima(comando))
        self.assertIsNone(self.dopo(comando, uscita, **altro))

    def test_un_verde_ferma_qui_e_sugli_altri(self):
        self.fatto(STILE, "All checks passed!\n")
        self.assertIn("su questo computer (Linux)", self.prima(STILE)[1])
        self.assertEqual(len(self.segni()), 1)
        self.altro_computer("Darwin")
        self.assertIn("su un altro computer (Linux)", self.prima(STILE)[1])

    def test_mac_e_linux(self):
        self.sistema = "Darwin"
        for comando in ("python -m unittest tests.test_uguale tests.test_mac", "python -m tools.prove_di_regola"):
            self.fatto(comando, f"{VERDE}\n")
        self.altro_computer("Linux")
        self.assertIn("(Mac)", self.prima("python -m unittest tests.test_uguale")[1])
        self.assertIsNone(self.prima("python -m unittest tests.test_mac"))
        self.assertIsNone(self.prima("python -m tools.prove_di_regola"))
        self.altro_computer("Darwin")
        self.assertIsNotNone(self.prima("python -m unittest tests.test_mac"))
        self.assertIsNotNone(self.prima("python -m tools.prove_di_regola"))

    def test_la_suite_vale_per_le_prove_che_non_si_saltano(self):
        self.scrivi("tests/test_salta.py", "@unittest.skipUnless(programma, 'manca')\n")
        self.scrivi("tests/aiuto.py", "raise unittest.SkipTest\n")
        self.scrivi("tests/test_salta_da_un_aiuto.py", "from tests import aiuto\n")
        self.scrivi("tests/test_salta_su_piu_righe.py", "from . import (\n    altro,\n    aiuto as a,\n)\n")
        self.salva("prove che si saltano")
        self.fatto("python -m unittest discover", f"{VERDE} (skipped=3)\n")
        self.assertIsNotNone(self.prima("python -m unittest tests.test_uguale"))
        for nome in ("test_salta", "test_salta_da_un_aiuto", "test_salta_su_piu_righe"):
            with self.subTest(nome=nome):
                self.assertIsNone(self.prima(f"python -m unittest tests.{nome}"))
                self.assertIn(f"tests.{nome}", g.elenco(self.casa))
        self.fatto("python -m unittest tests.test_salta", f"{VERDE}\n")  # da sola e senza salti: fatta davvero
        self.assertIsNotNone(self.prima("python -m unittest tests.test_salta"))

    def test_dal_giro_pubblico_le_prove_che_si_saltano_non_sono_fatte(self):
        self.scrivi("tests/test_salta.py", "self.skipTest('manca Chrome')\n")
        self.salva("prova che si salta")
        git(self.casa, "push", "-q", "origin", "ai/l1-prova")
        self.copia["tests/test_salta.py"] = self.impronta("tests/test_salta.py")
        self.giro = {"id": 7, "head_branch": TESTATA, "event": "pull_request", "conclusion": "success",
                     "created_at": "2099-01-01T00:00:00Z", "head_sha": "a" * 40, "html_url": LINK}
        self.assertIsNotNone(self.prima("python -m unittest tests.test_uguale"))
        self.assertIsNone(self.prima("python -m unittest tests.test_salta"))

    def test_senza_un_verde_chiaro_niente_segno(self):
        prove = "python -m unittest tests.test_uguale"
        for comando, uscita, altro in (
                (STILE, "Found 1 error.", {}), (prove, f"{VERDE} (skipped=1)", {}), (prove, "OK\n", {}),
                (prove, f"{VERDE}\nFAILED (failures=1)\n", {}),
                (f"{prove} 2>&1 | head -20", VERDE, {}), (prove, "OK\nFAIL: test_x\n", {}),
                (STILE, "All checks passed!", {"interrupted": True}), (STILE, "", {"backgroundTaskId": "b1"}),
                (f"{STILE} && {prove}", f"All checks passed!\n{VERDE}\n", {}), (f"{STILE}; {STILE}", "All checks passed!", {}),
                ("python -m tools.controlli_pubblici pr ai/l1-prova sviluppo", "True", {}), ("ls", "OK", {})):
            with self.subTest(comando=comando, uscita=uscita):
                self.fatto(comando, uscita, **altro)
        self.assertIsNone(g.da_evento({"hook_event_name": "PostToolUse", "cwd": str(self.casa), "tool_response": "OK",
                                       "tool_input": {"command": STILE}}))
        self.assertEqual(self.segni(), [])

    def test_un_ok_stampato_da_una_prova_rossa_non_e_un_verde(self):
        """Una prova vera, lanciata davvero: Python scrive le stampe alla fine, dopo «FAILED»."""
        self.scrivi("tests/__init__.py", "")
        self.scrivi("tests/test_rossa.py", "import unittest\n\n\nclass R(unittest.TestCase):\n    def test_r(self):\n"
                                           "        print('OK')\n        self.fail('no')\n")
        self.salva("prova rossa")
        ambiente = {nome: valore for nome, valore in os.environ.items() if nome != "PYTHONUNBUFFERED"}
        fatto = subprocess.run([sys.executable, "-B", "-m", "unittest", "tests.test_rossa"], cwd=self.casa, env=ambiente,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
        self.assertEqual((fatto.returncode, fatto.stdout.splitlines()[-1]), (1, "OK"))
        self.fatto("python -m unittest tests.test_rossa 2>&1 | tail -5", "\n".join(fatto.stdout.splitlines()[-5:]))
        self.assertEqual(self.segni(), [])

    def test_gli_altri_verdi(self):
        for comando, uscita, segno in (
                ("mypy tools orchestrator.py model_gateway.py", "nota\nSuccess: no issues found in 399 source files\n", "tipi"),
                ("python -m tools.sonar_copertura righe sviluppo", "Sonar: copertura e sicurezza non peggiorano.\n", "righe-")):
            with self.subTest(comando=comando):
                self.fatto(comando, uscita)
                self.assertTrue(any(segno in nome for nome in self.segni()))

    def test_codice_cambiato_mentre_girava(self):
        self.prima(STILE)
        self.scrivi("tools/conti.py", "due = 2\n")
        self.salva("durante")
        self.dopo(STILE, "All checks passed!")
        self.assertEqual(self.segni(), [])
        self.scrivi("tools/conti.py", "tre = 3\n")
        self.dopo(STILE, "All checks passed!")
        self.assertEqual(self.segni(), [])

    def test_senza_permesso_di_scrivere_resta_il_segno_sul_computer(self):
        git(self.casa, "remote", "set-url", "origin", str(self.base / "non-c-e"))
        self.fatto(STILE, "All checks passed!")
        self.assertIsNotNone(self.prima(STILE))

    def test_i_ricordi_vecchi_si_buttano(self):
        g._ricorda("vecchio", {"a": 1})
        percorso = g._cartella_ricordi() / "vecchio.json"
        os.utime(percorso, (1, 1))
        self.assertIsNone(g._ricordo("vecchio"))
        g._ricorda("nuovo", {"a": 1})
        self.assertFalse(percorso.exists())


class Programma(unittest.TestCase):
    def lancia(self, *argomenti, ingresso=""):
        with (mock.patch.object(sys, "argv", [str(GUARDIANO), *argomenti]), mock.patch.object(sys, "stdin", io.StringIO(ingresso)),
              contextlib.redirect_stdout(io.StringIO()) as uscita, contextlib.suppress(SystemExit)):
            runpy.run_path(str(GUARDIANO), run_name="__main__")
        return uscita.getvalue()

    def test_le_due_strade(self):
        elenco = self.lancia("elenco").splitlines()
        for nome in ("test_recinto", "test_etichetta_telegram", "test_render_check"):
            self.assertIn(f"tests.{nome}", elenco)
        self.assertEqual(self.lancia(ingresso=json.dumps({"tool_input": {"command": "ls"}})), "")

    def test_carica_solo_file_protetti(self):
        """Un guardiano gira fuori dal recinto: niente codice che un lavoro può cambiare da solo."""
        codice = ("import sys; sys.path.insert(0, sys.argv[1]); from tools.hooks import gia_fatto; from tools import pubblico_giro; "
                  "print(*(m for m in sys.modules if m.startswith('tools.')))")
        fatto = subprocess.run([sys.executable, "-c", codice, str(g.RADICE)], capture_output=True, text=True, check=True)
        file = [f"{nome.replace('.', '/')}.py" for nome in fatto.stdout.split() if (g.RADICE / f"{nome.replace('.', '/')}.py").is_file()]
        self.assertIn("tools/pubblico_giro.py", file)
        self.assertEqual([nome for nome in file if not workspace.check_path(nome, workspace.DEFAULT_PROTECTED)], [])
        self.assertEqual(re.findall(r"^\s*from tools import (.+?)(?:  #|$)", GUARDIANO.read_text(encoding="utf-8"), re.MULTILINE),
                         ["pubblico_giro"])

    def test_nessun_attrezzo_usa_i_segni_per_decidere(self):
        """Un segno lo può scrivere chiunque possa spingere: vale solo come consiglio, mai per unire."""
        usano = [file.relative_to(g.RADICE).as_posix() for file in (g.RADICE / "tools").rglob("*")
                 if file.suffix in (".py", ".sh") and "refs/gia-fatto" in file.read_text(encoding="utf-8")]
        self.assertEqual(usano, ["tools/hooks/gia_fatto.py"])


class Pezzi(unittest.TestCase):
    def test_il_ramo_gemello_e_quello_dei_controlli_pubblici(self):
        self.assertEqual(controlli_pubblici.ramo_copia("ai/l1-prova"), TESTATA)

    def test_impronta_dopo_la_pulizia(self):
        def pulisci(_nome, testo):
            return testo.replace("a", "b")
        for dati, atteso in ((b"aa", b"bb"), (b"a\0", b"a\0"), (b"a\xff", b"a\xff")):
            with self.subTest(dati=dati):
                self.assertEqual(g._impronta("x", dati, pulisci),
                                 hashlib.sha1(b"blob %d\0" % len(atteso) + atteso, usedforsecurity=False).hexdigest())

    def test_git_che_non_risponde_e_un_dubbio(self):
        with mock.patch.object(g.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 8)), self.assertRaises(ValueError):
            g._git(".", "status")

    def test_api(self):
        with mock.patch.object(g.subprocess, "run", return_value=SimpleNamespace(stdout='{"a": 1}')) as run:
            self.assertEqual(g._api("x"), {"a": 1})
        self.assertEqual(run.call_args.kwargs["timeout"], g.ATTESA_RETE)


if __name__ == "__main__":
    unittest.main()
