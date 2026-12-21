"""S12: in sviluppo si entra solo con il verde della copia pubblica, e lo dice un comando (tools/verde_per_unire.py).

Due gruppi di prove. Il primo usa un `gh` finto: risponde come GitHub alle domande sulla richiesta e sui giri della
copia pubblica. Il secondo costruisce un progetto finto con git, unittest e coverage veri, e ci misura sopra le
righe nuove e le righe vecchie del lavoro unito a sviluppo."""
import contextlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from tests.test_sonar_copertura_ambiente import con_recinto_finto
from tools import promuovi, sonar_copertura, unione_pr
from tools import verde_per_unire as vpu

RAMO = "ai/l93-prova"
GEMELLO = "casa/claude-l93-prova"
TESTA = "a" * 40
COMMIT_ALLE = "2026-12-09T10:00:00Z"
LINK = "https://github.com/gian1191/ai-software-house-ci/actions/runs/77"
REGISTRO_ROSSO = (
    "2026-12-09T09:02:05.61Z test_ok (test_altro.T.test_ok) ... ok\n"
    "2026-12-09T09:02:05.61Z FAIL: test_land (test_session_sync_ramo_base.TestRamoBase.test_land)\n"
    "2026-12-09T09:02:05.61Z ERROR: test_due (test_altro.T.test_due)\n"
    "2026-12-09T09:02:05.61Z FAIL: test_land (test_session_sync_ramo_base.TestRamoBase.test_land)\n"
    "2026-12-09T09:02:05.61Z FAILED (failures=1, errors=1)\n")


def giro(alle="2026-12-09T10:20:00Z", stato="completed", esito="success", numero=77, evento="pull_request",
         ramo=GEMELLO):
    return {"id": numero, "status": stato, "conclusion": esito, "created_at": alle, "event": evento,
            "head_branch": ramo, "html_url": LINK.replace("77", str(numero))}


def lavori(sonar="success", prove="success", esito="success", numero=501):
    return {"jobs": [{"id": numero, "conclusion": esito, "steps": [
        {"name": "Test con misura della copertura", "conclusion": prove},
        {"name": "Analisi SonarCloud con copertura", "conclusion": sonar}]}]}


class GhFinto:
    """Risponde a `gh api <percorso>` con le risposte preparate e ricorda che cosa gli è stato chiesto.

    Una risposta None vuol dire «GitHub dà errore»; un'eccezione viene sollevata; un testo torna com'è; il resto
    torna come JSON. Vince la prima chiave contenuta nel percorso."""

    def __init__(self):
        self.risposte = {
            "/pulls/12": {"head": {"ref": RAMO, "sha": TESTA}, "base": {"ref": "sviluppo"}},
            f"/commits/{TESTA}": {"commit": {"committer": {"date": COMMIT_ALLE}}},
            "/actions/runs?": {"workflow_runs": [giro()]},
            "/jobs?": lavori(),
            "/logs": REGISTRO_ROSSO,
        }
        self.chieste: list[str] = []

    def __call__(self, comando, **_):
        if comando[:2] != ["gh", "api"]:
            raise AssertionError(f"comando non previsto: {comando}")
        percorso = comando[2]
        self.chieste.append(percorso)
        for pezzo, risposta in self.risposte.items():
            if pezzo not in percorso:
                continue
            if isinstance(risposta, Exception):
                raise risposta
            if risposta is None:
                return subprocess.CompletedProcess(comando, 1, "", "HTTP 502: Bad Gateway")
            testo = risposta if isinstance(risposta, str) else json.dumps(risposta)
            return subprocess.CompletedProcess(comando, 0, testo, "")
        return subprocess.CompletedProcess(comando, 1, "", "HTTP 404: Not Found")


def gh(pulls=..., commits=..., giri=..., jobs=..., logs=...):
    """Il `gh` finto con una o più risposte cambiate rispetto al caso «tutto verde»."""
    cambi = {"/pulls/12": pulls, f"/commits/{TESTA}": commits, "/actions/runs?": giri, "/jobs?": jobs, "/logs": logs}
    finto = GhFinto()
    finto.risposte.update({chiave: valore for chiave, valore in cambi.items() if valore is not ...})
    return finto


def righe_a_posto(_richiesta):
    return None


def setUpModule():
    """K15: qui Sonar della copia non porta problemi nuovi; il caso contrario sta in test_controlli_pubblici_cancello_stretto."""
    toppa = mock.patch.object(vpu.controlli_pubblici, "problemi_del_ramo", return_value=None)
    toppa.start()
    unittest.addModuleCleanup(toppa.stop)


def lancia(finto, misura=righe_a_posto, argomenti=("12",)):
    """Lancia il comando come da riga di comando: (uscita, quello che ha stampato)."""
    schermo = io.StringIO()
    with contextlib.redirect_stdout(schermo), contextlib.redirect_stderr(io.StringIO()):
        uscita = vpu.main(list(argomenti), esegui=finto, misura=misura)
    return uscita, schermo.getvalue()


class IlGiroDellaCopiaPubblica(unittest.TestCase):
    def test_giro_riuscito_e_partito_dopo_l_ultimo_commit_dice_si(self):
        finto = gh()
        uscita, stampato = lancia(finto)
        self.assertEqual(uscita, 0)
        self.assertEqual(stampato.splitlines()[0], "sì")
        self.assertIn(f"verde della copia pubblica: sì ({LINK})", stampato)
        self.assertTrue(any("ai-software-house-ci/actions/runs?" in p and "casa%2Fclaude-l93-prova" in p
                            for p in finto.chieste), finto.chieste)

    def test_giro_riuscito_ma_partito_prima_dell_ultimo_commit_e_vecchio(self):
        uscita, stampato = lancia(gh(giri={"workflow_runs": [giro(alle="2026-12-09T09:59:59Z")]}))
        self.assertEqual(uscita, 1)
        self.assertTrue(stampato.startswith("no: giro vecchio"), stampato)
        self.assertNotIn("sì", stampato.splitlines()[0])

    def test_giro_partito_nello_stesso_secondo_del_commit_non_basta(self):
        uscita, stampato = lancia(gh(giri={"workflow_runs": [giro(alle=COMMIT_ALLE)]}))
        self.assertEqual((uscita, stampato[:16]), (1, "no: giro vecchio"))

    def test_nessun_giro(self):
        uscita, stampato = lancia(gh(giri={"workflow_runs": []}))
        self.assertEqual(uscita, 1)
        self.assertTrue(stampato.startswith("no: nessun giro"), stampato)
        self.assertIn(f"tools.controlli_pubblici pr {RAMO} sviluppo", stampato)

    def test_giro_in_corso(self):
        for stato in ("in_progress", "queued"):
            with self.subTest(stato):
                uscita, stampato = lancia(gh(giri={"workflow_runs": [giro(stato=stato, esito=None)]}))
                self.assertEqual(uscita, 1)
                self.assertTrue(stampato.startswith("no: giro in corso"), stampato)

    def test_giro_fallito_dice_i_nomi_delle_prove_rosse(self):
        finto = gh(giri={"workflow_runs": [giro(esito="failure")]}, jobs=lavori(prove="failure", sonar="skipped",
                                                                             esito="failure"))
        uscita, stampato = lancia(finto)
        self.assertEqual(uscita, 1)
        self.assertTrue(stampato.startswith("no: giro rosso"), stampato)
        self.assertIn("test_session_sync_ramo_base.TestRamoBase.test_land", stampato)
        self.assertIn("test_altro.T.test_due", stampato)
        self.assertEqual(stampato.count("TestRamoBase.test_land"), 1)  # una prova rossa si dice una volta sola
        self.assertNotIn("test_altro.T.test_ok", stampato)
        self.assertIn(LINK, stampato)
        self.assertTrue(any(p.endswith("/actions/jobs/501/logs") for p in finto.chieste), finto.chieste)

    def test_giro_fallito_per_sonar_dice_il_passo_rosso(self):
        finto = gh(giri={"workflow_runs": [giro(esito="failure")]}, jobs=lavori(sonar="failure", esito="failure"),
                   logs="2026-12-09T09:02:05.61Z Quality Gate FAILED\n")
        uscita, stampato = lancia(finto)
        self.assertEqual(uscita, 1)
        self.assertIn("giro rosso", stampato)
        self.assertIn("Analisi SonarCloud con copertura", stampato)

    def test_giro_fallito_con_il_registro_che_non_si_legge_resta_no(self):
        for cambi in ({"jobs": None}, {"logs": None}, {"jobs": {"jobs": [{"conclusion": "failure"}]}}):
            with self.subTest(cambi):
                uscita, stampato = lancia(gh(giri={"workflow_runs": [giro(esito="failure")]},
                                             **{"jobs": lavori(esito="failure", prove="failure"), **cambi}))
                self.assertEqual(uscita, 1)
                self.assertIn("giro rosso", stampato)
                self.assertIn("il registro non si legge", stampato)

    def test_giro_fallito_senza_nomi_nel_registro_lo_dice(self):
        uscita, stampato = lancia(gh(giri={"workflow_runs": [giro(esito="cancelled")]},
                                     jobs={"jobs": [{"id": 501, "conclusion": "cancelled", "steps": None}]},
                                     logs="niente di utile\n"))
        self.assertEqual(uscita, 1)
        self.assertIn("giro rosso (cancelled", stampato)
        self.assertIn("il registro non dice quale prova", stampato)

    def test_tante_prove_rosse_l_elenco_si_ferma(self):
        registro = "".join(f"x FAIL: test_{n:03} (test_m.T.test_{n:03})\n" for n in range(vpu.MASSIMO + 7))
        _, stampato = lancia(gh(giri={"workflow_runs": [giro(esito="failure")]},
                                jobs=lavori(esito="failure", prove="failure"), logs=registro))
        self.assertIn("test_m.T.test_000", stampato)
        self.assertNotIn(f"test_m.T.test_{vpu.MASSIMO:03}", stampato)
        self.assertIn("e altre 7", stampato)

    def test_gh_che_da_errore_esce_2_e_non_dice_mai_si(self):
        guasti = ({"pulls": None}, {"commits": None}, {"giri": None}, {"jobs": None},
                  {"pulls": OSError("gh non c'è")}, {"giri": subprocess.TimeoutExpired("gh", 60)},
                  {"pulls": "<html>non è JSON</html>"}, {"giri": "[]"}, {"giri": {"workflow_runs": "boh"}},
                  {"pulls": {"head": {"ref": RAMO}}}, {"pulls": {"head": {"ref": RAMO, "sha": "--opzione"},
                                                               "base": {"ref": "sviluppo"}}},
                  {"commits": {"commit": {"committer": {"date": "ieri"}}}}, {"commits": []},
                  {"giri": {"workflow_runs": [{**giro(), "created_at": None}]}},
                  {"giri": {"workflow_runs": [{**giro(), "id": "abc"}]}}, {"jobs": {"jobs": "boh"}})
        for cambi in guasti:
            with self.subTest(cambi):
                uscita, stampato = lancia(gh(**cambi))
                self.assertEqual(uscita, 2)
                self.assertTrue(stampato.startswith("no: non riesco a leggere"), stampato)
                self.assertNotIn("sì", stampato)

    def test_ramo_che_non_e_ai_ne_ai_house_dice_no_e_non_guarda_la_copia(self):
        for ramo in ("claude/project-thread-x", "sviluppo", "ai/", "ai-house/../x"):
            with self.subTest(ramo):
                finto = gh(pulls={"head": {"ref": ramo, "sha": TESTA}, "base": {"ref": "sviluppo"}})
                uscita, stampato = lancia(finto)
                self.assertEqual(uscita, 1)
                self.assertTrue(stampato.startswith("no: "), stampato)
                self.assertIn("ai/", stampato)
                self.assertFalse(any("ai-software-house-ci" in p for p in finto.chieste), finto.chieste)

    def test_ramo_della_casa_ha_il_gemello_senza_claude(self):
        finto = gh(pulls={"head": {"ref": "ai-house/ordine-7", "sha": TESTA}, "base": {"ref": "sviluppo"}},
                   giri={"workflow_runs": [giro(ramo="casa/ordine-7")]})
        self.assertEqual(lancia(finto)[0], 0)
        self.assertTrue(any("branch=casa%2Fordine-7&" in p for p in finto.chieste), finto.chieste)

    def test_richiesta_che_non_va_verso_sviluppo_dice_no(self):
        uscita, stampato = lancia(gh(pulls={"head": {"ref": RAMO, "sha": TESTA}, "base": {"ref": "main"}}))
        self.assertEqual(uscita, 1)
        self.assertIn("non verso sviluppo", stampato)

    def test_giro_riuscito_senza_il_giudizio_di_sonar_dice_no(self):
        for passo in ("skipped", "failure", None):
            with self.subTest(passo):
                uscita, stampato = lancia(gh(jobs=lavori(sonar=passo)))
                self.assertEqual(uscita, 1)
                self.assertIn("Sonar", stampato)

    def test_conta_l_ultimo_giro_per_data_non_il_primo_dell_elenco(self):
        vecchio_verde = giro(alle="2026-12-09T10:05:00Z", numero=70)
        nuovo_rosso = giro(alle="2026-12-09T10:30:00Z", numero=71, esito="failure")
        uscita, stampato = lancia(gh(giri={"workflow_runs": [vecchio_verde, nuovo_rosso]}))
        self.assertEqual(uscita, 1)
        self.assertIn("giro rosso", stampato)
        self.assertIn("/runs/71", stampato)

    def test_giri_di_un_altro_ramo_o_non_di_richiesta_non_contano(self):
        altri = [giro(ramo="casa/claude-altro"), giro(evento="workflow_dispatch"), giro(evento="push")]
        uscita, stampato = lancia(gh(giri={"workflow_runs": altri}))
        self.assertEqual(uscita, 1)
        self.assertTrue(stampato.startswith("no: nessun giro"), stampato)

    def test_ora_senza_fuso_vale_come_utc(self):
        self.assertEqual(vpu._ora("2026-12-09T10:00:00"), datetime(2026, 12, 9, 10, tzinfo=UTC))
        self.assertEqual(vpu._ora("2026-12-09T11:00:00+01:00"), vpu._ora(COMMIT_ALLE))

    def test_il_nome_del_passo_di_sonar_e_quello_della_ci(self):
        ci = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn(f"- name: {vpu.PASSO_SONAR}", ci)
        self.assertIn("-Dsonar.qualitygate.wait=${{ github.event_name == 'pull_request' }}", ci)


class LeRigheDecidonoDopoIlVerde(unittest.TestCase):
    def test_con_il_giro_verde_una_riga_senza_prova_fa_dire_no(self):
        viste = []

        def misura(richiesta):
            viste.append(richiesta)
            return "righe nuove o cambiate non coperte da nessuna prova nella copia pubblica: tools/x.py:12"

        uscita, stampato = lancia(gh(), misura=misura)
        self.assertEqual(uscita, 1)
        self.assertEqual(stampato.splitlines()[0][:4], "no: ")
        self.assertIn("tools/x.py:12", stampato)
        self.assertEqual((viste[0].numero, viste[0].ramo, viste[0].testa, viste[0].base),
                         (12, RAMO, TESTA, "sviluppo"))
        self.assertEqual(viste[0].ora, datetime(2026, 12, 9, 10, tzinfo=UTC))

    def test_senza_il_giro_verde_le_righe_non_si_misurano(self):
        def misura(_richiesta):
            raise AssertionError("la misura delle righe parte solo dopo il verde della copia pubblica")

        self.assertEqual(lancia(gh(giri={"workflow_runs": []}), misura=misura)[0], 1)

    def test_git_che_non_risponde_durante_la_misura_esce_2(self):
        def misura(_richiesta):
            raise vpu.NonLetto("git fetch non riuscito: rete assente")

        uscita, stampato = lancia(gh(), misura=misura)
        self.assertEqual(uscita, 2)
        self.assertIn("rete assente", stampato)
        self.assertNotIn("sì", stampato)

    def test_senza_un_numero_spiega_come_si_usa(self):
        for argomenti in ((), ("12", "13"), ("ai/l93-prova",), ("-1",), ("١٢",)):
            with self.subTest(argomenti):
                finto = gh()
                self.assertEqual(lancia(finto, argomenti=argomenti)[0], 2)
                self.assertEqual(finto.chieste, [])

    def test_senza_dire_altro_usa_gh_vero_e_la_misura_vera(self):
        with mock.patch.object(vpu, "esito", return_value=vpu.Esito(True, "", LINK)) as chiamato, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(vpu.main(["12"]), 0)
        chiamato.assert_called_once_with(12, subprocess.run, vpu.misura_righe)


class ConIlNoNonSiUnisce(unittest.TestCase):
    """tools/unione_pr.py: il «sì» è il primo passo della ricetta, prima di ogni comando di unione."""

    def test_il_primo_passo_della_ricetta_chiede_il_si(self):
        passi = unione_pr.passi_pr(211, "ai/l93-prova", "/r", "Revisione")
        self.assertEqual(passi[0], {"nome": "verde della copia pubblica", "cartella": "/r",
                                    "comando": [sys.executable, "-m", "tools.verde_per_unire", "211"]})
        self.assertEqual([p["nome"] for p in passi].count("verde della copia pubblica"), 1)

    def test_con_no_non_parte_nessun_comando_di_unione(self):
        partiti = []

        def comando(passo):  # chi unisce lancia i passi in fila e si ferma al primo che non riesce
            partiti.append(passo["nome"])
            if passo["comando"][1:3] == ["-m", "tools.verde_per_unire"]:
                return lancia(gh(giri={"workflow_runs": [giro(esito="failure")]}),
                              argomenti=passo["comando"][3:])[0]
            return 0

        for passo in unione_pr.passi_pr(12, RAMO, "/r", "Revisione"):
            if comando(passo) != 0:
                break
        self.assertEqual(partiti, ["verde della copia pubblica"])

    def test_con_si_la_ricetta_va_avanti(self):
        passi = unione_pr.passi_pr(12, RAMO, "/r", "Revisione")
        self.assertEqual(lancia(gh(), argomenti=passi[0]["comando"][3:])[0], 0)
        self.assertEqual(passi[1]["comando"], ["tools/session_sync.sh", "start", "pr-12"])


class ContiSulleRighe(unittest.TestCase):
    def test_tagli_del_diff(self):
        diff = ("diff --git a/tools/a.py b/tools/a.py\n--- a/tools/a.py\n+++ b/tools/a.py\n"
                "@@ -3 +3,2 @@ def f():\n-x\n+y\n+z\n@@ -10,2 +10,0 @@\n-p\n-q\n@@ -20,0 +19,3 @@\n+r\n+s\n+t\n"
                "diff --git a/tools/via.py b/tools/via.py\n--- a/tools/via.py\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-a\n-b\n"
                "diff --git a/tools/b.py b/tools/b.py\n--- /dev/null\n+++ b/tools/b.py\n@@ -0,0 +1 @@\n+nuovo\n")
        self.assertEqual(vpu.tagli_del_diff(diff), {"tools/a.py": [(3, 1, 3, 2), (10, 2, 10, 0), (20, 0, 19, 3)],
                                                    "tools/b.py": [(0, 0, 1, 1)]})

    def test_nuovo_numero_di_una_riga_vecchia(self):
        tagli = [(3, 1, 3, 2), (10, 2, 10, 0), (20, 0, 19, 3)]
        self.assertEqual(vpu.nuovo_numero(tagli, 2), 2)       # prima di ogni taglio
        self.assertIsNone(vpu.nuovo_numero(tagli, 3))         # cambiata
        self.assertEqual(vpu.nuovo_numero(tagli, 4), 5)       # una riga in più sopra
        self.assertIsNone(vpu.nuovo_numero(tagli, 10))        # tolta
        self.assertIsNone(vpu.nuovo_numero(tagli, 11))        # tolta
        self.assertEqual(vpu.nuovo_numero(tagli, 12), 11)     # +1 e -2
        self.assertEqual(vpu.nuovo_numero(tagli, 20), 19)     # l'aggiunta arriva dopo la riga 20
        self.assertEqual(vpu.nuovo_numero(tagli, 21), 23)     # +1, -2, +3
        self.assertEqual(vpu.nuovo_numero([], 7), 7)

    def test_moduli_importati_da_una_prova(self):
        testo = ("import os\nimport tools.uno, tools.due as d\nfrom tools import tre, quattro\n"
                 "from tools.hooks import cinque\nfrom . import sei\n\n\ndef f():\n    import orchestrator\n")
        trovati = vpu.moduli_importati(testo)
        for atteso in ("tools/uno.py", "tools/due.py", "tools/tre.py", "tools/quattro.py", "tools/hooks/cinque.py",
                       "orchestrator.py", "os.py"):
            self.assertIn(atteso, trovati)
        self.assertEqual(vpu.moduli_importati("def rotto(:\n"), set())

    def test_elenco_corto_e_lungo(self):
        self.assertEqual(vpu._elenco(["a", "b"]), "a, b")
        self.assertEqual(vpu._elenco([str(n) for n in range(vpu.MASSIMO + 2)]).split(", ")[-1],
                         f"{vpu.MASSIMO - 1} e altre 2")


CODICE = "def segno(n):\n    if n > 0:\n        return 1\n    return -1\n"
PROVA = ("import unittest\n\nfrom tools import conto\n\n\nclass T(unittest.TestCase):\n"
         "    def test_positivo(self):\n        self.assertEqual(conto.segno(2), 1)\n\n"
         "    def test_negativo(self):\n        self.assertEqual(conto.segno(-2), -1)\n")
SOLO_POSITIVO = PROVA.split("    def test_negativo")[0]
DOPPIO = "\n\ndef doppio(n):\n    return n * 2\n"
PROVA_DOPPIO = "\n    def test_doppio(self):\n        self.assertEqual(conto.doppio(2), 4)\n"


class LavoroUnitoDaVero(unittest.TestCase):
    """Progetto finto con git, unittest e coverage veri: un «origin», il ramo sviluppo e un lavoro ai/prova."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        radice = Path(tmp.name).resolve()
        self.casa = radice / "casa"
        ambiente = mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "1"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        con_recinto_finto(self, vero=True)  # B42: la misura passa dal recinto, che non c'è dappertutto
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(radice / "origine.git")], check=True)
        subprocess.run(["git", "init", "-q", "-b", "sviluppo", str(self.casa)], check=True)
        self.git("remote", "add", "origin", str(radice / "origine.git"))
        self.scrivi("tools/__init__.py", "")
        self.scrivi("tests/__init__.py", "")
        self.scrivi(promuovi.MANIFESTO, "tools/\ntests/\n")
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tests/test_conto.py", PROVA)
        self.salva("base")
        self.git("push", "-q", "origin", "sviluppo")

    def git(self, *args):
        r = subprocess.run(["git", "-c", "user.name=p", "-c", "user.email=p@example.com", "-c", "commit.gpgsign=false",
                            *args], cwd=self.casa, check=True, capture_output=True, text=True)
        return r.stdout.strip()

    def scrivi(self, nome, testo):
        file = self.casa / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo, encoding="utf-8")

    def salva(self, messaggio):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", messaggio)

    def lavoro(self, **file):
        """Il lavoro ai/prova con i file dati (None lo toglie), spinto su origin: torna la richiesta che lo porta."""
        self.git("checkout", "-q", "-b", "ai/prova")
        for nome, testo in file.items():
            nome = nome.replace("__", "/") + ".py"
            if testo is None:
                (self.casa / nome).unlink()
            else:
                self.scrivi(nome, testo)
        self.salva("lavoro")
        self.git("push", "-q", "origin", "ai/prova")
        testa = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "sviluppo")
        return vpu.Richiesta(1, "ai/prova", testa, "sviluppo", datetime(2026, 12, 9, tzinfo=UTC))

    def misura(self, richiesta):
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()) as schermo:
            motivo = vpu.misura_righe(richiesta, self.casa)
        self.assertEqual(schermo.getvalue(), "")  # sull'uscita normale resta solo la risposta del comando
        return motivo

    def test_lavoro_con_le_sue_prove_passa_e_non_lascia_niente(self):
        create = []
        vera = tempfile.mkdtemp

        def ricorda(*args, **kw):
            create.append(Path(vera(*args, **kw)))
            return str(create[-1])

        richiesta = self.lavoro(tools__conto=CODICE + DOPPIO, tests__test_conto=PROVA + PROVA_DOPPIO)
        prima = self.git("for-each-ref")
        with mock.patch.object(vpu.tempfile, "mkdtemp", ricorda):
            self.assertIsNone(self.misura(richiesta))
        self.assertTrue(create)
        self.assertEqual([c for c in create if c.exists()], [])
        self.assertEqual(len(self.git("worktree", "list", "--porcelain").split("\n\n")), 1)
        self.assertEqual(self.git("status", "--porcelain"), "")
        rami = self.git("for-each-ref", "--format=%(refname)", "refs/heads")
        self.assertEqual(rami.split(), ["refs/heads/ai/prova", "refs/heads/sviluppo"])
        self.assertEqual(self.git("for-each-ref", "refs/heads", "refs/tags"), "\n".join(
            riga for riga in prima.splitlines() if "refs/remotes/" not in riga))

    def test_riga_nuova_che_nessuna_prova_esegue(self):
        motivo = self.misura(self.lavoro(tools__conto=CODICE + DOPPIO))
        self.assertIn("righe nuove o cambiate non coperte", motivo)
        self.assertIn("tools/conto.py:8", motivo)

    def test_riga_vecchia_che_perde_la_sua_prova(self):
        motivo = self.misura(self.lavoro(tests__test_conto=SOLO_POSITIVO))
        self.assertIn("righe vecchie", motivo)
        self.assertIn("tools/conto.py:4", motivo)
        self.assertNotIn("tools/conto.py:3", motivo)

    def test_riga_vecchia_persa_si_dice_con_il_numero_di_adesso(self):
        in_testa = "def doppio(n):\n    return n * 2\n\n\n"
        motivo = self.misura(self.lavoro(tools__conto=in_testa + CODICE, tests__test_conto=SOLO_POSITIVO + PROVA_DOPPIO))
        self.assertIn("righe vecchie", motivo)
        self.assertIn("tools/conto.py:8", motivo)
        self.assertNotIn("tools/conto.py:4", motivo)

    def test_prova_tolta_lascia_tutte_le_righe_vecchie_senza_prova(self):
        motivo = self.misura(self.lavoro(tests__test_conto=None))
        self.assertIn("righe vecchie", motivo)
        for riga in (1, 2, 3, 4):
            self.assertIn(f"tools/conto.py:{riga}", motivo)

    def test_riga_vecchia_cambiata_dal_lavoro_non_e_una_riga_persa(self):
        cambiato = CODICE.replace("    return -1\n", "    return -1 * 1\n")
        self.assertIsNone(self.misura(self.lavoro(tools__conto=cambiato)))

    def test_lavoro_senza_codice_misurato_passa(self):
        self.assertIsNone(self.misura(self.lavoro(docs__pagina="una pagina\n")))

    def test_lavoro_in_conflitto_con_sviluppo(self):
        richiesta = self.lavoro(tools__conto=CODICE.replace("return 1", "return 10"))
        self.scrivi("tools/conto.py", CODICE.replace("return 1", "return 100"))
        self.salva("sviluppo va avanti sulla stessa riga")
        self.git("push", "-q", "origin", "sviluppo")
        motivo = self.misura(richiesta)
        self.assertIn("conflitto con sviluppo", motivo)
        self.assertIn("tools/conto.py", motivo)
        self.assertEqual(len(self.git("worktree", "list", "--porcelain").split("\n\n")), 1)

    def test_si_misura_il_lavoro_unito_a_sviluppo_di_adesso(self):
        richiesta = self.lavoro(tools__conto=CODICE + DOPPIO, tests__test_conto=PROVA + PROVA_DOPPIO)
        self.scrivi("tests/test_conto.py", SOLO_POSITIVO)  # intanto sviluppo ha perso una prova: non è colpa del lavoro
        self.salva("sviluppo va avanti")
        self.git("push", "-q", "origin", "sviluppo")
        self.git("reset", "-q", "--hard", "HEAD~1")  # la cartella locale resta indietro: conta origin
        motivo = self.misura(richiesta)
        self.assertIn("conflitto con sviluppo", motivo)
        self.assertIn("tests/test_conto.py", motivo)

    def test_sviluppo_gia_rosso_fa_entrare_il_lavoro_che_lo_rimette_verde(self):
        self.scrivi("tests/test_conto.py", PROVA.replace("conto.segno(-2), -1", "conto.segno(-2), -7"))
        self.salva("sviluppo rosso")
        self.git("push", "-q", "origin", "sviluppo")
        self.assertIsNone(self.misura(self.lavoro(tests__test_conto=PROVA)))

    def test_prove_rosse_sul_lavoro_unito(self):
        rotta = PROVA.replace("conto.segno(-2), -1", "conto.segno(-2), -7")
        motivo = self.misura(self.lavoro(tests__test_conto=rotta))
        self.assertIn("falliscono", motivo)

    def test_git_che_non_scarica_non_fa_dire_niente(self):
        richiesta = self.lavoro(tools__conto=CODICE + DOPPIO, tests__test_conto=PROVA + PROVA_DOPPIO)
        self.git("remote", "set-url", "origin", str(self.casa / "non-esiste.git"))
        with self.assertRaisesRegex(vpu.NonLetto, "git fetch"):
            self.misura(richiesta)

    def test_commit_della_richiesta_che_non_c_e_piu(self):
        richiesta = self.lavoro(tools__conto=CODICE + DOPPIO, tests__test_conto=PROVA + PROVA_DOPPIO)
        sparito = vpu.Richiesta(1, "ai/prova", "b" * 40, "sviluppo", richiesta.ora)
        with self.assertRaisesRegex(vpu.NonLetto, "git merge-tree"):
            self.misura(sparito)

    def test_file_che_dopo_non_viaggia_nella_copia_non_si_misura(self):
        self.scrivi(promuovi.MANIFESTO, "tests/\n")
        self.salva("tools fuori dalla copia pubblica")
        self.git("push", "-q", "origin", "sviluppo")
        self.assertIsNone(self.misura(self.lavoro(tests__test_conto=SOLO_POSITIVO)))


class RigheVecchieConMisureFinte(unittest.TestCase):
    """I casi che con le prove vere non capitano: si danno al conto due misure già fatte."""

    def perse(self, prima, dopo, tagli=None):
        return vpu.perse_in_un_file("tools/a.py", prima, dopo, tagli or [])

    def test_riga_che_dopo_non_e_piu_un_istruzione_non_e_persa(self):
        self.assertEqual(self.perse({1: 1, 2: 3}, {1: 1}), [])

    def test_file_che_dopo_nessuna_prova_esegue_perde_tutto(self):
        self.assertEqual(self.perse({1: 1, 2: 0, 3: 2}, None), ["tools/a.py:1", "tools/a.py:3"])

    def test_riga_gia_scoperta_nella_base_non_conta(self):
        self.assertEqual(self.perse({1: 1, 2: 0}, {1: 1, 2: 0}), [])

    def test_riga_spostata_si_cerca_al_posto_nuovo(self):
        self.assertEqual(self.perse({1: 1, 5: 1}, {1: 1, 5: 1, 7: 0}, [(2, 0, 3, 2)]), ["tools/a.py:7"])


class ErroriDiMisura(unittest.TestCase):
    def test_misura_che_non_riesce_diventa_il_motivo(self):
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(vpu.test_mirati, "file_cambiati", return_value=["tools/unione_pr.py"]), \
                mock.patch.object(vpu.sonar_copertura, "copia_pubblica",
                                  side_effect=sonar_copertura.CoperturaNonLetta("non misurato: copia rotta")):
            (Path(t) / "tools").mkdir()
            (Path(t) / "tools" / "unione_pr.py").write_text("x = 1\n", encoding="utf-8")
            (Path(t) / "tests").mkdir()
            self.assertEqual(vpu.righe_vecchie_perse(Path(t), Path(t), "sviluppo"), "non misurato: copia rotta")


class CasiDiConfine(unittest.TestCase):
    def test_riga_aggiunta_che_sembra_l_inizio_di_un_file_non_confonde_i_tagli(self):
        diff = ("diff --git a/tools/a.py b/tools/a.py\n--- a/tools/a.py\n+++ b/tools/a.py\n"
                "@@ -2 +2 @@\n--- vecchia\n+++ nuova\n@@ -9,0 +10 @@\n+x\n")
        self.assertEqual(vpu.tagli_del_diff(diff), {"tools/a.py": [(2, 1, 2, 1), (9, 0, 10, 1)]})

    def test_giro_riuscito_senza_il_passo_di_sonar_dice_no(self):
        for passi in ("boh", [], [{"name": "Test con misura della copertura", "conclusion": "success"}, "boh"]):
            with self.subTest(passi):
                uscita, stampato = lancia(gh(jobs={"jobs": [{"id": 501, "conclusion": "success", "steps": passi}]}))
                self.assertEqual(uscita, 1)
                self.assertIn("Sonar", stampato)
                self.assertIn("assente", stampato)

    def test_due_lavori_nel_giro_e_sonar_riuscito_in_uno_solo_dice_no(self):
        due = {"jobs": lavori()["jobs"] + lavori(sonar="failure", numero=502)["jobs"]}
        self.assertEqual(lancia(gh(jobs=due))[0], 1)

    def test_git_che_non_parte_non_fa_dire_niente(self):
        chiesta = vpu.Richiesta(1, "ai/prova", TESTA, "sviluppo", datetime(2026, 12, 9, tzinfo=UTC))
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(vpu.subprocess, "run", side_effect=OSError("git non c'è")), \
                self.assertRaisesRegex(vpu.NonLetto, "git fetch"):
            vpu.misura_righe(chiesta, Path(t))

    def test_commit_o_ramo_con_la_forma_di_un_opzione_non_arrivano_a_git(self):
        quando = datetime(2026, 12, 9, tzinfo=UTC)
        for chiesta in (vpu.Richiesta(1, "ai/prova", "--upload-pack=x", "sviluppo", quando),
                        vpu.Richiesta(1, "--upload-pack=x", TESTA, "sviluppo", quando)):
            with self.subTest(chiesta), mock.patch.object(vpu.subprocess, "run") as partito, \
                    self.assertRaises(ValueError):
                vpu.misura_righe(chiesta, Path("."))
            partito.assert_not_called()

    def test_lanciato_come_comando_senza_numero_esce_2(self):
        with mock.patch.dict(sys.modules), mock.patch.object(sys, "argv", ["verde_per_unire"]), \
                contextlib.redirect_stdout(io.StringIO()) as schermo, self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.verde_per_unire", None)
            runpy.run_module("tools.verde_per_unire", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)
        self.assertTrue(schermo.getvalue().startswith("no: "), schermo.getvalue())


if __name__ == "__main__":
    unittest.main()
