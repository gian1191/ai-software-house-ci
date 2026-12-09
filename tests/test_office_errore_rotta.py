"""U07: se il server dell'ufficio sbaglia mentre prepara una risposta, lo dice («errore del server», stato 500).

Prima buttava giù la linea senza dire niente, e la pagina restava con un riquadro vuoto.
Il server vero parte su una porta libera; una rotta viene fatta sbagliare apposta.
"""
import http.client
import json
import logging
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tools import visual_office


class ErroreInUnaRotta(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        runs = Path(self.tmp.name)
        visual_office.append_event(runs, {"session": "sess-1", "phase": "start", "node": "Developer_Agent",
                                          "text": "avvio", "ts": 1})
        self.server = visual_office.serve(port=0, runs_dir=runs, watch=False)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.porta = self.server.server_address[1]
        # un errore che arriva fino al server (linea caduta) lo scriverebbe sullo schermo: qui si raccoglie
        self.sfuggiti = []
        rimedio = mock.patch.object(visual_office.OfficeServer, "handle_error",
                                    lambda server, richiesta, indirizzo: self.sfuggiti.append(indirizzo))
        rimedio.start()
        self.addCleanup(rimedio.stop)

    def linea(self):
        linea = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=5)
        self.addCleanup(linea.close)
        return linea

    def chiedi(self, percorso, metodo="GET", corpo=None, linea=None):
        linea = linea or self.linea()
        intestazioni = {"X-Ufficio": "1", "Content-Type": "application/json"} if corpo is not None else {}
        linea.request(metodo, percorso, body=corpo, headers=intestazioni)
        risposta = linea.getresponse()
        return risposta.status, risposta.read(), risposta

    def rotta_rotta(self):
        """La rotta finta: /api/unioni lancia un errore invece di rispondere."""
        return mock.patch.object(visual_office.unioni_stato, "leggi_unioni", side_effect=RuntimeError("conto rotto"))

    def test_errore_in_una_lettura_risponde_500_con_errore_del_server(self):
        with self.rotta_rotta(), self.assertLogs("tools.visual_office", level="ERROR") as registro:
            stato, corpo, risposta = self.chiedi("/api/unioni?session=sess-1")
        self.assertEqual(stato, 500)
        self.assertEqual(json.loads(corpo), {"error": "errore del server", "rotta": "/api/unioni"})
        self.assertEqual(risposta.getheader("Cache-Control"), "no-store")
        # nel registro del server resta scritto dove e perché: rotta e traceback
        self.assertEqual(len(registro.records), 1)
        self.assertIn("/api/unioni", registro.output[0])
        self.assertIn("RuntimeError: conto rotto", registro.output[0])
        self.assertIn("Traceback", registro.output[0])
        self.assertEqual(self.sfuggiti, [], "l'errore non deve far cadere la linea")

    def test_il_server_continua_a_rispondere_alla_richiesta_dopo(self):
        with self.rotta_rotta(), self.assertLogs("tools.visual_office", level="ERROR"):
            self.assertEqual(self.chiedi("/api/unioni")[0], 500)
        stato, corpo, _ = self.chiedi("/api/sessions")
        self.assertEqual(stato, 200)
        self.assertEqual([s["session"] for s in json.loads(corpo)], ["sess-1"])
        with mock.patch.object(visual_office.unioni_stato, "leggi_unioni", return_value={"unioni": []}):
            self.assertEqual(self.chiedi("/api/unioni")[:2], (200, b'{"unioni": []}'))

    def test_anche_sulla_stessa_linea_la_richiesta_dopo_riceve_risposta(self):
        linea = self.linea()
        with self.rotta_rotta(), self.assertLogs("tools.visual_office", level="ERROR"):
            self.assertEqual(self.chiedi("/api/unioni", linea=linea)[0], 500)
        self.assertEqual(self.chiedi("/api/sessions", linea=linea)[0], 200)

    def test_errore_in_un_comando_risponde_500(self):
        with mock.patch.object(visual_office.fila_casa, "in_testa_da_richiesta", side_effect=ValueError("fila rotta")), \
                self.assertLogs("tools.visual_office", level="ERROR") as registro:
            stato, corpo, _ = self.chiedi("/api/fila/in-testa?x=1", "POST", b'{"ordine": "x"}')
        self.assertEqual(stato, 500)
        self.assertEqual(json.loads(corpo), {"error": "errore del server", "rotta": "/api/fila/in-testa"})
        self.assertIn("ValueError: fila rotta", registro.output[0])
        self.assertEqual(self.chiedi("/api/sessions")[0], 200)

    def test_dopo_un_comando_sbagliato_la_linea_si_chiude_e_il_resto_non_viene_letto(self):
        """Il comando ha una lunghezza illeggibile: il suo corpo resta sulla linea, e non deve passare per una richiesta."""
        resto = b'{"ordine": "x"}GET /api/sessions HTTP/1.1\r\nHost: localhost\r\n\r\n'
        with socket.create_connection(("127.0.0.1", self.porta), timeout=5) as presa, \
                self.assertLogs("tools.visual_office", level="ERROR") as registro:
            presa.sendall(b"POST /api/fila/in-testa HTTP/1.1\r\nHost: localhost\r\nContent-Length: abc\r\n\r\n" + resto)
            arrivato = b""
            while pezzo := presa.recv(65536):
                arrivato += pezzo
        self.assertTrue(arrivato.startswith(b"HTTP/1.1 500 "))
        self.assertEqual(arrivato.count(b"HTTP/1.1 "), 1, "una sola risposta: il resto della linea non è una richiesta")
        self.assertIn(b"errore del server", arrivato)
        self.assertIn("ValueError", registro.output[0])
        self.assertEqual(self.chiedi("/api/sessions")[0], 200)

    def test_una_rotta_con_la_memoria_breve_senza_risposta_di_prima_risponde_500(self):
        """U03 e U07 insieme: se il conto della fila sbaglia e non c'è una risposta vecchia da dare, la pagina lo sa."""
        with mock.patch.object(visual_office.fila_vista, "elenco", side_effect=RuntimeError("fila illeggibile")), \
                self.assertLogs("tools.visual_office", level="ERROR") as registro:
            stato, corpo, _ = self.chiedi("/api/fila")
            self.assertEqual((stato, json.loads(corpo)), (500, {"error": "errore del server", "rotta": "/api/fila"}))
            # nei secondi dopo la risposta è la stessa, senza rifare il conto e senza allungare il registro
            self.assertEqual(self.chiedi("/api/fila")[0], 500)
        self.assertEqual(len(registro.records), 2)
        self.assertEqual(registro.output[0].count("Traceback"), registro.output[1].count("Traceback"))
        self.assertEqual(registro.output[0].count("fila illeggibile"), registro.output[1].count("fila illeggibile"))

    def test_il_nome_della_rotta_nella_risposta_non_diventa_codice(self):
        with mock.patch.object(visual_office.Office, "snapshot", side_effect=RuntimeError("rotto")), \
                self.assertLogs("tools.visual_office", level="ERROR"):
            _, corpo, _ = self.chiedi("/api/state?session=<script>")
        self.assertEqual(json.loads(corpo)["rotta"], "/api/state")
        self.assertNotIn(b"<", corpo)

    def test_errore_con_le_intestazioni_solo_preparate_da_una_risposta_500_pulita(self):
        """L'errore arriva dopo «200» ma prima che le intestazioni partano: il 200 preparato si butta."""
        gestore = self.server.RequestHandlerClass
        with mock.patch.object(gestore, "_send_page_policy", side_effect=[RuntimeError("a metà"), None]), \
                self.assertLogs("tools.visual_office", level="ERROR"):
            stato, corpo, risposta = self.chiedi("/api/sessions")
        self.assertEqual(stato, 500)
        self.assertEqual(json.loads(corpo), {"error": "errore del server", "rotta": "/api/sessions"})
        self.assertNotIn(b"HTTP/1.1", corpo)
        self.assertEqual(len(risposta.msg.get_all("Cache-Control")), 1, "le intestazioni del 200 buttato non viaggiano")
        self.assertEqual(self.chiedi("/api/sessions")[0], 200)

    def test_errore_a_risposta_gia_partita_chiude_la_linea_senza_un_secondo_stato(self):
        """Le intestazioni sono già partite: non si può più dire 500. La linea si chiude e il server resta in piedi."""
        linea = self.linea()
        with mock.patch.object(visual_office.shutil, "copyfileobj", side_effect=RuntimeError("disco rotto")), \
                self.assertLogs("tools.visual_office", level="ERROR") as registro:
            linea.request("GET", "/api/log?session=sess-1")
            risposta = linea.getresponse()
            self.assertEqual(risposta.status, 200)
            with self.assertRaises(http.client.IncompleteRead) as monca:
                risposta.read()
        self.assertEqual(monca.exception.partial, b"", "dopo le intestazioni non arriva un secondo messaggio")
        self.assertIn("/api/log", registro.output[0])
        self.assertEqual(self.sfuggiti, [])
        self.assertEqual(self.chiedi("/api/sessions")[0], 200)

    def test_un_browser_che_se_ne_va_non_e_un_errore_del_server(self):
        """Linea chiusa dal browser: non c'è nessuno a cui rispondere e niente da scrivere nel registro."""
        for caduta in (BrokenPipeError, ConnectionResetError, TimeoutError):
            with self.subTest(caduta=caduta.__name__):
                self.sfuggiti.clear()
                with mock.patch.object(visual_office.unioni_stato, "leggi_unioni", side_effect=caduta()), \
                        self.assertNoLogs("tools.visual_office", level="ERROR"):
                    linea = self.linea()
                    linea.request("GET", "/api/unioni")
                    with self.assertRaises((http.client.RemoteDisconnected, ConnectionError)):
                        linea.getresponse()
                # come prima: la linea si chiude e basta (il tempo scaduto lo chiude da sé la libreria di Python)
                self.assertEqual(len(self.sfuggiti), 0 if caduta is TimeoutError else 1)
        self.assertEqual(self.chiedi("/api/sessions")[0], 200)

    def test_il_registro_degli_errori_ha_il_nome_del_modulo(self):
        self.assertIsInstance(visual_office.log, logging.Logger)
        self.assertEqual(visual_office.log.name, "tools.visual_office")


if __name__ == "__main__":
    unittest.main()
