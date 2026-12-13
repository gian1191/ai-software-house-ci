"""U03: il server dell'ufficio tiene a mente una risposta per qualche secondo, invece di rifare i conti ogni volta.

Dal telefono le domande «chi sta lavorando?» e «com'è la fila?» si accavallavano: ogni domanda rifaceva
tutti i conti e la risposta arrivava dopo secondi. Con la memoria breve i conti si fanno una volta sola.
"""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from tools import cache_breve, visual_office


class Orologio:
    """Un orologio finto: il tempo passa solo quando lo dice la prova."""

    def __init__(self):
        self.ora = 1000.0

    def __call__(self):
        return self.ora


class Conta:
    """Un conto finto che ricorda quante volte è stato fatto."""

    def __init__(self, risultati):
        self.risultati = list(risultati)
        self.volte = 0

    def __call__(self):
        self.volte += 1
        risultato = self.risultati.pop(0)
        if isinstance(risultato, Exception):
            raise risultato
        return risultato


class MemoriaBreve(unittest.TestCase):
    def setUp(self):
        self.orologio = Orologio()
        self.cache = cache_breve.CacheBreve(5, orologio=self.orologio)

    def test_dieci_chiamate_in_un_secondo_fanno_il_conto_una_volta(self):
        conto = Conta(["primo", "secondo"])
        risposte = []
        for _ in range(10):
            risposte.append(self.cache.prendi("fila", conto))
            self.orologio.ora += 0.1
        self.assertEqual(risposte, ["primo"] * 10)
        self.assertEqual(conto.volte, 1)

    def test_dieci_chiamate_vere_di_fila_con_l_orologio_vero(self):
        cache = cache_breve.CacheBreve(5)
        conto = Conta(["primo", "secondo"])
        self.assertEqual([cache.prendi("fila", conto) for _ in range(10)], ["primo"] * 10)
        self.assertEqual(conto.volte, 1)

    def test_dopo_la_durata_si_ricalcola(self):
        conto = Conta(["primo", "secondo"])
        self.assertEqual(self.cache.prendi("fila", conto), "primo")
        self.orologio.ora += 4.9
        self.assertEqual(self.cache.prendi("fila", conto), "primo")
        self.orologio.ora += 0.2
        self.assertEqual(self.cache.prendi("fila", conto), "secondo")
        self.assertEqual(conto.volte, 2)

    def test_ogni_chiave_ha_la_sua_memoria(self):
        self.assertEqual(self.cache.prendi("fila", lambda: "la fila"), "la fila")
        self.assertEqual(self.cache.prendi("claude", lambda: "claude"), "claude")
        self.assertEqual(self.cache.prendi("fila", lambda: "altro"), "la fila")

    def test_se_il_conto_sbaglia_torna_il_valore_vecchio_e_lo_segna(self):
        conto = Conta(["buono", RuntimeError("rotto"), "nuovo"])
        self.assertEqual(self.cache.prendi("fila", conto), "buono")
        self.assertFalse(self.cache.in_errore("fila"))
        self.orologio.ora += 6
        with self.assertLogs("tools.cache_breve", level="ERROR") as registro:
            self.assertEqual(self.cache.prendi("fila", conto), "buono")
        self.assertTrue(self.cache.in_errore("fila"))
        # chi riceve il valore vecchio non vede l'errore: resta scritto nel registro, con il perché
        self.assertEqual(len(registro.records), 1)
        self.assertIn("fila", registro.output[0])
        self.assertIn("RuntimeError: rotto", registro.output[0])
        # anche l'errore si tiene a mente: nei secondi dopo non si riprova a ogni domanda
        self.orologio.ora += 1
        self.assertEqual(self.cache.prendi("fila", conto), "buono")
        self.assertEqual(conto.volte, 2)
        # passata la durata si riprova, e se va bene il segno di errore sparisce
        self.orologio.ora += 5
        self.assertEqual(self.cache.prendi("fila", conto), "nuovo")
        self.assertFalse(self.cache.in_errore("fila"))
        self.assertEqual(conto.volte, 3)

    def test_errore_senza_valore_vecchio_si_vede_e_non_si_riprova_subito(self):
        conto = Conta([RuntimeError("rotto"), "buono"])
        # senza valore vecchio l'errore arriva a chi ha chiesto: è lui a scriverlo, la memoria non lo scrive due volte
        with self.assertNoLogs("tools.cache_breve", level="ERROR"), self.assertRaises(RuntimeError):
            self.cache.prendi("fila", conto)
        self.assertTrue(self.cache.in_errore("fila"))
        self.orologio.ora += 1
        with self.assertRaises(RuntimeError) as preso:
            self.cache.prendi("fila", conto)
        self.assertEqual(str(preso.exception), "rotto")
        self.assertEqual(conto.volte, 1)
        self.orologio.ora += 5
        self.assertEqual(self.cache.prendi("fila", conto), "buono")
        self.assertFalse(self.cache.in_errore("fila"))

    def test_una_chiave_mai_chiesta_non_e_in_errore(self):
        self.assertFalse(self.cache.in_errore("mai-vista"))

    def test_dimentica_fa_rifare_il_conto_alla_prossima_domanda(self):
        conto = Conta(["primo", "secondo"])
        self.assertEqual(self.cache.prendi("fila", conto), "primo")
        self.cache.dimentica("fila")
        self.cache.dimentica("mai-vista")  # dimenticare una chiave che non c'è non fa danni
        self.assertEqual(self.cache.prendi("fila", conto), "secondo")
        self.assertEqual(conto.volte, 2)

    def test_due_thread_insieme_senza_valore_vecchio_fanno_un_conto_solo(self):
        partito, via = threading.Event(), threading.Event()
        volte = []

        def conto_lento():
            volte.append(1)
            partito.set()
            self.assertTrue(via.wait(5))
            return "fatto"

        risposte = []
        primo = threading.Thread(target=lambda: risposte.append(self.cache.prendi("fila", conto_lento)))
        primo.start()
        self.assertTrue(partito.wait(5))
        secondo = threading.Thread(target=lambda: risposte.append(self.cache.prendi("fila", conto_lento)))
        secondo.start()
        secondo.join(0.2)
        self.assertTrue(secondo.is_alive(), "senza valore vecchio il secondo aspetta il conto del primo")
        via.set()
        primo.join(5)
        secondo.join(5)
        self.assertEqual(risposte, ["fatto", "fatto"])
        self.assertEqual(len(volte), 1)

    def test_chi_arriva_durante_il_conto_riceve_subito_il_valore_vecchio(self):
        self.assertEqual(self.cache.prendi("fila", lambda: "vecchio"), "vecchio")
        self.orologio.ora += 6
        partito, via = threading.Event(), threading.Event()
        volte = []

        def conto_lento():
            volte.append(1)
            partito.set()
            self.assertTrue(via.wait(5))
            return "nuovo"

        risposte = []
        primo = threading.Thread(target=lambda: risposte.append(self.cache.prendi("fila", conto_lento)))
        primo.start()
        self.assertTrue(partito.wait(5))
        # il conto nuovo è ancora in corso: chi chiede adesso non aspetta e non ne fa partire un altro
        self.assertEqual(self.cache.prendi("fila", conto_lento), "vecchio")
        via.set()
        primo.join(5)
        self.assertEqual(risposte, ["nuovo"])
        self.assertEqual(len(volte), 1)
        self.assertEqual(self.cache.prendi("fila", conto_lento), "nuovo")

    def test_tanti_thread_insieme_fanno_un_conto_solo(self):
        cache = cache_breve.CacheBreve(5)
        volte, risposte, lucchetto = [], [], threading.Lock()
        cancello = threading.Barrier(8)

        def conto():
            with lucchetto:
                volte.append(1)
            return "fatto"

        def chiedi():
            cancello.wait(5)
            risposte.append(cache.prendi("fila", conto))

        gruppo = [threading.Thread(target=chiedi) for _ in range(8)]
        for filo in gruppo:
            filo.start()
        for filo in gruppo:
            filo.join(5)
        self.assertEqual(risposte, ["fatto"] * 8)
        self.assertEqual(len(volte), 1)


class NelServer(unittest.TestCase):
    """Le tre rotte lente dell'ufficio passano dalla memoria breve."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.server = visual_office.serve(port=0, runs_dir=Path(self.tmp.name), watch=False)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def chiedi(self, percorso, corpo=None):
        intestazioni = {"X-Ufficio": "1", "Content-Type": "application/json"} if corpo is not None else {}
        richiesta = urllib.request.Request(self.base + percorso, data=corpo, headers=intestazioni)
        try:
            with urllib.request.urlopen(richiesta, timeout=5) as risposta:
                return risposta.status, json.loads(risposta.read())
        except urllib.error.HTTPError as errore:
            with errore:
                return errore.code, json.loads(errore.read())

    def test_le_durate_sono_quelle_dell_ordine(self):
        self.assertEqual(visual_office.CACHE_SECONDI, {"claude": 5, "fila": 5, "pubblicazione": 15})

    def test_claude_fila_e_pubblicazione_fanno_il_conto_una_volta(self):
        casi = (("/api/claude", visual_office.claude_al_lavoro, "sessions", [{"titolo": "uno"}]),
                ("/api/fila", visual_office.fila_vista, "elenco", [{"nome": "ordine"}]),
                ("/api/pubblicazione", visual_office.claude_al_lavoro, "publishing", {"coda": []}))
        for percorso, modulo, nome, valore in casi:
            with self.subTest(percorso=percorso), mock.patch.object(modulo, nome, return_value=valore) as conto:
                for _ in range(10):
                    self.assertEqual(self.chiedi(percorso), (200, valore))
                self.assertEqual(conto.call_count, 1)

    def test_dopo_passa_per_primo_la_fila_si_ricalcola_subito(self):
        with mock.patch.object(visual_office.fila_vista, "elenco", side_effect=[["prima"], ["dopo"]]) as conto, \
                mock.patch.object(visual_office.fila_casa, "in_testa_da_richiesta", return_value=(200, {"ok": True})):
            self.assertEqual(self.chiedi("/api/fila"), (200, ["prima"]))
            self.assertEqual(self.chiedi("/api/fila/in-testa", b'{"ordine": "x"}'), (200, {"ok": True}))
            self.assertEqual(self.chiedi("/api/fila"), (200, ["dopo"]))
            self.assertEqual(conto.call_count, 2)

    def test_se_il_conto_sbaglia_la_pagina_riceve_la_risposta_di_prima(self):
        orologio = Orologio()
        self.server.RequestHandlerClass.memoria["pubblicazione"].orologio = orologio
        with mock.patch.object(visual_office.claude_al_lavoro, "publishing",
                               side_effect=[{"coda": ["a"]}, RuntimeError("git non risponde")]):
            self.assertEqual(self.chiedi("/api/pubblicazione"), (200, {"coda": ["a"]}))
            orologio.ora += 16
            with self.assertLogs("tools.cache_breve", level="ERROR") as registro:
                self.assertEqual(self.chiedi("/api/pubblicazione"), (200, {"coda": ["a"]}))
            self.assertIn("git non risponde", registro.output[0])


if __name__ == "__main__":
    unittest.main()
