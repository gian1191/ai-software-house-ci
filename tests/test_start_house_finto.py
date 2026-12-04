"""Prove di start_house con servizi finti: nessun database, rete o modello vero."""
import argparse
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout, ExitStack
from pathlib import Path
from unittest import mock

import start_house as sh


def config():
    return {"project": {"name": "Demo"}, "workflow": {"mode": "sviluppo"}, "mobile": {"enabled": False, "appium_url": "http://a"},
            "models": {"anthropic": {"enabled": True}, "claude_code": {"enabled": True}, "chain": ["m1", "m2"]}}


class Risposta:
    def __init__(self, dati=None):
        self.dati = dati or {}

    def raise_for_status(self):
        pass

    def json(self):
        return self.dati


class ControlliTest(unittest.TestCase):
    def test_postgres(self):
        conn = mock.MagicMock()
        conn.__enter__.return_value.execute.return_value.fetchone.return_value = ("16.1",)
        with mock.patch.object(sh.psycopg, "connect", return_value=conn), mock.patch.object(sh, "database_url", return_value="x"):
            self.assertEqual(sh.check_postgres(), "PostgreSQL 16.1")

    def test_chromadb(self):
        with mock.patch.object(sh.requests, "get", return_value=Risposta()) as get, \
                mock.patch.dict(sh.os.environ, {"CHROMA_URL": "http://c:1"}):
            self.assertEqual(sh.check_chromadb(), "ChromaDB su http://c:1")
        self.assertIn("http://c:1/api/v2/heartbeat", get.call_args[0][0])

    def test_freellmapi_senza_chiave(self):
        with mock.patch.dict(sh.os.environ, {"FREELLMAPI_API_KEY": ""}):
            with self.assertRaises(RuntimeError):
                sh.check_freellmapi(config())

    def test_freellmapi_modelli_pronti_e_mancanti(self):
        import model_gateway
        modelli = Risposta({"data": [{"id": "m1", "available": True}, {"id": "m2", "available": False}]})
        with mock.patch.dict(sh.os.environ, {"FREELLMAPI_API_KEY": "k"}), \
                mock.patch.object(sh.requests, "get", return_value=modelli), \
                mock.patch.object(model_gateway, "configure"), \
                mock.patch.object(model_gateway, "MODEL_CHAIN", ["m1", "m2"]), \
                mock.patch.object(model_gateway, "is_claude", return_value=False), \
                mock.patch.object(model_gateway, "is_claude_code", return_value=False):
            testo = sh.check_freellmapi(config())
        self.assertIn("1/2 modelli pronti", testo)
        self.assertIn("non disponibili: m2", testo)

    def test_freellmapi_nessun_modello(self):
        import model_gateway
        with mock.patch.dict(sh.os.environ, {"FREELLMAPI_API_KEY": "k"}), \
                mock.patch.object(sh.requests, "get", return_value=Risposta({"data": []})), \
                mock.patch.object(model_gateway, "configure"), \
                mock.patch.object(model_gateway, "MODEL_CHAIN", ["m1"]), \
                mock.patch.object(model_gateway, "is_claude", return_value=False), \
                mock.patch.object(model_gateway, "is_claude_code", return_value=False):
            with self.assertRaises(RuntimeError):
                sh.check_freellmapi(config())

    def test_claude(self):
        import model_gateway
        with mock.patch.object(model_gateway, "configure"), mock.patch.object(model_gateway, "claude_ready", return_value="manca la chiave"):
            self.assertIn("solo modelli gratuiti", sh.check_claude(config()))
        cfg = config()
        cfg["models"]["anthropic"] = {"model": "sonnet", "roles": ["dev"], "budget_usd": 5}
        with mock.patch.object(model_gateway, "configure"), mock.patch.object(model_gateway, "claude_ready", return_value=None):
            self.assertIn("A PAGAMENTO attivo: sonnet per dev, budget 5$", sh.check_claude(cfg))
            with mock.patch.dict("sys.modules", {"anthropic": None}):
                self.assertIn("manca il pacchetto anthropic", sh.check_claude(cfg))

    def test_claude_code(self):
        import model_gateway
        cfg = config()
        cfg["models"]["claude_code"] = {"model": "opus", "roles": []}
        with mock.patch.object(model_gateway, "configure"):
            with mock.patch.object(model_gateway, "claude_code_ready", return_value="spento"):
                self.assertIn("non in uso (spento)", sh.check_claude_code(cfg))
            with mock.patch.object(model_gateway, "claude_code_ready", return_value=None), \
                    mock.patch.object(model_gateway, "claude_code_command", return_value="claude"):
                dentro = subprocess.CompletedProcess([], 0, json.dumps({"loggedIn": True}), "")
                with mock.patch.object(sh.subprocess, "run", return_value=dentro):
                    self.assertIn("Abbonamento Claude attivo: opus per nessun ruolo", sh.check_claude_code(cfg))
                fuori = subprocess.CompletedProcess([], 0, "non json", "")
                with mock.patch.object(sh.subprocess, "run", return_value=fuori):
                    self.assertIn("non è collegato", sh.check_claude_code(cfg))

    def test_appium(self):
        with mock.patch.object(sh.requests, "get", return_value=Risposta()):
            self.assertEqual(sh.check_appium(config()["mobile"] and config()), "Appium su http://a")


class ArgvSfondoTest(unittest.TestCase):
    def test_tutte_le_opzioni_passano(self):
        args = argparse.Namespace(project_path=Path("/p"), task="t", thread_id="i", thread_claude="c", claude="opus",
                                  claude_ruoli="dev", free=True, ricerca=True, sviluppo=True, claude_login=True, clean=True)
        argv = sh.background_argv(args)
        for voce in ("--project-path", "--task", "--thread-id", "--thread-claude", "--claude", "--claude-ruoli", "--free",
                     "--ricerca", "--sviluppo", "--claude-login", "--clean"):
            self.assertIn(voce, argv)


class PreflightTest(unittest.TestCase):
    def corri(self, controlli_ok=True, mobile=False):
        cfg = config()
        cfg["mobile"]["enabled"] = mobile
        def esito(nome):
            if controlli_ok:
                return lambda *_a: nome
            raise RuntimeError("giù")
        patch = [mock.patch.object(sh, n, side_effect=(lambda *_a, n=n: n) if controlli_ok else RuntimeError("giù"))
                 for n in ("check_postgres", "check_chromadb", "check_freellmapi", "check_claude", "check_claude_code", "check_appium")]
        buf = io.StringIO()
        with ExitStack() as pila, redirect_stdout(buf):
            for p in patch:
                pila.enter_context(p)
            return sh.preflight(cfg), buf.getvalue()

    def test_tutto_pronto(self):
        ok, testo = self.corri(True, mobile=True)
        self.assertTrue(ok)
        self.assertIn("check_appium", testo)

    def test_servizi_giu(self):
        ok, testo = self.corri(False)
        self.assertFalse(ok)
        self.assertIn("❌ PostgreSQL: giù", testo)


class ScelteTest(unittest.TestCase):
    def test_solo_gratuiti(self):
        cfg = config()
        sh.apply_model_choice(cfg, None, "*", True)
        self.assertFalse(cfg["models"]["anthropic"]["enabled"])
        self.assertFalse(cfg["models"]["claude_code"]["enabled"])

    def test_claude_per_la_sessione(self):
        import model_gateway
        cfg = config()
        with mock.patch.object(model_gateway, "clear_cooldowns") as svuota:
            sh.apply_model_choice(cfg, "opus", "dev, qa,", False)
        self.assertEqual(cfg["models"]["claude_code"]["roles"], ["dev", "qa"])
        self.assertEqual(cfg["models"]["claude_code"]["model"], "opus")
        svuota.assert_called_once()

    def test_nessuna_scelta_non_cambia_nulla(self):
        cfg = config()
        sh.apply_model_choice(cfg, None, "*", False)
        self.assertEqual(cfg, config())


class Uscita(io.StringIO):
    def reconfigure(self, **_k):
        pass


class MainTest(unittest.TestCase):
    def corri(self, argv, **patch):
        buf = Uscita()
        with ExitStack() as pila, redirect_stdout(buf):
            pila.enter_context(mock.patch.object(sh.sys, "argv", ["start_house.py", *argv]))
            for nome, valore in patch.items():
                pila.enter_context(mock.patch.object(sh, nome, **valore))
            try:
                sh.main()
            except SystemExit as uscita:
                return uscita.code, buf.getvalue()
        return None, buf.getvalue()

    def test_pulizia_sessioni(self):
        codice, testo = self.corri(["--clean"], clean_sessions={"return_value": ["a", "b"]})
        self.assertIsNone(codice)
        self.assertIn("2 sessioni pulite", testo)

    def test_progetto_obbligatorio(self):
        with mock.patch.object(sh.sys, "stderr", io.StringIO()):
            codice, _ = self.corri(["--task", "x"])
        self.assertEqual(codice, 2)

    def test_cartella_inesistente(self):
        codice, _ = self.corri(["--project-path", "/non/esiste", "--task", "x"])
        self.assertIn("Cartella non trovata", str(codice))

    def test_serve_task_o_sessione(self):
        with tempfile.TemporaryDirectory() as d:
            codice, _ = self.corri(["--project-path", d], project_config={"new": mock.MagicMock(ensure_config=lambda p: None)})
        self.assertIn("Indica --task", str(codice))

    def test_login_senza_claude_code(self):
        import model_gateway
        with mock.patch.object(model_gateway, "claude_code_command", return_value=None):
            codice, _ = self.corri(["--claude-login"])
        self.assertIn("Claude Code non trovato", str(codice))

    def test_login_lancia_il_comando(self):
        import model_gateway
        with mock.patch.object(model_gateway, "claude_code_command", return_value="claude"), \
                mock.patch.object(sh.subprocess, "run", return_value=subprocess.CompletedProcess([], 3)) as run:
            codice, _ = self.corri(["--claude-login"])
        self.assertEqual(codice, 3)
        self.assertEqual(run.call_args[0][0], ["claude", "auth", "login", "--claudeai"])

    def test_sfondo_avvia_un_processo_staccato(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(sh, "HOUSE_DIR", Path(d)), \
                mock.patch.object(sh.subprocess, "Popen") as popen:
            popen.return_value.pid = 42
            _, testo = self.corri(["--sfondo", "--project-path", "/p", "--task", "t"])
        self.assertIn("processo 42", testo)
        self.assertNotIn("--sfondo", popen.call_args[0][0])
        self.assertIn("--task", popen.call_args[0][0])

    def lancia(self, final, preflight_ok=True, argv=None):
        fabbrica = mock.MagicMock()
        fabbrica.ensure_config.return_value = {"x": 1}
        fabbrica.summary.return_value = "riassunto"
        with tempfile.TemporaryDirectory() as d:
            return self.corri(argv or ["--project-path", d, "--task", "fai", "--ricerca", "--thread-claude", "t"],
                              project_config={"new": fabbrica}, load_config={"return_value": config()},
                              preflight={"return_value": preflight_ok}, run={"return_value": final})

    def test_sessione_approvata(self):
        codice, testo = self.lancia({"approved": True})
        self.assertEqual(codice, 0)
        self.assertIn("🧵 Sessione: Demo-", testo)
        self.assertIn("Creato", testo)

    def test_sessione_non_approvata_o_interrotta(self):
        self.assertEqual(self.lancia({"approved": False})[0], 1)
        self.assertEqual(self.lancia({"approved": True, "interrupted": True})[0], 1)

    def test_servizi_non_pronti(self):
        codice, _ = self.lancia({}, preflight_ok=False)
        self.assertIn("Servizi non pronti", str(codice))

    def test_ripresa_di_sessione(self):
        with tempfile.TemporaryDirectory() as d:
            fabbrica = mock.MagicMock()
            fabbrica.ensure_config.return_value = None
            codice, testo = self.corri(["--project-path", d, "--thread-id", "S-1"], project_config={"new": fabbrica},
                                       load_config={"return_value": config()}, preflight={"return_value": True},
                                       run={"return_value": {"approved": True}})
        self.assertEqual(codice, 0)
        self.assertIn("(ripresa)", testo)


if __name__ == "__main__":
    unittest.main()
