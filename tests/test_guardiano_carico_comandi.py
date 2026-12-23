"""S19b: il guardiano del carico guarda il programma che parte davvero e dice cosa fare."""
import json
import os
import runpy
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tools
from tools import load_guard

RADICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE / "tools" / "hooks"))
import performance  # noqa: E402
import rete_regressioni  # noqa: E402

LEGGERI = (  # i sette del giudizio L367
    "ffmpeg -version",
    "whisper --help",
    "command -v ffmpeg",
    "python start_house.py --help",
    "grep -E 'whisper|ffmpeg|unittest' tools",
    "git commit -m 'Per: x (ffmpeg e whisper)'",
    "cat > nota.md <<'FINE'\nwhisper trascrive\nffmpeg converte\nFINE",
)
PESANTI = (  # nota del fabbro, punto 2
    ("pytest tests", "test"),
    ("pytest", "test"),
    (".venv/bin/python -m pytest -q tests/", "test"),
    ("python3 -m unittest", "test"),
    ("python -m unittest -v -k prova", "test"),
    ("python -m tools.load_guard run suite -- true; ffmpeg -i a b", "ffmpeg"),
    ("python tools/load_guard.py run pesante -- whisper a.mp3 && whisper b.mp3", "whisper"),
)


class CosaParteDavvero(unittest.TestCase):
    def test_i_sette_leggeri_passano_anche_a_computer_affaticato(self):
        for comando in LEGGERI:
            with self.subTest(comando=comando):
                self.assertEqual(performance._lavori(comando), set())
                self.assertIsNone(performance.decidi(comando, "carico alto", []))

    def test_i_pesanti_che_sfuggivano(self):
        for comando, lavoro in PESANTI:
            with self.subTest(comando=comando):
                self.assertEqual(performance._lavori(comando), {lavoro})
                self.assertEqual(performance.decidi(comando, "carico alto", [])[0], "blocca")

    def test_altri_leggeri(self):
        for comando in (
            "ffmpeg -hide_banner -encoders", "ffmpeg -h encoder=libx264", "whisper -h",
            "command -V ffmpeg", "pytest tests/test_x.py", "pytest tests/unit -k a", "pytest --version",
            "python -m pytest --collect-only", "python -m unittest tests.test_load_guard",
            "python -m unittest -k x tests.test_load_guard", "python -m unittest discover --help",
            "python -c 'print(1)\nffmpeg'", "python - <<EOF\nffmpeg = 1\nEOF", "python",
            "ls # ; ffmpeg -i a b", "echo \"a ; ffmpeg\"", "echo a\\;ffmpeg", "echo ciao > ffmpeg",
            "git commit -F - <<-EOF\n\tffmpeg parte\n\tEOF", "cat <<\\E\n$(ffmpeg -i a b)\nE",
            "echo '$(ffmpeg -i a b)'", "ssh host 'cd x && ffmpeg -i a b'", "bash script.sh <<E\nffmpeg -i a b\nE",
            "python -m", "bash -c", "env A=1", "python -m pip install ffmpeg",
        ):
            with self.subTest(comando=comando):
                self.assertEqual(performance._lavori(comando), set())

    def test_una_prova_sola_o_scelta_al_lancio_passa(self):
        for comando in (
            "pytest -s tests/test_x.py", "python -m unittest -c tests.test_x", 'pytest "$FILE"', "pytest ${FILE}",
            "pytest $(cat lista)", "pytest `cat lista`", "pytest -q $(git diff --name-only) -x",
        ):
            with self.subTest(comando=comando):
                self.assertEqual(performance._lavori(comando), set())

    def test_le_opzioni_con_un_valore_non_scelgono_una_prova(self):
        for comando in (
            "pytest --maxfail 1", "pytest --cov tools/", "pytest --junit-xml out/r.xml", "pytest -s",
            "pytest --cov-report xml:out/c.xml", "pytest --basetemp /tmp/x", "python -m unittest -c",
            "pytest $(cat lista) tests", "pytest -k $NOME",
        ):
            with self.subTest(comando=comando):
                self.assertEqual(performance._lavori(comando), {"test"})

    def test_altri_pesanti(self):
        for comando in (
            "ffmpeg -version; ffmpeg -i a b", "ffmpeg -h -i a b", "cd x &&\\\n ffmpeg -i a b",
            "x=$(ffmpeg -i a b)", "echo \"fatto $(ffmpeg -i a b)\"", "echo \"`ffmpeg -i a b`\"", "echo `ffmpeg -i a b`",
            "echo \"$( (cd x); ffmpeg -i a b)\"", "diff <(ffmpeg -i a b) c", "ffmpeg -i a b 2>&1 | tail -3",
            "ffmpeg -i a b &> log", ">log ffmpeg -i a b", "for f in *; do ffmpeg -i $f; done", "{ ffmpeg -i a b; }",
            "bash -lc 'cd x; ffmpeg -i a b'", "eval 'ffmpeg -i a b'", "bash <<'E'\nffmpeg -i a b\nE",
            "cat <<E | sh\nffmpeg -i a b\nE", "cat <<E\nfatto $(ffmpeg -i a b)\nE", "echo $((1<<2)); ffmpeg -i a b",
            "cat <<MAI\nffmpeg -i a b", "echo \"a \\\" b\"; ffmpeg -i a b", "python -Bm unittest",
            "python -mpytest", "python -W ignore -X dev -m unittest discover -s tests", "ffmpeg -i 'x",
            "x=$(ffmpeg -i a b", "echo \"$(ffmpeg -i a b", "ffmpeg -i \"x",
        ):
            with self.subTest(comando=comando):
                self.assertTrue(performance._lavori(comando) - {"coda"}, comando)

    def test_la_casa_con_un_suo_argomento_m(self):
        self.assertEqual(performance._lavori("python start_house.py -m x"), {"casa"})
        self.assertEqual(performance._lavori("./start_house.py -h"), set())

    def test_solo_in_coda_resta_coda(self):
        comando = "python -m tools.load_guard run suite -- bash -c 'cd x; ffmpeg -i a b'"
        self.assertEqual(performance._lavori(comando), {"coda"})

    def test_un_testo_molto_annidato_non_rompe_il_guardiano(self):
        self.assertIsInstance(performance._lavori("echo \"" + "$(\"" * 3000), set)


class IlMessaggio(unittest.TestCase):
    def esito(self, comando, motivo):
        with mock.patch.object(load_guard, "busy_reason", return_value=motivo):
            return performance.da_evento({"tool_input": {"command": comando}})

    CODA = f"python3 {shlex.quote(str(RADICE / 'tools' / 'load_guard.py'))} run "

    def pronto(self, messaggio):
        return messaggio.split("Comando pronto, dalla stessa cartella:\n", 1)[1]

    def test_da_il_comando_pronto_senza_perdere_niente(self):
        suite, pesante = self.CODA + "suite -- ", self.CODA + "pesante -- "
        for comando, atteso in (
            ("cd /altra-copia && python -m unittest", f"cd /altra-copia && {suite}python -m unittest"),
            ("cd 'i video' && ffmpeg -i 'il video.mp4' \"o 1.mp4\" 2>&1", f"cd 'i video' && {pesante}ffmpeg -i 'il video.mp4' \"o 1.mp4\" 2>&1"),
            (".venv/bin/python -m unittest discover -s tests 2>&1 | tail -n 5", f"{suite}.venv/bin/python -m unittest discover -s tests 2>&1 | tail -n 5"),
            (" pytest -q | tail -3\n", f"{suite}pytest -q | tail -3"),
            ("whisper a.mp3 --model large", f"{pesante}whisper a.mp3 --model large"),
        ):
            with self.subTest(comando=comando):
                azione, messaggio = self.esito(comando, "carico alto (9.0 su 6)")
                self.assertEqual(azione, "blocca")
                self.assertEqual(self.pronto(messaggio), atteso)
                self.assertEqual(performance._lavori(atteso), {"coda"})  # il comando suggerito passa dal guardiano

    def test_nel_dubbio_niente_comando_pronto(self):
        for comando in (
            "ffmpeg -i a -f wav - | whisper -", "whisper <(cat a)", "ffmpeg -i <(ffmpeg -i a -f wav -) b",  # si bloccano
            f"{self.CODA}pesante -- ffmpeg -i a -f wav - | whisper -", "cat a | whisper -", "ffmpeg -i a b | tee log",
            "ffmpeg -i a -f wav - > b", "whisper a >> b", "ffmpeg -i a b &> log", "whisper - < a",
            "X=$(whisper a)", 'echo "$(ffmpeg -i a b)"', "echo `whisper a`", 'ffmpeg -i a b >"$(whisper x)"',
            "ffmpeg -i a b && ffmpeg -i b c", "ffmpeg -i a b; pytest", "ffmpeg -i a b &", "whisper a\nwhisper b",
            "sudo ffmpeg -i a b", "A=1 whisper a", "PYTHONPATH=src pytest", "nohup ffmpeg -i a b", "cd v; ffmpeg -i a b",
            "ffmpeg -i $VIDEO out.mp4", "ffmpeg -i *.mp4 b", "ffmpeg -i ~/a b", "ffmpeg -i '$a' b", "ffmpeg -i {a,b} c",
            "ffmpeg -i a\\ b c", "ffmpeg -i 'x", "bash -c 'ffmpeg -i a b'", "eval 'ffmpeg -i a b'",
            "bash <<E\nffmpeg -i a b\nE", "ffmpeg -i a b # nota", "ffmpeg -i " + "a" * 4001,
        ):
            with self.subTest(comando=comando):
                azione, messaggio = self.esito(comando, "carico alto")
                self.assertEqual(azione, "blocca")
                self.assertIn("un solo programma pesante alla volta", messaggio)
                self.assertNotIn("load_guard", messaggio)

    def test_la_casa_dice_solo_di_aspettare(self):
        with mock.patch.object(performance.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="")):
            messaggio = self.esito("python start_house.py --sviluppo", "carico alto")[1]
        self.assertEqual(messaggio, "Il Mac è troppo occupato (carico alto): aspetta e riprova più tardi.")

    def test_dice_quanto_tempo_c_e_e_di_lanciare_poche_prove(self):
        with mock.patch.dict(os.environ, {"LOAD_GUARD_LIMITE_SECONDI": ""}):
            video, prove = (self.esito(comando, "carico alto")[1] for comando in ("ffmpeg -i a b", "pytest"))
        self.assertIn("al massimo 30 minuti", video)
        self.assertNotIn("copia pubblica", video)
        self.assertIn("al massimo 90 minuti", prove)
        self.assertIn("lancia solo quelle", prove)

    def test_se_la_stima_non_si_carica_la_coda_aspetta_e_finisce_bene(self):
        """Con Python 3.9 `stima_coda` non si carica: il lavoro riusciva ma la coda diceva «non riuscito»."""
        detti = []
        with tempfile.TemporaryDirectory() as fuori, \
                mock.patch.dict(os.environ, {"LOAD_GUARD_DIR": fuori, "LOAD_GUARD_OFF": "0"}), \
                mock.patch.object(tools, "stima_coda", None, create=True), \
                mock.patch.object(load_guard, "busy_reason", return_value=None):
            occupato = load_guard.acquire("pesante", lower=False)
            with mock.patch.object(load_guard.time, "sleep", side_effect=lambda _: occupato.release()):
                load_guard.acquire("pesante", detti.append, lower=False).release()
            load_guard.acquire("pesante", detti.append, lower=False).release()  # il posto è di nuovo libero
        self.assertEqual(len(detti), 1)
        self.assertIn("1 alla volta", detti[0])
        self.assertNotIn("parte tra circa", detti[0])

    def test_il_comando_pronto_parte_davvero_da_unaltra_cartella(self):
        with tempfile.TemporaryDirectory() as altra:
            pronto = load_guard.prefisso_coda("pesante", str(RADICE)) + "pwd"
            risposta = subprocess.run(["sh", "-c", pronto], cwd=altra, capture_output=True, text=True, timeout=60,
                                      env={**os.environ, "LOAD_GUARD_OFF": "1"}, check=False)
            self.assertEqual(risposta.stdout.strip(), str(Path(altra).resolve()), risposta.stderr)

    def test_in_coda_il_programma_tiene_il_suo_pythonpath_e_non_riceve_quello_della_casa(self):
        with tempfile.TemporaryDirectory() as altra:
            (Path(altra) / "tools").mkdir()  # un progetto con un suo pacchetto «tools»
            (Path(altra) / "tools" / "__init__.py").write_text("", encoding="utf-8")
            pronto = "PYTHONPATH=src " + load_guard.prefisso_coda("pesante", str(RADICE)) + "printenv PYTHONPATH"
            ambiente = {chiave: valore for chiave, valore in os.environ.items() if chiave != "PYTHONPATH"}
            risposta = subprocess.run(["sh", "-c", pronto], cwd=altra, capture_output=True, text=True, timeout=60,
                                      env={**ambiente, "LOAD_GUARD_OFF": "1"}, check=False)
            self.assertEqual(risposta.stdout.strip(), "src", risposta.stderr)

    def test_lanciato_per_percorso_trova_i_pezzi_della_casa(self):
        with mock.patch.object(sys, "path", [p for p in sys.path if p != str(RADICE)]):
            runpy.run_path(str(RADICE / "tools" / "load_guard.py"), run_name="caricato")
            self.assertEqual(sys.path[0], str(RADICE))

    def test_disco_pieno_dice_di_liberare_spazio(self):
        azione, messaggio = self.esito("ffmpeg -i a b", f"{load_guard.DISCO_PIENO} (2.0 GB liberi)")
        self.assertEqual(azione, "blocca")
        self.assertIn("libera spazio", messaggio)
        self.assertIn("2.0 GB", messaggio)
        self.assertNotIn("riprova più tardi", messaggio)
        self.assertNotIn("load_guard", messaggio)

    def test_a_computer_tranquillo_non_si_ferma_niente(self):
        for comando, _ in PESANTI:
            with self.subTest(comando=comando):
                self.assertIsNone(self.esito(comando, None))

    def test_come_programma(self):
        with tempfile.TemporaryDirectory() as fuori:
            ambiente = {"PATH": os.environ.get("PATH", ""), "HOME": fuori, "HOOK_STATO": fuori,
                        "PYTHONDONTWRITEBYTECODE": "1", "LOAD_GUARD_MAX_LOAD": "-1"}
            for comando, codice in (("pytest tests", 2), ("ffmpeg -version", 0)):
                evento = {"hook_event_name": "PreToolUse", "tool_input": {"command": comando}}
                risposta = subprocess.run([sys.executable, str(RADICE / "tools" / "hooks" / "performance.py")],
                                          input=json.dumps(evento), cwd=fuori, env=ambiente, capture_output=True,
                                          text=True, timeout=60, check=False)
                self.assertEqual(risposta.returncode, codice, risposta.stderr)
                self.assertEqual("run suite -- pytest tests" in risposta.stderr, codice == 2)


class IlControlloCheCade(unittest.TestCase):
    """Nota del fabbro, punto 1: se «non rompere» cade, la rete lo dice."""

    def esito(self, comando, cambiati=""):
        evento = {"tool_input": {"command": comando}, "cwd": "."}
        with mock.patch.object(rete_regressioni.non_rompere, "problemi", side_effect=OSError("privato")), \
                mock.patch.object(rete_regressioni.comune, "git", side_effect=lambda cwd, *a: cambiati if a[0] == "diff" else ""):
            return rete_regressioni.risposta(evento)

    def test_senza_altri_problemi_avvisa(self):
        for comando in ("tools/session_sync.sh land t", "git commit -m 'Pagina'"):
            with self.subTest(comando=comando):
                azione, motivo = self.esito(comando)
                self.assertEqual(azione, "avvisa")
                self.assertIn("non riesco a fare il controllo «non rompere» (OSError)", motivo)
                self.assertNotIn("privato", motivo)

    def test_il_programma_usa_la_risposta_che_lo_dice(self):
        with mock.patch.object(rete_regressioni.comune, "esegui") as esegui:
            runpy.run_path(str(RADICE / "tools" / "hooks" / "rete_regressioni.py"), run_name="__main__")
        self.assertEqual(esegui.call_args.args[0].__name__, "risposta")

    def test_con_altri_problemi_resta_il_blocco_e_lo_aggiunge(self):
        azione, motivo = self.esito("tools/session_sync.sh land t", cambiati="templates/a.js")
        self.assertEqual(azione, "blocca")
        self.assertIn("JavaScript cambiato", motivo)
        self.assertIn("non riesco a fare il controllo «non rompere» (OSError)", motivo)


if __name__ == "__main__":
    unittest.main()
