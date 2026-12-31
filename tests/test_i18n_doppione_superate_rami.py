"""i18n, doppione_contenuto, sessioni_superate_giro e hook sessione_troppo_lunga: rami rari."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import doppione_contenuto, i18n, sessioni_superate_giro as giro
from tools.hooks import sessione_troppo_lunga as lunga

PAGINA = '<html><body><h1>Benvenuti nel locale</h1><p>Cucina di casa</p><img src="a.jpg" alt="Sala" /></body></html>'


class Multilingua(unittest.TestCase):
    def pagina(self, tmp, testo):
        (Path(tmp) / "index.html").write_text(testo)

    def test_senza_pagina_senza_body_e_senza_testi(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(i18n.add_multilingua(tmp), 0)
            self.pagina(tmp, "<html>niente</html>")
            self.assertEqual(i18n.add_multilingua(tmp), 0)
            self.pagina(tmp, "<html><body></body></html>")
            self.assertEqual(i18n.add_multilingua(tmp), 0)

    def test_dizionario_scritto_a_mano_non_si_tocca(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.pagina(tmp, "<html><body><script>const I18N = {};</script><p>Ciao a tutti voi</p></body></html>")
            self.assertEqual(i18n.add_multilingua(tmp), 0)

    def test_pagina_con_testi_e_immagine_con_tag_autochiuso(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.pagina(tmp, PAGINA)
            fatti = i18n.add_multilingua(tmp, translate=lambda t: "EN " + t)
            html = (Path(tmp) / "index.html").read_text()
            self.assertGreaterEqual(fatti, 2)
            self.assertIn('data-i18n-alt="a1"', html)
            self.assertIn("lang-switch", html)
            self.assertEqual(i18n.add_multilingua(tmp, translate=lambda t: "EN " + t), fatti)  # si rifà, non si raddoppia


class Doppione(unittest.TestCase):
    def test_classifica_ordina_per_somiglianza(self):
        nuovo = "def fatturato_mensile(bilancio):\n    return bilancio\n"
        esistenti = {"a.py": "def fatturato_trimestre(bilancio):\n    return fatturato_mensile(bilancio)\n",
                     "b.py": "def colore_pulsante(pagina):\n    return pagina\n",
                     "rotto.py": "def ("}
        risultato = doppione_contenuto.classifica(nuovo, esistenti, quanti=2)
        self.assertEqual(len(risultato), 2)
        self.assertEqual(risultato[0][0], "a.py")
        self.assertGreater(risultato[0][1], risultato[1][1])


class SessioniSuperate(unittest.TestCase):
    def test_pr_aperta_con_errori(self):
        def risposta(codice, out):
            return mock.Mock(return_value=mock.Mock(returncode=codice, stdout=out))
        self.assertEqual(giro._pr_aperta("ai-house/x", risposta(1, "")), -1)
        self.assertEqual(giro._pr_aperta("ai-house/x", risposta(0, "non json")), -1)
        self.assertIsNone(giro._pr_aperta("ai-house/x", risposta(0, "[]")))
        self.assertEqual(giro._pr_aperta("ai-house/x", risposta(0, '[{"number": 7}]')), 7)

    def test_pulisci_senza_chiudere_la_pr_e_con_cartella(self):
        voce = {"session": "x", "motivo": "m"}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "x" / "worktree").mkdir(parents=True)
            comandi = []

            def esegui(args, **kw):
                comandi.append(args[:3])
                return mock.Mock(returncode=0, stdout='[{"number": 3}]' if args[0] == "gh" else "")
            aperto = mock.patch.object(giro, "_cartella_da_tenere", return_value=False)
            aperto.start()
            self.addCleanup(aperto.stop)
            self.assertTrue(giro._pulisci(voce, Path(tmp), esegui))
            self.assertIn(["git", "worktree", "remove"], comandi)
            vuoto = mock.Mock(returncode=0, stdout="")
            rifiuta = mock.Mock(side_effect=[mock.Mock(returncode=0, stdout='[{"number": 3}]'), vuoto, vuoto, mock.Mock(returncode=1)])
            self.assertFalse(giro._pulisci(voce, Path(tmp), rifiuta))


class SessioneTroppoLunga(unittest.TestCase):
    def test_attese_con_contesto_lungo(self):
        evento = {"transcript_path": "/non/esiste", "hook_event_name": "PreToolUse", "tool_name": "ScheduleWakeup"}
        self.assertIsNone(lunga.da_evento({}))
        self.assertIsNone(lunga.da_evento({**evento, "tool_name": "Read"}))
        with mock.patch.object(lunga, "_coda", side_effect=OSError):
            self.assertIsNone(lunga.da_evento(evento))
        with mock.patch.object(lunga, "_coda", return_value=[]), \
                mock.patch.object(lunga, "contesto_attuale", return_value=lunga.SOGLIA_CONTESTO + 1), \
                mock.patch.object(lunga, "eccezione_attiva", return_value=False):
            self.assertEqual(lunga.da_evento(evento)[0], "blocca")

    def test_altri_eventi_e_file_illeggibile(self):
        self.assertIsNone(lunga.da_evento({"transcript_path": "/x", "hook_event_name": "Altro"}))
        self.assertIsNone(lunga.da_evento({"transcript_path": "/non/esiste", "hook_event_name": "UserPromptSubmit"}))


if __name__ == "__main__":
    unittest.main()
