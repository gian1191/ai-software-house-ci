"""O35: una checklist sola su Telegram, solo se c'è una novità, e «non so» quando non si riesce a leggere."""
import base64
import contextlib
import fcntl
import io
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.github_dei_giri import ALTRO, INIZIO, SHA, GitHubFinto
from tools import checklist_lavori, giri_da_oracle, notifica_mac, telegram_testi
from tools.verde_per_unire import PRIVATO

VUOTA = "INIZIO\nFINE\n"
PROMOSSO = "5bbb1139"
UNITO = "e" * 40


def verdetto(numero=1, quando="20270115-0930", esito="VERDE", ramo="ai/l1-tema", punta=SHA, meta=""):
    return f"VOTO {numero}-{quando}.txt\nVERDETTO: {esito}\n{meta}richiesta: {numero}   ramo: {ramo}\npunta del ramo provata: {punta}\n"


class Mondo(GitHubFinto):
    """GitHub, il Mac e la macchina Oracle, tutti finti."""

    def __init__(self):
        super().__init__()
        self.unite: list[dict] = []
        self.main = f"Promozione da sviluppo {PROMOSSO}: Unisce la PR 7"
        self.confronto = "behind"
        self.portineria = "- Prossima sessione da aprire: L516 (O36), oracle, agente fabbro.\n"
        self.vps: str | None = VUOTA
        self.ps: str | None = "/usr/libexec/altro --chiave segretissima\n"
        self.lanciati: list[list[str]] = []

    def unita(self, numero, titolo, quando, **cambi):
        self.unite.append({"number": numero, "title": titolo, "merged_at": quando, "merge_commit_sha": UNITO,
                           "head": {"ref": f"ai/l{numero}-tema"}, "body": f"Ordine O{numero} (sessione L{numero})"} | cambi)

    def __call__(self, comando, input=None, **scelte):
        if comando[0] not in ("ssh", "ps", "/bin/sh"):
            return super().__call__(comando, input, **scelte)
        self.lanciati.append(comando)
        uscita = self.ps if comando[0] == "ps" else self.vps
        if uscita is None:
            raise subprocess.TimeoutExpired(comando, 1)
        return SimpleNamespace(returncode=0, stdout=uscita, stderr="")

    def risposta(self, percorso):
        privato = f"repos/{PRIVATO}/"
        if percorso.startswith(privato + "pulls?state=closed"):
            return self.unite
        if percorso == privato + "commits/main":
            return {"sha": "d" * 40, "commit": {"message": self.main}}
        if percorso.startswith(privato + "compare/"):
            return {"status": self.confronto}
        if percorso.startswith(privato + "contents/cervello/PORTINERIA.md"):
            return {"encoding": "base64", "content": base64.b64encode(self.portineria.encode()).decode()}
        return super().risposta(percorso)


class Base(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.registri = Path(temporanea.name)
        self.mondo = Mondo()
        self.adesso = INIZIO + 3600
        self.telegram = True
        self.mandate: list[str] = []
        self.computer = "mac"

    def manda(self, testo):
        if self.telegram:
            self.mandate.append(testo)
        return self.telegram

    def gira(self, *argomenti, dopo=600):
        self.adesso += dopo
        detto = io.StringIO()
        with mock.patch("tools.sistema.nome", return_value=self.computer), mock.patch("time.time", return_value=self.adesso), \
                contextlib.redirect_stdout(detto), contextlib.redirect_stderr(detto):
            self.uscita = checklist_lavori.main(list(argomenti), self.registri, self.mondo, self.manda)
        return detto.getvalue()

    def righe(self):
        """Le righe dell'ultima checklist mandata, senza la prima (l'ora) e l'ultima («Tu»)."""
        prima, *righe, ultima = self.mandate[-1].splitlines()
        self.assertRegex(prima, r"^Checklist dei lavori, ore \d\d:\d\d$")
        self.assertEqual(ultima, "Tu: niente")
        return righe

    def richiesta(self, numero=1, titolo="Per: provare", **cambi):
        self.mondo.richiesta(numero, title=titolo, body="Ordine O1, sessione L1.", **cambi)


class SoloSeCENovita(Base):
    def test_uguale_non_manda_niente_anche_se_passa_il_tempo_e_dopo_un_riavvio(self):
        self.gira()
        self.assertEqual(len(self.mandate), 1)
        for dopo in (60, 600, 86400):
            self.assertIn("Niente di nuovo", self.gira(dopo=dopo))
        self.assertEqual((len(self.mandate), self.uscita), (1, 0))

    def test_tre_cambi_insieme_sono_un_messaggio_solo(self):
        self.gira()
        self.richiesta()
        self.mondo.unita(7, "Per: sette", "2026-12-29T20:00:00Z")
        self.mondo.vps = "INIZIO\nCORRE 1\nFINE\n"
        self.gira()
        self.gira()
        self.assertEqual(len(self.mandate), 2)
        self.assertEqual(self.righe(), ["✓ O7, richiesta 7 (sette): in sviluppo, non ancora in main",
                                        "✱ O1, richiesta 1 (provare): aspetta il suo giro (GitHub), prova di unione in corso (VPS)",
                                        "○ O36, sessione L516"])

    def test_due_lavori_entrati_nello_stesso_secondo_restano_in_ordine(self):
        for numero in (7, 8):  # GitHub li elenca per ultimo cambio: un commento basta a girarli
            self.mondo.unita(numero, "Per: fatto", "2026-12-29T20:00:00Z")
        self.gira()
        self.mondo.unite.reverse()
        self.assertIn("Niente di nuovo", self.gira())

    def test_telegram_che_non_risponde_si_riprova_al_giro_dopo(self):
        self.telegram = False
        self.assertIn("riprovo", self.gira())
        self.assertEqual(self.uscita, 1)
        self.telegram = True
        self.gira()
        self.gira()
        self.assertEqual(len(self.mandate), 1)

    def test_un_lavoro_fermo_da_mezz_ora_si_dice_una_volta(self):
        self.richiesta()
        self.mondo.giro()
        for _ in range(9):
            self.gira()
        self.assertEqual(len(self.mandate), 2)
        self.assertIn("✱ O1, richiesta 1 (provare): giro verde (GitHub), aspetta di entrare, uguale da più di mezz'ora", self.righe())

    def test_fermo_si_dice_anche_con_una_prova_finita_o_in_fila_ma_non_mentre_gira(self):
        self.richiesta()
        self.mondo.giro()
        for vps, attese in ((verdetto(), 1), (verdetto(esito="ROSSO"), 1), ("CODA 1\n", 1), ("CORRE 1\n", 0)):
            with self.subTest(vps=vps):
                self.mandate.clear()
                self.mondo.vps = f"INIZIO\n{vps}FINE\n"
                for _ in range(9):
                    self.gira()
                self.assertEqual(sum("uguale da più di mezz'ora" in testo for testo in self.mandate), attese)
                self.assertEqual(len(self.mandate), 1 + attese)

    def test_un_non_so_in_mezzo_non_fa_ripartire_il_conto_e_una_richiesta_chiusa_si_dimentica(self):
        self.richiesta()
        self.mondo.giro()
        self.gira()
        self.mondo.guasti = {"pulls/1"}
        self.gira(dopo=1000)
        self.assertIn("✱ O1, richiesta 1 (provare): non so (GitHub)", self.righe())
        self.mondo.guasti = set()
        self.gira(dopo=1000)
        self.assertIn("uguale da più di mezz'ora", self.mandate[-1])
        self.mondo.richieste.clear()
        self.gira()
        self.assertEqual(json.loads((self.registri / checklist_lavori.REGISTRO).read_text())["attese"], {})

    def test_mostra_non_manda_e_non_ricorda(self):
        self.assertIn("○ O36, sessione L516\nTu: niente", self.gira("--mostra"))
        self.assertEqual((self.mandate, list(self.registri.iterdir())), ([], []))

    def test_due_giri_insieme_no_e_una_parola_sbagliata_si_dice(self):
        with open((self.registri / checklist_lavori.REGISTRO).with_suffix(".blocco"), "w") as blocco:
            fcntl.flock(blocco, fcntl.LOCK_EX)
            self.assertIn("già in corso", self.gira())
        self.assertIn("--mostra", self.gira("--altro"))
        self.assertEqual((self.uscita, self.mandate), (2, []))


class InMainSiDiceUnaVolta(Base):
    """Titolare, 30/12/2026: «Se una cosa sta in main non è che mi ripeto nel messaggio successivo»."""

    IN_MAIN = "✓ O7, richiesta 7 (sette): in main"

    def setUp(self):
        super().setUp()
        self.mondo.portineria = "niente"
        self.mondo.confronto = "ahead"
        self.mondo.unita(5, "Per: vecchio", "2026-12-28T20:00:00Z")
        self.gira()  # la prima volta: il vecchio è già in main e non si racconta

    def test_la_prima_volta_quello_che_e_gia_in_main_non_si_dice(self):
        self.assertEqual(self.righe(), ["✓ nessun lavoro aperto"])

    def test_resta_finche_aspetta_poi_in_main_una_volta_e_basta(self):
        self.mondo.unita(7, "Per: sette", "2026-12-29T20:00:00Z")
        self.mondo.confronto = "behind"
        self.gira()
        self.richiesta()
        self.gira()
        self.assertIn("✓ O7, richiesta 7 (sette): in sviluppo, non ancora in main", self.righe())
        self.mondo.confronto = "ahead"
        self.gira()
        self.assertEqual(self.righe(), [self.IN_MAIN, "✱ O1, richiesta 1 (provare): aspetta il suo giro (GitHub)"])
        self.assertIn("Niente di nuovo", self.gira())  # la riga che sparisce non è una novità
        self.richiesta(2)
        self.gira()
        self.assertEqual((len(self.mandate), [riga[0] for riga in self.righe()]), (5, ["✱", "✱"]))

    def test_entrato_e_gia_in_main_fra_due_giri_si_dice(self):
        self.mondo.unita(7, "Per: sette", "2026-12-29T20:00:00Z")
        self.gira()
        self.assertEqual(self.righe(), [self.IN_MAIN])

    def test_se_telegram_tace_l_arrivo_in_main_si_ridice(self):
        self.mondo.unita(7, "Per: sette", "2026-12-29T20:00:00Z")
        self.telegram = False
        self.gira()
        self.telegram = True
        self.gira()
        self.assertEqual(self.righe(), [self.IN_MAIN])
        self.assertIn("Niente di nuovo", self.gira())

    def test_un_commento_su_un_lavoro_vecchio_non_lo_riporta_e_mostra_non_sposta_il_segno(self):
        self.mondo.unita(3, "Per: vecchissimo", "2026-12-01T20:00:00Z")
        self.assertIn("Niente di nuovo", self.gira())
        self.mondo.unita(7, "Per: sette", "2026-12-29T20:00:00Z")
        self.assertIn(self.IN_MAIN, self.gira("--mostra"))
        self.gira()
        self.assertEqual(self.righe(), [self.IN_MAIN])

    def test_a_github_si_chiede_solo_finche_serve(self):
        for numero in (7, 8, 9):
            self.mondo.unita(numero, "Per: fatto", f"2026-12-29T2{numero - 6}:00:00Z")
        chiesti = []
        vera = self.mondo.risposta
        self.mondo.risposta = lambda percorso: (chiesti.append(percorso), vera(percorso))[1]
        self.gira()
        self.assertEqual((sum("compare/" in percorso for percorso in chiesti), len(self.righe())), (1, 3))
        chiesti.clear()
        self.gira()
        self.assertFalse([percorso for percorso in chiesti if "compare/" in percorso])

    def test_un_segno_rovinato_e_come_la_prima_volta(self):
        registro = self.registri / checklist_lavori.REGISTRO
        for rovinato in ("x", [1, 2], ["2026"], None):
            with self.subTest(rovinato=rovinato):
                registro.write_text(json.dumps(json.loads(registro.read_text()) | {"in_main": rovinato}))
                self.assertIn("Niente di nuovo", self.gira())
                self.assertEqual(json.loads(registro.read_text())["in_main"], ["2026-12-28T20:00:00Z", 5])


class CheCosaDice(Base):
    def riga(self, **cambi):
        self.richiesta(**cambi)
        self.gira()
        return next(riga for riga in self.righe() if riga.startswith("✱"))

    def test_giro_rosso_in_corso_e_non_so(self):
        self.mondo.giro(fine="failure")
        self.assertIn("giro rosso (GitHub)", self.riga())
        self.mondo.giri[0]["status"] = "in_progress"
        self.gira()
        self.assertIn("giro in corso (GitHub)", self.mandate[-1])
        self.mondo.guasti = {"actions/runs"}
        self.gira()
        self.assertIn("giro: non so (GitHub)", self.mandate[-1])
        self.assertNotIn("verde", self.mandate[-1])

    def test_github_muto_e_non_so_e_la_checklist_parte_lo_stesso(self):
        self.mondo.guasti = {"repos/"}
        self.gira()
        self.assertEqual(self.righe(), ["✱ GitHub: non so"])

    def test_una_risposta_strana_di_github_e_non_so(self):
        self.mondo.portineria = "?"
        self.mondo.unite = [{"merged_at": "2026-12-29T20:00:00Z", "title": "Per: x"}]  # senza numero
        self.gira()
        self.assertEqual(self.righe(), ["✱ GitHub: non so"])

    def test_la_macchina_che_non_risponde_e_non_so_mai_ferma(self):
        for guasto in (None, "", "INIZIO\nCORRE 1\n"):
            with self.subTest(guasto=guasto):
                self.mondo.vps = guasto
                self.assertIn("✱ VPS: non so\n", self.gira("--mostra"))

    def test_se_tace_la_macchina_le_richieste_si_dicono_lo_stesso(self):
        self.mondo.vps = None
        self.assertEqual(self.riga(), "✱ O1, richiesta 1 (provare): aspetta il suo giro (GitHub)")
        self.assertIn("✱ VPS: non so", self.righe())

    def test_un_comando_che_esce_male_e_non_so(self):
        esito = SimpleNamespace(returncode=255, stdout="INIZIO\nFINE\n", stderr="un indirizzo")
        self.assertIsNone(checklist_lavori._uscita(["ssh"], lambda *_, **__: esito))

    def test_un_lavoro_riservato_non_si_racconta(self):
        riga = self.riga(titolo="Per (riservato): il buco X")
        self.assertEqual(riga, "✱ un lavoro della casa: aspetta il suo giro (GitHub)")
        self.mondo.unita(7, "Per (riservato): il buco Y", "2026-12-29T20:00:00Z")
        self.mondo.vps = "INIZIO\nCORRE 7\nFINE\n"
        self.gira()
        self.assertNotRegex(self.mandate[-1], r"buco|O7|richiesta|L1\b")
        self.assertIn("✱ un lavoro della casa: prova di unione in corso (VPS)", self.righe())

    def test_senza_ordine_scritto_si_dice_la_sessione_e_un_titolo_lungo_si_taglia(self):
        pr = {"number": 5, "title": "Per: " + "parola " * 20, "head": {"ref": "ai/l482-tema"}, "body": "Dopo l'ordine O05c, sessione L3"}
        self.assertRegex(checklist_lavori.nome(pr), r"^sessione L482, richiesta 5 \(parola .{40,55}…\)$")
        self.assertEqual(checklist_lavori.nome(pr | {"head": {"ref": "ai/tema"}, "title": "Per: x"}), "richiesta 5 (x)")
        self.assertEqual(checklist_lavori.nome(pr | {"title": None}), "un lavoro della casa")

    def test_non_ancora_in_main_o_non_so(self):
        self.mondo.unita(7, "Per: sette", "2026-12-29T20:00:00Z")
        for confronto, guasti, main, attesa in (
                ("diverged", set(), self.mondo.main, "in sviluppo, non ancora in main"),
                ("ahead", {"compare/"}, self.mondo.main, "in sviluppo; in main non so"),
                ("ahead", {"commits/main"}, self.mondo.main, "in sviluppo; in main non so"),
                ("ahead", set(), "un messaggio diverso", "in sviluppo; in main non so")):
            with self.subTest(attesa=attesa, confronto=confronto):
                self.mondo.confronto, self.mondo.guasti, self.mondo.main = confronto, guasti, main
                self.assertIn(f"✓ O7, richiesta 7 (sette): {attesa}\n", self.gira("--mostra"))

    def test_mai_piu_di_dodici_righe_e_prima_i_lavori_in_corso(self):
        for numero in range(20, 25):
            self.mondo.unita(numero, "Per: fatto", f"2026-12-29T{numero}:00:00Z")
        for numero in range(1, 9):
            self.richiesta(numero)
        self.gira()
        self.assertEqual([riga[0] for riga in self.righe()], ["✓"] + ["✱"] * 8 + ["○"])
        self.assertEqual(self.righe()[0], "✓ 5 lavori già entrati")
        self.mondo.richieste.pop()
        self.gira()
        self.assertIn("richiesta 24", self.righe()[0])
        self.assertEqual(self.righe()[1], "✓ e altri 4 lavori già entrati")
        for numero in range(9, 14):
            self.richiesta(numero)
        self.gira()
        self.assertEqual((len(self.mandate[-1].splitlines()), self.righe()[-1]), (12, "✱ e altri 5"))

    def test_il_prossimo_non_si_ripete_se_e_gia_aperto_e_senza_niente_lo_si_dice(self):
        self.mondo.portineria = "- Prossima sessione da aprire: L1 (O1), oracle\n"
        self.richiesta()
        self.gira()
        self.assertNotIn("○", self.mandate[-1])
        self.mondo.richieste.clear()
        self.mondo.portineria = "niente"
        self.gira()
        self.assertEqual(self.righe(), ["✓ nessun lavoro aperto"])


class LaMacchinaEIlMac(Base):
    def riga(self, vps):
        self.mondo.vps = f"INIZIO\n{vps}FINE\n"
        return next(riga for riga in self.gira("--mostra").splitlines() if riga.startswith("✱ O1,"))

    def test_in_fila_in_corso_verde_rossa_e_una_meta(self):
        self.richiesta()
        self.assertIn("prova di unione in fila (VPS)", self.riga("CODA 1\n"))
        self.assertIn("prova di unione in corso (VPS)", self.riga("CODA 1\nCORRE 1\n"))
        self.assertIn("prova di unione verde (VPS)", self.riga(verdetto() + verdetto(quando="20270115-0800", esito="ROSSO")))
        self.assertIn("prova di unione rossa (VPS, una metà)", self.riga(verdetto(esito="ROSSO", meta="META della prova: seconda\n")))

    def test_un_verdetto_di_un_altro_salvataggio_o_rovinato_non_vale(self):
        self.richiesta()
        for voto in (verdetto(punta=ALTRO), "VOTO 1-20279999-9999.txt\n" + verdetto().partition("\n")[2], "VOTO 1-20270115-0930.txt\nVERDETTO: VERDE\n"):
            with self.subTest(voto=voto):
                self.assertNotIn("prova", self.riga(voto).replace("(provare)", ""))

    def test_una_prova_di_gruppo_vale_solo_se_partita_dopo_l_arrivo(self):
        self.richiesta()  # arrivata il 15/1/2027 alle 9:00 di Roma
        gruppo = {"ramo": "prove-insieme", "punta": ALTRO}
        self.assertIn("prova di unione verde", self.riga(verdetto(quando="20270115-0930", **gruppo)))
        self.assertNotIn("prova di unione", self.riga(verdetto(quando="20270115-0859", **gruppo)))
        self.mondo.guasti = {"activity"}
        self.assertNotIn("prova di unione", self.riga(verdetto(quando="20270115-0930", **gruppo)))

    def test_che_cosa_fa_il_mac_senza_dire_altro(self):
        self.mondo.ps = ("/casa/.venv/bin/python -m tools.controlli_pubblici pr ai/l1-tema sviluppo\n"
                         "/x/Python.app/Contents/MacOS/Python -m tools.load_guard run suite -- bash x\n"
                         "/casa/.venv/bin/python -u start_house.py --token segretissimo\ngrep start_house.py\n")
        self.gira()
        self.assertEqual(self.righe()[:3], ["✱ Mac: la casa sta lavorando", "✱ Mac: sta mandando un giro pubblico", "✱ Mac: prove pesanti in corso o in fila"])
        self.assertNotIn("segretissimo", self.mandate[-1])
        self.mondo.ps = None
        self.gira()
        self.assertIn("✱ Mac: non so", self.righe())

    def test_dal_mac_un_comando_solo_fisso_e_da_linux_guarda_se_stessa(self):
        self.gira()
        self.assertEqual([comando[0] for comando in self.mondo.lanciati], ["ssh", "ps"])
        self.assertEqual(self.mondo.lanciati[0], checklist_lavori.DA_LONTANO)
        self.assertIn("BatchMode=yes", self.mondo.lanciati[0])
        self.mondo.lanciati.clear()
        self.computer = "linux"
        self.assertIn("Niente di nuovo", self.gira())  # stesse righe: sui due computer la checklist è uguale
        self.assertEqual(self.mondo.lanciati, [checklist_lavori.DA_QUI])

    def test_sulla_macchina_oracle_le_richieste_si_leggono_con_l_aiutante(self):
        self.computer = "linux"
        self.richiesta()
        altro = Mondo()
        altro.richiesta(2, title="Per: due")

        @contextlib.contextmanager
        def collegato(esegui):
            self.assertIs(esegui, self.mondo)
            yield altro
        with mock.patch.object(giri_da_oracle, "pronto", return_value=True):
            with mock.patch("tools.aiutante_richieste.collegato", collegato):
                self.assertIn("richiesta 2 (due)", self.gira("--mostra"))
            with mock.patch("tools.aiutante_richieste.collegato", side_effect=giri_da_oracle.NonPronto("manca")):
                self.assertIn("richiesta 1 (provare)", self.gira("--mostra"))


class IlComandoFisso(unittest.TestCase):
    """Il comando vero, con /bin/sh, su un `ps` finto e una cartella finta."""

    def lancia(self, casa: Path) -> str:
        finti = casa / "bin"
        finti.mkdir()
        elenco = ("bash /x/attrezzi/dentro.sh 11 ai/l1-tema " + SHA,
                  "/x/python -m tools.load_guard run suite -- bash /x/attrezzi/dentro.sh 12 ai/l2-tema " + SHA,
                  "qualcosa --chiave segretissima dentro.sh 13 x", "bash /tmp/altro.sh 14 x")
        (finti / "ps").write_text("#!/bin/sh\ncat <<'X'\n" + "\n".join(elenco) + "\nX\n")
        (finti / "ps").chmod(0o755)
        return subprocess.run(checklist_lavori.DA_QUI, capture_output=True, text=True, check=True,
                              env={"PATH": f"{finti}:{os.environ['PATH']}", "HOME": str(casa)}).stdout

    def test_escono_solo_numeri_e_verdetti(self):
        with tempfile.TemporaryDirectory() as cartella:
            casa = Path(cartella)
            (casa / "prove-unione" / "verdetti").mkdir(parents=True)
            foglio = verdetto(11).partition("\n")[2] + "ultime righe della prova:\nsegretissima\n"
            (casa / "prove-unione" / "verdetti" / "11-20270115-0930.txt").write_text(foglio)
            (casa / "prove-unione" / "verdetti" / "11-20270115-0930.log").write_text("segretissima")
            uscita = self.lancia(casa)
        self.assertNotIn("segretissima", uscita)
        vista = checklist_lavori.macchina(uscita)
        self.assertEqual((vista.corre, vista.coda), ({11}, {12}))
        self.assertTrue(dict(vista.voti)[11].verde)

    def test_senza_verdetti_risponde_lo_stesso(self):
        with tempfile.TemporaryDirectory() as cartella:
            self.assertEqual(checklist_lavori.macchina(self.lancia(Path(cartella))).voti, ())

    def test_non_scrive_e_non_cancella(self):
        senza_errori = checklist_lavori.GUARDA.replace("2>/dev/null", "")
        self.assertNotRegex(senza_errori, r">|\b(rm|mv|cp|tee|touch|kill|git|gh)\b")


class SuTelegram(unittest.TestCase):
    TESTO = "Checklist dei lavori, ore 22:40\n✱ O1, richiesta 1 (x): giro rosso (GitHub)\nTu: niente"

    def test_mandata_solo_se_la_strada_di_sempre_dice_si(self):
        with mock.patch("tools.notifica_mac.verso_telegram", return_value=None):
            self.assertFalse(checklist_lavori.su_telegram(self.TESTO))  # None: qui Telegram non c'è
        with mock.patch("tools.notifica_mac.verso_telegram", return_value=True):
            self.assertTrue(checklist_lavori.su_telegram(self.TESTO))

    def test_allo_script_arrivano_quel_titolo_e_la_checklist_intera(self):
        lanciati = []
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=False), \
                mock.patch.object(notifica_mac, "_programma_telegram", return_value=["/script/di/sempre"]), \
                mock.patch.object(notifica_mac.verso_telegram, "__defaults__", (lambda comando, **_: lanciati.append(comando),)):
            self.assertTrue(checklist_lavori.su_telegram(self.TESTO))
        self.assertEqual(lanciati, [["/script/di/sempre", "invia", "Casa: unioni", self.TESTO]])

    def test_su_telegram_si_legge_la_checklist_intera_e_non_il_titolo_della_strada(self):
        self.assertEqual(telegram_testi.messaggio("🔔", checklist_lavori.STRADA, self.TESTO), "🔔 " + self.TESTO)

    def test_la_chiave_non_si_legge_mai_qui(self):
        codice = Path(checklist_lavori.__file__).read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"TELEGRAM_|telegram\.env|api\.telegram", codice))

    def test_da_riga_di_comando(self):
        with mock.patch.object(sys, "argv", ["checklist_lavori", "--aiuto"]), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as fine:
            sys.modules.pop("tools.checklist_lavori", None)
            try:
                runpy.run_module("tools.checklist_lavori", run_name="__main__")
            finally:
                sys.modules["tools.checklist_lavori"] = checklist_lavori
        self.assertEqual(fine.exception.code, 2)
