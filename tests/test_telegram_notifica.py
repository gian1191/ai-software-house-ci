"""Ordine G51b: il programma del progetto che manda gli avvisi su Telegram dove non c'è il Mac.

Il «Telegram» delle prove è un piccolo server su questo computer: nessun messaggio vero parte mai da qui.
"""
import contextlib
import http.client
import http.server
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from tools import allarme_rami_casa, fila_non_partiti, notifica_esito, notifica_mac
from tools import telegram_notifica as tn

CHIAVE = "12345678:" + "finta" * 7
MALFATTA = "senza-numero"  # inventata: le manca il numero davanti
TELEGRAM = "https://api.telegram.org/"
AMBIENTE = {"TELEGRAM_BOT_TOKEN": CHIAVE, "TELEGRAM_CHAT_ID": "-100200"}


class TelegramFinto(unittest.TestCase):
    """Un server che risponde come Telegram: `self.risposta` è (codice, corpo), più l'intestazione Location se serve.

    Il programma parla solo con https://api.telegram.org: qui si cambia la strada un attimo prima di partire.
    """

    def setUp(self):
        self.arrivati, self.risposta = [], (200, b'{"ok": true}')
        prova = self

        class Risponde(http.server.BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802 - nome voluto dalla libreria
                corpo = self.rfile.read(int(self.headers["Content-Length"]))
                prova.arrivati.append((self.path, json.loads(corpo)))
                self.rispondi(*prova.risposta)

            def do_GET(self):  # noqa: N802 - nome voluto dalla libreria
                prova.arrivati.append((self.path, None))
                self.rispondi(200, b'{"ok": true}')

            def rispondi(self, codice, testo, verso=None):
                self.send_response(codice)
                if verso:
                    self.send_header("Location", verso)
                self.end_headers()
                self.wfile.write(testo)

            def log_message(self, *_argomenti):
                """Il server delle prove non scrive niente a schermo."""

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Risponde)
        filo = threading.Thread(target=self.server.serve_forever, daemon=True)
        filo.start()
        self.addCleanup(filo.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.qui = f"http://127.0.0.1:{self.server.server_port}/"
        for patch in (mock.patch.object(tn.invia, "__defaults__", (None, self.devia)),
                      mock.patch.dict(os.environ, {"no_proxy": "*"})):
            patch.start()
            self.addCleanup(patch.stop)

    def devia(self, richiesta, timeout):
        self.assertTrue(richiesta.full_url.startswith(TELEGRAM), "la richiesta non va a Telegram con https")
        richiesta.full_url = self.qui + richiesta.full_url.removeprefix(TELEGRAM)
        return tn.apri_senza_rimandi(richiesta, timeout)


class Invia(TelegramFinto):
    def test_arriva_intero_e_nel_formato_semplice(self):
        self.assertEqual(tn.invia("Serve te: scrittura diretta su main", "riga\nTu: guarda se è voluto", AMBIENTE), "")
        self.assertEqual(self.arrivati, [(f"/bot{CHIAVE}/sendMessage", {
            "chat_id": "-100200", "text": "🙋 Serve te: scrittura diretta su main\nriga\nTu: guarda se è voluto"})])

    def test_un_testo_lungo_parte_in_piu_messaggi_senza_perdere_niente(self):
        testo = "a" * (tn.PEZZO * 2) + "\nTu: niente"
        self.assertEqual(tn.invia("Riuscito: x", testo, AMBIENTE), "")
        self.assertEqual(len(self.arrivati), 3)
        self.assertEqual("".join(corpo["text"] for _, corpo in self.arrivati), f"🔔 Riuscito: x\n{testo}")

    def test_se_telegram_non_lo_prende_lo_dice(self):
        for codice, corpo, atteso in ((401, b"{}", "Telegram ha risposto 401"), (429, b"{}", "Telegram ha risposto 429"),
                                      (200, b'{"ok": false}', "non ha preso"), (200, b"[]", "non ha preso"),
                                      (200, b"non json", "non risponde (JSONDecodeError)")):
            with self.subTest(codice=codice, corpo=corpo):
                self.risposta = (codice, corpo)
                self.assertIn(atteso, tn.invia("Titolo", "testo", AMBIENTE))

    def test_un_pezzo_che_non_parte_vale_come_non_partito(self):
        self.risposta = (500, b"")
        self.assertIn("500", tn.invia("Riuscito: x", "a" * (tn.PEZZO * 2) + "\nTu: niente", AMBIENTE))
        self.assertEqual(len(self.arrivati), 1)

    def test_un_rimando_a_un_altro_indirizzo_non_si_segue(self):
        for codice in (301, 302, 303, 307, 308):
            with self.subTest(codice=codice):
                self.arrivati.clear()
                self.risposta = (codice, b"", self.qui + "altrove")
                self.assertEqual(tn.invia("Titolo", "testo", AMBIENTE), f"Telegram ha risposto {codice}")
                self.assertEqual([strada for strada, _ in self.arrivati], [f"/bot{CHIAVE}/sendMessage"])


class Chiavi(unittest.TestCase):
    def test_senza_chiavi_o_scritte_male_non_parte_niente(self):
        apri = mock.Mock()
        for cambia in ({"TELEGRAM_BOT_TOKEN": ""}, {"TELEGRAM_CHAT_ID": ""}, {"TELEGRAM_BOT_TOKEN": CHIAVE + "/../x"},
                       {"TELEGRAM_BOT_TOKEN": MALFATTA}, {"TELEGRAM_CHAT_ID": "due parole"}):
            with self.subTest(cambia=cambia):
                motivo = tn.invia("Titolo", "testo", {**AMBIENTE, **cambia}, apri)
                self.assertIn("mancano le chiavi TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID", motivo)
                self.assertNotIn(CHIAVE, motivo)
        apri.assert_not_called()

    def test_si_leggono_dall_ambiente(self):
        with mock.patch.dict(os.environ, {**AMBIENTE, "TELEGRAM_CHAT_ID": " @canale \n"}):
            self.assertEqual(tn.chiavi(), (CHIAVE, "@canale"))
        self.assertEqual(notifica_mac.CHIAVI_TELEGRAM, tn.CHIAVI)

    def test_un_errore_non_mostra_mai_la_chiave(self):
        indirizzo = f"{TELEGRAM}bot{CHIAVE}/sendMessage"
        for errore in (urllib.error.URLError(indirizzo), http.client.InvalidURL(indirizzo), TimeoutError(indirizzo),
                       urllib.error.HTTPError(indirizzo, 404, indirizzo, None, None)):
            with self.subTest(errore=type(errore).__name__), mock.patch.dict(os.environ, AMBIENTE), \
                    mock.patch.object(tn.invia, "__defaults__", (None, mock.Mock(side_effect=errore))), \
                    contextlib.redirect_stderr(io.StringIO()) as registro, contextlib.redirect_stdout(registro):
                self.assertEqual(tn.main(["invia", "Titolo", "testo"]), tn.NON_PARTITO)
                self.assertIn("telegram: Telegram", registro.getvalue())
                self.assertNotIn("finta", registro.getvalue())

    def test_si_parla_solo_con_telegram_e_solo_con_https(self):
        apri = mock.Mock(side_effect=TimeoutError)
        self.assertIn("non risponde", tn.invia("Titolo", "testo", AMBIENTE, apri))
        richiesta = apri.call_args.args[0]
        self.assertEqual((richiesta.type, richiesta.host), ("https", "api.telegram.org"))
        self.assertEqual(richiesta.full_url, f"{TELEGRAM}bot{CHIAVE}/sendMessage")
        self.assertIs(tn.invia.__defaults__[1], tn.apri_senza_rimandi)


class RigaDiComando(unittest.TestCase):
    def test_esiti(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for argomenti in ([], ["invia", "solo"], ["altro", "a", "b"]):
                self.assertEqual(tn.main(argomenti), tn.USO)
            with mock.patch.object(tn, "invia", return_value="") as invia:
                self.assertEqual(tn.main(["invia", "a", "b"]), tn.PARTITO)
        invia.assert_called_once_with("a", "b")

    def test_avvio_come_programma(self):
        with mock.patch.object(sys, "argv", ["telegram_notifica"]), mock.patch.dict(sys.modules), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.telegram_notifica", None)
            runpy.run_module("tools.telegram_notifica", run_name="__main__")
        self.assertEqual(uscita.exception.code, tn.USO)

    def test_senza_chiavi_risponde_di_no(self):
        ambiente = {k: v for k, v in os.environ.items() if k not in tn.CHIAVI}
        esito = subprocess.run([sys.executable, "-m", "tools.telegram_notifica", "invia", "a", "b"], env=ambiente, timeout=60,
                               cwd=notifica_mac.RADICE, capture_output=True, text=True, check=False)
        self.assertEqual(esito.returncode, tn.NON_PARTITO)
        self.assertIn("mancano le chiavi", esito.stderr)


class SenzaMac(TelegramFinto):
    """Tutta la strada vera su un computer senza Mac: campanello → notifica_esito → notifica_mac → Telegram finto."""

    AVVISO = allarme_rami_casa.notifica([("commit:main:a", "main: il commit a with title b non viene da una richiesta.")])

    def corri(self, comando, **_opzioni):
        if Path(comando[0]).name == "osascript":
            raise FileNotFoundError(2, "No such file or directory", "osascript")
        self.assertEqual(comando[:3], [sys.executable, "-m", "tools.telegram_notifica"])
        with contextlib.redirect_stderr(io.StringIO()):
            return subprocess.CompletedProcess(comando, tn.main(comando[3:]), b"", b"")

    def manda(self, chiama, ambiente):
        """(risposta a chi chiede «avviso mandato?», registro)."""
        with tempfile.TemporaryDirectory() as vuota, mock.patch.dict(os.environ, ambiente), \
                mock.patch.object(notifica_mac, "TELEGRAM", Path(vuota) / "manca.py"), \
                mock.patch.object(notifica_mac, "sotto_prova", return_value=False), \
                mock.patch.object(notifica_mac, "_VERI", (self.corri,)), \
                mock.patch.object(notifica_mac.verso_telegram, "__defaults__", (self.corri,)), \
                mock.patch("shutil.which", return_value=None), \
                contextlib.redirect_stderr(io.StringIO()) as registro:
            for nome in tn.CHIAVI:
                if nome not in ambiente:
                    os.environ.pop(nome, None)
            return chiama(Path(vuota)), registro.getvalue()

    def campanello(self, _cartella):
        return notifica_esito.manda(*self.AVVISO, esegui=self.corri)

    def test_con_telegram_l_avviso_del_campanello_arriva_e_la_risposta_e_si(self):
        risposta, registro = self.manda(self.campanello, AMBIENTE)
        self.assertIs(risposta, True)
        self.assertIn("l'avviso va solo a Telegram", registro)
        self.assertEqual(self.arrivati[0][1]["text"], "🙋 " + "\n".join(self.AVVISO))

    def test_senza_telegram_la_risposta_e_no_e_il_registro_lo_dice(self):
        risposta, registro = self.manda(self.campanello, {})
        self.assertIs(risposta, False)
        self.assertIn("manca anche Telegram: avviso non mandato", registro)
        self.assertEqual(self.arrivati, [])

    def test_telegram_che_non_lo_prende_la_risposta_e_no_e_il_registro_lo_dice(self):
        self.risposta = (500, b"")
        risposta, registro = self.manda(self.campanello, AMBIENTE)
        self.assertIs(risposta, False)
        self.assertIn("Telegram non l'ha preso: avviso non mandato", registro)

    def test_la_fila_risponde_la_verita(self):
        def fila(cartella):
            return fila_non_partiti.avvisa(cartella, "a.txt", "x", esegui=self.corri)
        self.assertIs(self.manda(fila, {})[0], False)
        self.assertIs(self.manda(fila, AMBIENTE)[0], True)
        self.risposta = (500, b"")
        self.assertIs(self.manda(fila, AMBIENTE)[0], False)


if __name__ == "__main__":
    unittest.main()
