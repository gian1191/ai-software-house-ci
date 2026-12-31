"""O15: l'interruttore di emergenza. Un comando ferma tutta la casa, e resta ferma finché Titolare non la riaccende.

I lavori finti sono programmi veri (`python start_house.py` in una cartella provvisoria): si fermano solo quelli, mai una
sessione vera della casa che stia lavorando mentre girano le prove (`_solo_miei`).
"""
import io
import json
import os
import re
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

import orchestrator
import start_house
from tests.test_session_sync_scenari import TestSessionSyncScenari
from tests.test_unioni_casa_al_lavoro import _prepara
from tests.ambiente_della_casa import senza_claude
from tests.nel_recinto import serve_fuori_dal_recinto
from tools import (ferma_tutto as f, fila_prossimo, land_automatico, limite_tempo, porta_issue, promozione_giro, promuovi,
                   rilancio, visual_office, workspace)

RADICE = Path(__file__).resolve().parents[1]
OFFICE = RADICE / "templates" / "office"
ORA = datetime(2026, 12, 31, 2, 10)
FERMA = "spento\n2026-12-31 02:10:00\n"
# Il lavoro finto: fa partire un figlio, scrive un file e resta acceso. Con «duro» non ascolta la richiesta gentile.
LAVORO = """import signal, subprocess, sys, time
if "duro" in sys.argv:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
figlio = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
open("lavoro.txt", "w").write("un file del lavoro")
print(figlio.pid, flush=True)
time.sleep(60)
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="o15-")).resolve()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.runs = self.dir / "runs"
        self.runs.mkdir()
        self.foglio = self.runs / f.FILE
        self.avvisi = []

    def avvisa(self, titolo, testo):
        self.avvisi.append((titolo, testo))

    def spegni(self, elenco=dict):
        return f.spegni(self.runs, elenco=elenco, avvisa=self.avvisa, adesso=ORA)


class Interruttore(Base):
    def test_mai_usato_vuol_dire_accesa(self):
        self.assertFalse(f.ferma(self.runs))
        self.assertEqual((f.motivo(self.runs), f.da_quando(self.runs)), ("", ""))

    def test_accesa_solo_se_dice_acceso(self):
        for testo, ferma in (("acceso\n", False), (" ACCESO ", False), ("", True), ("spento", True), ("boh", True),
                             ("acceso\nspento", True), (FERMA, True)):
            self.foglio.write_text(testo, encoding="utf-8")
            self.assertEqual(f.ferma(self.runs), ferma, repr(testo))

    def test_illeggibile_vale_fermo(self):
        self.foglio.write_bytes(b"\xff\xfe\x00")
        self.assertTrue(f.ferma(self.runs))
        self.assertEqual(f.da_quando(self.runs), "")
        self.assertIn("non si legge", f.motivo(self.runs))
        self.foglio.unlink()
        self.foglio.mkdir()
        self.assertTrue(f.ferma(self.runs))

    def test_collegamento_verso_il_niente_vale_fermo(self):
        self.foglio.symlink_to(self.dir / "non-c-e")
        self.assertTrue(f.ferma(self.runs))

    def test_spegnere_scrive_l_ora_e_avvisa(self):
        esito = self.spegni()
        self.assertEqual(self.foglio.read_text(encoding="utf-8"), FERMA)
        self.assertEqual((esito["ok"], esito["ferma"], esito["da"]), (True, True, "2026-12-31 02:10:00"))
        self.assertEqual([titolo for titolo, _ in self.avvisi], ["Casa ferma"])
        self.assertIn("casa ferma dalle 02:10 del 31/12", f.motivo(self.runs))
        self.assertEqual([p.name for p in self.runs.iterdir()], [f.FILE])  # nessun file provvisorio dimenticato

    def test_spegnere_due_volte_tiene_la_prima_ora_e_non_riavvisa(self):
        self.spegni()
        f.spegni(self.runs, elenco=dict, avvisa=self.avvisa, adesso=datetime(2027, 1, 1))
        self.assertEqual(self.foglio.read_text(encoding="utf-8"), FERMA)
        self.assertEqual(len(self.avvisi), 1)

    def test_spegnere_ripara_un_foglio_rovinato(self):
        self.foglio.write_text("boh", encoding="utf-8")
        self.spegni()
        self.assertEqual(self.foglio.read_text(encoding="utf-8"), FERMA)

    def test_posto_occupato_da_una_cartella(self):
        (self.foglio / "dentro").mkdir(parents=True)
        self.assertTrue(self.spegni()["ok"])  # non si legge: vale «fermo»
        esito = f.riaccendi(f.CONFERMA, self.runs, avvisa=self.avvisa)
        self.assertEqual((esito["ok"], esito["ferma"]), (False, True))
        self.assertIn("resta ferma", esito["testo"])

    def test_se_non_si_scrive_lo_dice(self):
        with mock.patch.object(f, "_scrivi", side_effect=OSError):
            esito = self.spegni()
        self.assertFalse(esito["ok"])
        self.assertIn("può ripartire", esito["testo"])
        self.assertEqual(self.avvisi[0][0], "Casa NON ferma")

    def test_riaccendere_vuole_la_conferma(self):
        self.spegni()
        for conferma in (None, "", "riaccendi", True, "si"):
            esito = f.riaccendi(conferma, self.runs, avvisa=self.avvisa)
            self.assertEqual((esito["ok"], esito["ferma"]), (False, True), conferma)
        esito = f.riaccendi(f.CONFERMA, self.runs, avvisa=self.avvisa)
        self.assertEqual((esito["ok"], esito["ferma"], esito["da"]), (True, False, ""))
        self.assertEqual([titolo for titolo, _ in self.avvisi], ["Casa ferma", "Casa riaccesa"])
        self.assertIn("già accesa", f.riaccendi(f.CONFERMA, self.runs, avvisa=self.avvisa)["testo"])

    def test_non_tocca_gli_altri_interruttori(self):
        altri = {"ramo-base.txt": "sviluppo", "sonar-blocco.txt": "x", "revisione-land.txt": "acceso"}
        for nome, testo in altri.items():
            (self.runs / nome).write_text(testo, encoding="utf-8")
        self.spegni()
        f.riaccendi(f.CONFERMA, self.runs, avvisa=self.avvisa)
        self.assertEqual({nome: (self.runs / nome).read_text(encoding="utf-8") for nome in altri}, altri)

    def test_e_un_file_protetto(self):
        self.assertIsNotNone(workspace.check_path("tools/ferma_tutto.py", workspace.DEFAULT_PROTECTED))


@serve_fuori_dal_recinto("ps")
class LavoriInCorso(Base):
    def lavoro(self, *argomenti):
        (self.dir / "start_house.py").write_text(LAVORO, encoding="utf-8")
        processo = subprocess.Popen([sys.executable, "-B", str(self.dir / "start_house.py"), *argomenti], cwd=self.dir,
                                    stdout=subprocess.PIPE, text=True)
        self.addCleanup(processo.stdout.close)
        self.addCleanup(processo.wait)
        self.addCleanup(processo.kill)
        # nessun orologio: si aspetta che il lavoro finto dica il numero del figlio (se muore prima, la riga è vuota)
        self.miei = {processo.pid, int(processo.stdout.readline())}
        return processo

    def _solo_miei(self):
        return {n: dati for n, dati in limite_tempo._processi().items() if n in self.miei}

    def test_il_lavoro_e_i_suoi_figli_si_fermano_e_i_file_restano(self):
        processo = self.lavoro()
        # attese larghe apposta: appena i programmi sono spenti non si aspetta più
        with mock.patch.object(f, "SECONDI_DI_GARBO", 60), mock.patch.object(f, "SECONDI_DI_FORZA", 60):
            esito = self.spegni(self._solo_miei)
        self.assertTrue(esito["ok"], esito)
        self.assertIn("al sicuro", esito["testo"])
        self.assertEqual(processo.wait(), -signal.SIGTERM, "è bastata la richiesta gentile")
        self.assertEqual(self._accesi_adesso(), {})
        self.assertTrue((self.dir / "lavoro.txt").exists())

    def _accesi_adesso(self):
        return {n: d for n, d in self._solo_miei().items() if d[1]}

    def test_chi_non_ascolta_si_ferma_per_forza(self):
        processo = self.lavoro("duro")
        with mock.patch.object(f, "SECONDI_DI_GARBO", 0.3), mock.patch.object(f, "SECONDI_DI_FORZA", 60):
            self.assertEqual(f.ferma_i_lavori(self._solo_miei), (2, 0))
        self.assertEqual(processo.wait(), -signal.SIGKILL, "fermato per forza, non finito da solo")


class ElencoDeiLavori(Base):
    """Le stesse decisioni con un elenco di programmi finto: girano anche nel recinto."""

    def test_chi_non_si_spegne_viene_detto(self):
        fissi = {999991: (1, "python3 /casa/start_house.py --task x"), 999992: (999991, "claude")}
        with mock.patch.object(f, "SECONDI_DI_GARBO", 0.05), mock.patch.object(f, "SECONDI_DI_FORZA", 0), \
                mock.patch.object(limite_tempo, "_manda") as manda:
            esito = self.spegni(lambda: fissi)
        self.assertEqual([chiamata.args[0] for chiamata in manda.call_args_list], [[999991, 999992]] * 2)
        self.assertFalse(esito["ok"])
        self.assertTrue(esito["ferma"])
        self.assertIn("2 programmi", esito["testo"])

    def test_non_ferma_se_stesso_ne_chi_lo_ha_lanciato(self):
        io_ = os.getpid()
        with mock.patch.object(limite_tempo, "_manda") as manda:
            f.ferma_i_lavori(lambda: {77: (1, "python3 start_house.py"), io_: (77, "python3 -m tools.ferma_tutto")})
        manda.assert_not_called()

    def test_riconosce_solo_le_sessioni_della_casa(self):
        for testo in ("python3 /x/start_house.py --task y", "/opt/Python.app/Contents/MacOS/Python -P start_house.py",
                      "/x/.venv/bin/python3.14 orchestrator.py"):
            self.assertTrue(f._e_della_casa(testo), testo)
        for testo in ("", "vim start_house.py", "python3", "python3 -m unittest tests.x A=start_house.py",
                      "bash -c python3 start_house.py", "python3 tools/visual_office.py", "python3 mio_start_house.py"):
            self.assertFalse(f._e_della_casa(testo), testo)


class RigaDiComando(Base):
    def lancia(self, *argomenti, ambiente=None):
        fuori, errori = io.StringIO(), io.StringIO()
        with redirect_stdout(fuori), redirect_stderr(errori), mock.patch.dict(os.environ, ambiente or {}), \
                mock.patch.object(f, "ferma_i_lavori", return_value=(0, 0)):
            if not ambiente:
                os.environ.pop("CLAUDECODE", None)
                os.environ.pop("CLAUDE_CODE_ENTRYPOINT", None)
            codice = f.main(list(argomenti), self.runs)
        return codice, fuori.getvalue() + errori.getvalue()

    def test_giro_intero(self):
        self.assertEqual(self.lancia("stato"), (0, "casa accesa\n"))
        self.assertEqual(self.lancia("ferma")[0], 0)
        codice, testo = self.lancia("stato")
        self.assertEqual(codice, 1)
        self.assertIn("casa ferma dalle", testo)
        for argomenti in (("riaccendi",), ("riaccendi", "--conferma"), ("riaccendi", "--conferma", "si"),
                          ("riaccendi", "--conferma", "RIACCENDI", "altro")):
            self.assertEqual(self.lancia(*argomenti)[0], 1, argomenti)
        self.assertTrue(f.ferma(self.runs))
        self.assertEqual(self.lancia("riaccendi", "--conferma", "RIACCENDI"), (0, "Casa riaccesa.\n"))

    def test_una_sessione_di_claude_non_riaccende(self):
        self.lancia("ferma")
        for nome in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"):
            codice, testo = self.lancia("riaccendi", "--conferma", "RIACCENDI", ambiente={nome: "1"})
            self.assertEqual(codice, 2)
            self.assertIn("solo Titolare", testo)
        self.assertTrue(f.ferma(self.runs))

    def test_comando_sbagliato_spiega_l_uso(self):
        codice, testo = self.lancia("boh")
        self.assertEqual(codice, 2)
        self.assertIn("python -m tools.ferma_tutto ferma", testo)

    def test_come_programma(self):
        with mock.patch.object(sys, "argv", ["ferma_tutto", "boh"]), redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as uscita:
            runpy.run_path(str(RADICE / "tools" / "ferma_tutto.py"), run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


class ChiLoLegge(Base):
    """Con la casa ferma non parte niente; con la casa accesa ognuno fa quello di sempre (lo provano le sue prove)."""

    def setUp(self):
        super().setUp()
        self.foglio.write_text(FERMA, encoding="utf-8")

    def test_la_fila_non_fa_partire_niente(self):
        ordini = self.runs / "ordini"
        ordini.mkdir()
        (ordini / "fila.txt").write_text("a.txt\n", encoding="utf-8")
        (ordini / "a.txt").write_text("SCOPO: x\n", encoding="utf-8")
        argomenti = ["fila_prossimo", str(ordini / "fila.txt"), str(ordini / "fila-stato.txt")]
        for testo, atteso in ((FERMA, ""), ("rovinato", ""), ("acceso", "a.txt")):
            self.foglio.write_text(testo, encoding="utf-8")
            fuori = io.StringIO()
            with redirect_stdout(fuori), redirect_stderr(io.StringIO()), \
                    mock.patch.object(fila_prossimo.percorso_sicuro, "dentro", side_effect=Path):
                self.assertEqual(fila_prossimo.main(argomenti), 0)
            self.assertEqual(fuori.getvalue().strip(), atteso, testo)

    def test_un_rilancio_risponde_casa_ferma(self):
        lancia = mock.Mock()
        esito = rilancio.rilancia(self.runs, "s1", "errore", 0, lancia)
        self.assertFalse(esito["ok"])
        self.assertIn("Casa ferma", esito["testo"])
        lancia.assert_not_called()

    def test_la_porta_delle_issue_non_parte(self):
        self.assertEqual(porta_issue.blocco(self.runs, ORA), porta_issue.CASA_SPENTA)

    def test_il_giro_di_promozione_non_parte(self):
        promuovi_fn = mock.Mock()
        with mock.patch.object(promozione_giro, "ramo_base", return_value=promozione_giro.SVILUPPO):
            righe = promozione_giro.passo(self.dir, promuovi_fn=promuovi_fn)
        self.assertIn("promozione ferma: casa ferma", righe[0])
        promuovi_fn.assert_not_called()

    def test_la_promozione_a_mano_non_parte(self):
        with mock.patch.object(f, "motivo", return_value="casa ferma"), mock.patch.object(promuovi, "_promuovi") as vera, \
                self.assertRaisesRegex(RuntimeError, "casa ferma"):
            promuovi.promuovi(pubblica=True)
        vera.assert_not_called()

    def test_fermata_durante_i_controlli_non_scrive_in_main(self):
        passi = lambda _nome, funzione, controllo=True: funzione()  # noqa: E731
        comandi = []

        def git(argomenti, *_, **__):
            comandi.append(argomenti[0])
            return "x"
        with mock.patch.object(f, "motivo", side_effect=["", "casa ferma"]), mock.patch.object(promuovi, "_git", side_effect=git), \
                mock.patch.object(promuovi, "albero_filtrato", return_value="nuovo"), \
                mock.patch.object(promuovi.ramo_cervello, "problema", return_value=None), \
                mock.patch("tools.promozione_elenco.modifiche", return_value=[]), \
                mock.patch.object(promuovi, "avvisa"), self.assertRaisesRegex(RuntimeError, "casa ferma"):
            promuovi.promuovi(pubblica=True, verifica=lambda _: None, ci=lambda _: None, blocco=lambda _: None, passi=passi)
        self.assertNotIn("push", comandi)

    def test_la_pubblicazione_automatica_non_parte(self):
        with mock.patch.object(land_automatico, "da_un_worktree", return_value=None), \
                mock.patch.object(land_automatico, "worktree_per_git", return_value=None), \
                mock.patch.object(f, "motivo", return_value="casa ferma"), redirect_stderr(io.StringIO()) as errori, \
                mock.patch.dict(os.environ, {"TEST_CMD": "true"}), mock.patch.object(land_automatico, "lavora") as lavora:
            self.assertEqual(land_automatico.main(["x", "tema"]), 1)
        self.assertIn("casa ferma", errori.getvalue())
        lavora.assert_not_called()

    def test_una_sessione_non_parte(self):
        for modulo in (start_house, orchestrator):
            with mock.patch.object(modulo, "HOUSE_DIR", self.dir), mock.patch.object(modulo, "run") as run, \
                    mock.patch.object(sys, "argv", ["x", "--project-path", str(self.dir), "--task", "y"]), \
                    mock.patch.object(sys, "stdout", io.TextIOWrapper(io.BytesIO())), self.assertRaises(SystemExit) as uscita:
                modulo.main()
            self.assertIn("Casa ferma dalle 02:10", str(uscita.exception.code))
            run.assert_not_called()

    def test_le_unioni_automatiche_non_partono(self):
        casa = self.dir / "casa"
        ordini = _prepara(casa, "x")
        lancia = {**senza_claude(), "HOME": str(casa), "PATH": f"{casa / 'bin'}:{os.environ['PATH']}", "UNIONI_PREFISSO": "",
                  "UNIONI_LOCK": str(casa / "lock")}
        copia = ordini.parent.parent / "tools" / "unioni_automatiche.sh"  # la casa è quella in cui sta lo script
        copia.parent.mkdir()
        shutil.copy(RADICE / "tools" / "unioni_automatiche.sh", copia)
        for testo in ("spento", "", "acceso e poi"):
            (ordini.parent / f.FILE).write_text(testo, encoding="utf-8")
            subprocess.run(["bash", str(copia)], env=lancia, check=True, timeout=60)
        registro = (ordini / "unioni-automatiche.log").read_text(encoding="utf-8")
        self.assertEqual(registro.count("non unisco niente"), 3)
        self.assertNotIn("lancio", registro)
        (ordini.parent / f.FILE).write_text(" Acceso\n", encoding="utf-8")
        subprocess.run(["bash", str(copia)], env=lancia, check=True, timeout=60)
        self.assertIn("lancio allinea-tutto.sh", (ordini / "unioni-automatiche.log").read_text(encoding="utf-8"))

    def rami_locali(self, revisore):
        """Il giro dei rami con git e Python finti: l'elenco dei lavori è `uno due`, il Revisore fa quello che dice la prova."""
        finti = self.dir / "bin"
        for percorso, corpo in ((finti / "git", "exit 0"), (finti / "pgrep", "exit 1"),
                                (self.dir / ".venv/bin/python", f"""case "$*" in
  *--non-validi|*--lasciati) ;; *tools.rami_locali) echo uno due;; *revisore_cli*) echo "$*" >> revisore.txt; {revisore};; esac"""),
                                (self.dir / "tools/session_sync.sh", "exit 0")):
            percorso.parent.mkdir(parents=True, exist_ok=True)
            percorso.write_text(f"#!/bin/bash\n{corpo}\n", encoding="utf-8")
            percorso.chmod(0o755)
        (self.runs / "cotti-ordini").mkdir()
        subprocess.run(["bash", str(RADICE / "tools" / "rami_locali_pubblica.sh")], check=True, timeout=60,
                       env={**senza_claude(), "CASA_RADICE": str(self.dir), "PATH": f"{finti}:{os.environ['PATH']}"})
        chiamate = self.dir / "revisore.txt"
        return (len(chiamate.read_text().splitlines()) if chiamate.exists() else 0,
                (self.runs / "cotti-ordini" / "rami-stato.txt").read_text(encoding="utf-8"))

    def test_il_giro_dei_rami_non_parte(self):
        chiamate, registro = self.rami_locali("true")
        self.assertEqual(chiamate, 0)
        self.assertIn("casa ferma", registro)

    def test_il_giro_dei_rami_si_ferma_fra_un_lavoro_e_l_altro(self):
        self.foglio.unlink()
        chiamate, registro = self.rami_locali("echo spento > runs/ferma-tutto.txt")
        self.assertEqual(chiamate, 1)
        self.assertIn("casa ferma", registro)


class Pubblicazione(TestSessionSyncScenari):
    """`session_sync.sh land` con git vero, sulla casa finta delle sue prove. Qui girano solo le prove di questa classe."""

    def _main(self):
        return subprocess.run(["git", "rev-parse", "main"], cwd=self.remoto, capture_output=True, text=True, check=True).stdout

    def test_land_non_parte(self):
        self._tema()
        prima = self._main()
        (self.root / "runs" / f.FILE).write_text(FERMA, encoding="utf-8")
        r = self.sync("land", "t1", env={**self.env, "TEST_CMD": f"touch {self.root}/runs/provato"})
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertFalse((self.root / "runs" / "provato").exists(), "si ferma subito, prima dei controlli")
        self.assertIn("casa ferma", r.stderr)
        self.assertEqual(self._main(), prima)

    def test_land_fermato_durante_i_controlli(self):
        self._tema()
        prima = self._main()
        r = self.sync("land", "t1", env={**self.env, "TEST_CMD": f"echo spento > {self.root}/runs/{f.FILE}"})
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual(self._main(), prima)
        self.assertFalse((self.root / ".git" / "session-sync.lock").exists())


def load_tests(caricatore, _prove, _schema):
    """Le prove di `Pubblicazione` sono solo le sue due: quelle ereditate girano già nel loro file."""
    insieme = unittest.TestSuite()
    for classe in (Interruttore, LavoriInCorso, ElencoDeiLavori, RigaDiComando, ChiLoLegge, Ufficio, Pagina):
        insieme.addTests(caricatore.loadTestsFromTestCase(classe))
    insieme.addTests(Pubblicazione(nome) for nome in vars(Pubblicazione) if nome.startswith("test_"))
    return insieme


class Ufficio(Base):
    def setUp(self):
        super().setUp()
        self.server = visual_office.serve(port=0, runs_dir=self.runs, watch=False)
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        pezza = mock.patch.object(f, "ferma_i_lavori", lambda *_: (0, 0))  # mai i lavori veri di chi lancia le prove
        pezza.start()
        self.addCleanup(pezza.stop)

    def chiedi(self, corpo=None, **intestazioni):
        richiesta = urllib.request.Request(f"http://127.0.0.1:{self.server.server_address[1]}/api/ferma-tutto", data=corpo,
                                           headers=intestazioni)
        try:
            with urllib.request.urlopen(richiesta, timeout=20) as risposta:
                return risposta.status, json.load(risposta)
        except urllib.error.HTTPError as errore:
            with errore:
                return errore.code, json.load(errore)

    def comando(self, **corpo):
        return self.chiedi(json.dumps(corpo).encode(), **{"X-Ufficio": "1"})

    def test_ferma_e_riaccende(self):
        self.assertEqual(self.chiedi(), (200, {"ferma": False, "da": ""}))
        codice, dati = self.comando(azione="ferma")
        self.assertEqual((codice, dati["ferma"]), (200, True))
        self.assertTrue(self.chiedi()[1]["da"])
        self.assertEqual(self.comando(azione="riaccendi")[0], 409)
        self.assertTrue(f.ferma(self.runs))
        self.assertEqual(self.comando(azione="riaccendi", conferma="RIACCENDI")[0], 200)
        self.assertFalse(f.ferma(self.runs))

    def test_comandi_non_validi(self):
        buono = json.dumps({"azione": "ferma"}).encode()
        for corpo, intestazioni in ((buono, {}), (buono, {"X-Ufficio": "0"}), (b"{rotto", {"X-Ufficio": "1"}),
                                    (b"[1]", {"X-Ufficio": "1"}), (b'{"azione": "boh"}', {"X-Ufficio": "1"})):
            self.assertEqual(self.chiedi(corpo, **intestazioni)[0], 400, corpo)
        self.assertFalse(self.foglio.exists())


class Pagina(unittest.TestCase):
    """Il pulsante e la striscia li prova tests/js/ferma_tutto.test.js."""

    def test_la_pagina_carica_il_pezzo(self):
        pezzi = re.search(r'/static/tutto\.js\?p=([^"]+)"', (OFFICE / "index.html").read_text(encoding="utf-8"))
        self.assertIn("ferma_tutto.js", pezzi.group(1).split(","))


if __name__ == "__main__":
    unittest.main()
