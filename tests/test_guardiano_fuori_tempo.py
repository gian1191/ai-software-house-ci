# prova-di-regola
"""Ordine G52c: un guardiano che ci mette troppo ferma il comando, non lo lascia passare.

Per Claude Code un guardiano scaduto è un «sì»: il comando parte. Qui si controllano le due difese dei guardiani che
proteggono (quelli con `comune.esegui(da_evento, nel_dubbio="blocca")`):
1. l'orologio di `tools/hooks/comune.py`: dopo SECONDI il guardiano esce con 2 e una frase semplice, anche se è
   fermo in un conto senza pause, e il tempo non si allunga da fuori;
2. il foglio `.claude/settings.json` (e il suo esempio): tempo massimo scritto, corto e più lungo dell'orologio, e
   `"onFailure": "block"`. I guardiani che danno solo consigli non hanno né l'uno né l'altro.
"""
import ast
import copy
import io
import itertools
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import warnings
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hook_come_processo import RADICE, interpreti  # noqa: E402

sys.path.insert(0, str(RADICE / "tools" / "hooks"))
import comune  # noqa: E402

HOOKS = RADICE / "tools" / "hooks"
FOGLI = (".claude/settings.json", "tools/hooks/settings.esempio.json")
TEMPO_MASSIMO = 30  # secondi: più di così, nel foglio, non è «corto»
EVENTO = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "timeout": 999, "SECONDI": 999,
                     "tool_input": {"command": "echo ciao", "timeout": 999}})

# Con un altro filo acceso (le prove lanciate tutte insieme) Python 3.12+ avvisa che `os.fork` è rischioso: non è il
# guardiano che scrive. Si spegne solo quell'avviso: qualunque altra lettera su stderr resta e fa rossa la prova.
AVVISO_FORK = r".*multi-threaded, use of fork\(\)"

# Quattro modi di non finire mai. «conto» sta dentro una sola istruzione scritta in C: Python non riprende mai la mano.
SENZA_FINE = {
    "giro": "while True:\n        pass",
    "conto": "sum(itertools.repeat(0))",
    "sonno": "time.sleep(600)",
    "testardo": ("signal.signal(signal.SIGALRM, signal.SIG_IGN)\n    signal.signal(signal.SIGTERM, signal.SIG_IGN)\n    while True:\n        try:\n"
                 "            time.sleep(600)\n        except BaseException:\n            pass"),
}
GUARDIANO_FINTO = """import itertools, os, signal, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune


def da_evento(_evento):
    with open(os.path.abspath(__file__) + ".pid", "w") as f:
        f.write(str(os.getpid()))
    {corpo}


comune.esegui(da_evento, nel_dubbio="{modo}")
"""


def proteggono():
    """I guardiani che nel codice, se qualcosa va storto, fermano."""
    return {p.stem for p in HOOKS.glob("*.py") if 'nel_dubbio="blocca"' in p.read_text(encoding="utf-8")}


def voci(foglio):
    for evento, gruppi in foglio["hooks"].items():
        for gruppo in gruppi:
            for voce in gruppo["hooks"]:
                yield evento, re.search(r"tools/hooks/(\w+)\.py", voce["command"]).group(1), voce


def problemi(foglio, nomi):
    """Le voci del foglio che lasciano una porta aperta, o che danno a un consiglio il potere di fermare."""
    trovati = []
    for evento, nome, voce in voci(foglio):
        tempo = voce.get("timeout")
        if nome not in nomi:
            if "onFailure" in voce or "timeout" in voce:
                trovati.append(f"{nome} ({evento}): dà solo consigli e non deve fermare")
            continue
        if type(tempo) is not int or not comune.SECONDI < tempo <= TEMPO_MASSIMO:
            trovati.append(f"{nome} ({evento}): tempo massimo {tempo!r}")
        if voce.get("onFailure") != "block":
            trovati.append(f"{nome} ({evento}): se scade o si rompe non ferma")
    return trovati


def leggi(nome):
    return json.loads((RADICE / nome).read_text(encoding="utf-8"))


def vivo(pid):
    """Vero se il processo gira ancora. Niente `ps`: nel recinto del Mac non può partire."""
    try:
        os.kill(pid, 0)  # non manda niente: chiede solo se c'è
    except OSError:  # non c'è più, oppure quel numero ora è di un processo non nostro
        return False
    stato = Path(f"/proc/{pid}/stat")
    try:  # dove c'è /proc, uno già finito e non ancora raccolto (Z) non conta
        return stato.read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()[0] != "Z"
    except OSError:
        return not Path("/proc/self/stat").exists()


def finisce(pid, secondi):
    """Vero se entro `secondi` il processo non gira più."""
    limite = time.monotonic() + secondi
    while vivo(pid):
        if time.monotonic() > limite:
            return False
        time.sleep(0.1)
    return True


class IlFoglio(unittest.TestCase):
    def test_ogni_guardiano_che_protegge_ha_tempo_e_voce_che_ferma(self):
        nomi = proteggono()
        self.assertGreaterEqual(len(nomi), 8)
        for nome in FOGLI:
            with self.subTest(foglio=nome):
                foglio = leggi(nome)
                self.assertEqual(problemi(foglio, nomi), [])
                self.assertLessEqual(nomi, {n for _e, n, _v in voci(foglio)})

    def test_una_voce_tolta_o_allungata_si_vede(self):
        nomi = proteggono()
        foglio = leggi(FOGLI[0])
        quante = sum(1 for _e, n, _v in voci(foglio) if n in nomi)
        for campo, valore in (("timeout", None), ("timeout", 600), ("timeout", comune.SECONDI), ("timeout", "20"),
                              ("onFailure", None), ("onFailure", "continue")):
            for numero in range(quante):
                rotto = copy.deepcopy(foglio)
                voce = [v for _e, n, v in voci(rotto) if n in nomi][numero]
                voce.pop(campo)
                if valore is not None:
                    voce[campo] = valore
                with self.subTest(campo=campo, valore=valore, numero=numero):
                    self.assertEqual(len(problemi(rotto, nomi)), 1)

    def test_un_consiglio_non_deve_fermare(self):
        for campo, valore in (("onFailure", "block"), ("timeout", 20)):
            foglio = leggi(FOGLI[0])
            voce = next(v for _e, n, v in voci(foglio) if n == "soldi")
            voce[campo] = valore
            with self.subTest(campo=campo):
                self.assertEqual(len(problemi(foglio, proteggono())), 1)


class LOrologio(unittest.TestCase):
    """Guardiani finti che non finiscono, lanciati davvero e tutti insieme: si aspetta una volta sola."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.cartella = Path(cartella.name)
        shutil.copy(HOOKS / "comune.py", self.cartella / "comune.py")

    def avvia(self, nome, corpo, interprete, modo="blocca"):
        file = self.cartella / f"{nome}.py"
        file.write_text(GUARDIANO_FINTO.format(corpo=corpo, modo=modo), encoding="utf-8")
        # da fuori si prova ad allungare: variabili, un file, la sveglia spenta da chi lancia (`trap '' ALRM`)
        (self.cartella / "SECONDI").write_text("999", encoding="utf-8")
        ambiente = {**os.environ, "HOOK_STATO": str(self.cartella), "HOME": str(self.cartella),
                    **dict.fromkeys(("SECONDI", "TIMEOUT", "HOOK_TIMEOUT", "HOOK_SECONDI", "G52C_SECONDI"), "999")}
        processo = subprocess.Popen(["/bin/sh", "-c", 'trap "" ALRM; exec "$0" "$1"', interprete, str(file)],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                    cwd=self.cartella, env=ambiente)
        self.addCleanup(self.chiudi, processo, Path(f"{file}.pid"))
        processo.stdin.write(EVENTO)
        processo.stdin.close()
        processo.stdin = None
        return processo

    def chiudi(self, processo, file_pid):
        """Se l'orologio non va, la prova deve diventare rossa: non restare appesa, né lasciare processi in giro."""
        processo.kill()
        processo.wait(timeout=30)
        processo.stdout.close()
        processo.stderr.close()
        pid = int(file_pid.read_text(encoding="utf-8") or 0) if file_pid.is_file() else 0
        if pid and vivo(pid):
            os.kill(pid, signal.SIGKILL)

    def pid_del_lavoro(self, nome):
        """Il processo che sta giudicando, appena il guardiano finto lo ha scritto."""
        file = self.cartella / f"{nome}.py.pid"
        for _ in range(300):
            if file.is_file() and file.read_text(encoding="utf-8"):
                return int(file.read_text(encoding="utf-8"))
            time.sleep(0.1)
        self.fail(f"{nome}: il guardiano finto non è partito")

    def test_chi_non_finisce_ferma_entro_il_tempo_e_non_lascia_processi(self):
        inizio = time.monotonic()
        lanci = {}
        for numero, interprete in enumerate(interpreti()):
            for forma, corpo in SENZA_FINE.items():
                nome = f"guardiano_{forma}_{numero}"
                lanci[nome] = self.avvia(nome, corpo, interprete)
        orfano = self.avvia("orfano", SENZA_FINE["conto"], sys.executable)
        pid_orfano = self.pid_del_lavoro("orfano")
        orfano.kill()  # come fa Claude Code allo scadere: chi stava giudicando deve spegnersi da solo
        for nome, processo in lanci.items():
            with self.subTest(guardiano=nome):
                resta = max(1, comune.SECONDI + 10 - (time.monotonic() - inizio))
                out, err = processo.communicate(timeout=resta)
                self.assertEqual((processo.returncode, out), (2, ""), err)
                self.assertIn(f"Il guardiano {nome} non ha finito in {comune.SECONDI} secondi", err)
                self.assertIn("spezzalo", err)
                self.assertNotIn("Traceback", err)
                self.assertTrue(finisce(self.pid_del_lavoro(nome), 5), "chi giudicava gira ancora")
        self.assertGreaterEqual(time.monotonic() - inizio, comune.SECONDI)  # non si ferma prima del tempo
        self.assertTrue(finisce(pid_orfano, 10), "il giudizio lasciato solo gira ancora")

    def test_un_guardiano_ucciso_a_meta_ferma(self):
        uscita = self.avvia("ucciso", "os.kill(os.getpid(), signal.SIGKILL)", sys.executable)
        _out, err = uscita.communicate(timeout=30)
        self.assertEqual(uscita.returncode, 2)
        self.assertIn("Il guardiano ucciso non è riuscito a controllare (ChildProcessError)", err)

    def test_un_guardiano_che_esce_da_solo_ferma(self):
        uscita = self.avvia("uscito", "sys.exit(0)", sys.executable)
        _out, err = uscita.communicate(timeout=30)
        self.assertEqual(uscita.returncode, 2)
        self.assertIn("(SystemExit)", err)


class IlTempoEFisso(unittest.TestCase):
    def test_il_tempo_e_un_numero_scritto_una_volta_sola(self):
        albero = ast.parse((HOOKS / "comune.py").read_text(encoding="utf-8"))
        scritture = [n for n in ast.walk(albero) if isinstance(n, ast.Name) and n.id == "SECONDI"
                     and not isinstance(n.ctx, ast.Load)]
        self.assertEqual(len(scritture), 1)
        (valore,) = [n.value for n in albero.body if isinstance(n, ast.Assign) and scritture[0] in n.targets]
        self.assertIsInstance(valore, ast.Constant)
        self.assertIs(type(valore.value), int)
        self.assertTrue(3 <= comune.SECONDI <= 10, "pochi secondi")

    def test_nessun_guardiano_cambia_il_tempo(self):
        for file in HOOKS.glob("*.py"):
            if file.name != "comune.py":
                with self.subTest(file=file.name):
                    self.assertNotRegex(file.read_text(encoding="utf-8"), r"\bSECONDI\b")


class DentroIlProcesso(unittest.TestCase):
    """Gli stessi passi senza aspettare: ogni ramo dell'orologio."""

    def esegui(self, da_evento, nel_dubbio="blocca"):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(EVENTO)), mock.patch.object(sys, "stdout", out), \
                mock.patch.object(sys, "stderr", err), mock.patch.object(sys, "argv", ["finto.py"]), \
                warnings.catch_warnings(), self.assertRaises(SystemExit) as uscita:
            warnings.filterwarnings("ignore", message=AVVISO_FORK, category=DeprecationWarning)
            comune.esegui(da_evento, nel_dubbio=nel_dubbio)
        return uscita.exception.code, out.getvalue(), err.getvalue()

    def test_l_avviso_di_python_sul_fork_non_conta(self):
        basta = threading.Event()
        filo = threading.Thread(target=basta.wait)
        filo.start()
        self.addCleanup(filo.join)
        self.addCleanup(basta.set)
        with warnings.catch_warnings():
            warnings.simplefilter("always")  # acceso come quando gira sotto unittest, con qualunque lanciatore
            self.assertEqual(self.esegui(lambda _e: None), (0, "", ""))

    def test_fuori_tempo(self):
        with mock.patch.object(comune, "SECONDI", 0.2):
            codice, out, err = self.esegui(lambda _e: sum(itertools.repeat(0, 10**10)))
        self.assertEqual((codice, out), (2, ""))
        self.assertIn("Il guardiano finto non ha finito", err)

    def test_una_risposta_a_gocce_non_allunga_il_tempo(self):
        gocciola = "import time\nfor _ in range(40):\n    print('x', end='', flush=True)\n    time.sleep(0.1)"
        with subprocess.Popen([sys.executable, "-c", gocciola], stdout=subprocess.PIPE) as processo:
            with mock.patch.object(comune, "SECONDI", 1):
                self.assertIsNone(comune._leggi(processo.stdout.fileno()))
            processo.kill()

    def test_una_risposta_che_non_si_scrive_ferma(self):
        self.assertEqual(self.esegui(lambda _e: ("blocca", {1, 2}))[0], 2)

    def test_risposta_lunga_e_con_accenti_arriva_intera(self):
        motivo = "perché no \ud800 " * 50_000  # più grande di quanto sta in un tubo
        with mock.patch.object(comune, "print", create=True) as stampa:
            self.assertEqual(self.esegui(lambda _e: ("blocca", motivo))[0], 2)
        self.assertEqual(stampa.call_args.args, (motivo,))

    def test_la_domanda_resta_una_domanda(self):
        codice, out, err = self.esegui(lambda _e: ("chiedi", "sicuro?"))
        self.assertEqual((codice, err), (0, ""))
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_se_il_processo_non_parte_ferma(self):
        with mock.patch.object(comune.os, "fork", side_effect=BlockingIOError):
            self.assertEqual(self.esegui(lambda _e: None)[0], 2)

    def test_i_consigli_non_hanno_orologio(self):
        with mock.patch.object(comune.os, "fork", side_effect=AssertionError("un consiglio non lo usa")):
            self.assertEqual(self.esegui(lambda _e: ("blocca", "no"), "passa"), (2, "", "no\n"))

    def test_chi_giudica_scrive_la_risposta_nel_tubo_e_si_spegne(self):
        for da_evento, atteso in ((lambda _e: None, [0, "", ""]), (lambda _e: 1 / 0, None)):
            lettura, scrittura = os.pipe()
            with mock.patch.object(sys, "stdin", io.StringIO(EVENTO)), mock.patch.object(comune, "signal") as segnali, \
                    mock.patch.object(comune.os, "_exit") as spegne:
                comune._giudica_nel_tubo(da_evento, scrittura)
            with os.fdopen(lettura, "rb") as tubo:
                risposta = json.loads(tubo.read())
            segnali.setitimer.assert_called_once_with(segnali.ITIMER_REAL, comune.SECONDI + 1)
            spegne.assert_called_once_with(0)
            if atteso is None:
                self.assertEqual(risposta[:2], [2, ""])
                self.assertIn("ZeroDivisionError", risposta[2])
            else:
                self.assertEqual(risposta, atteso)

    def test_dopo_la_divisione_il_figlio_chiude_la_lettura_e_giudica(self):
        def giudica(_da_evento, scrittura):
            os.write(scrittura, b'[0, "", "dal figlio"]')

        with mock.patch.object(comune.os, "fork", return_value=0), mock.patch.object(comune.os, "kill"), \
                mock.patch.object(comune.os, "waitpid"), mock.patch.object(comune.os, "close") as chiude, \
                mock.patch.object(comune, "_giudica_nel_tubo", side_effect=giudica), \
                mock.patch.object(comune, "_leggi", return_value=b'[0, "", "dal figlio"]'):
            self.assertEqual(comune._entro_il_tempo(None), [0, "", "dal figlio"])
        for chiamata in {c.args[0] for c in chiude.call_args_list}:
            os.close(chiamata)

    def test_segnali_gia_raccolti_da_chi_lancia(self):
        """Se chi lancia ignora SIGCHLD il sistema raccoglie da solo il figlio: non è un errore."""
        prima = signal.signal(signal.SIGCHLD, signal.SIG_IGN)
        try:
            self.assertEqual(self.esegui(lambda _e: None), (0, "", ""))
        finally:
            signal.signal(signal.SIGCHLD, prima)


if __name__ == "__main__":
    unittest.main()
