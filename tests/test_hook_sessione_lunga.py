#!/usr/bin/env python3
"""Test per tools/hooks/sessione_troppo_lunga.py"""
import json
import os
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

# Aggiunge tools/hooks al path per importare il modulo
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "hooks"))
import sessione_troppo_lunga as hook


class TestSommaToken(unittest.TestCase):
    def test_somma_quattro_campi(self):
        righe = [
            json.dumps({"message": {"usage": {
                "input_tokens": 100,
                "output_tokens": 50,
                "cache_creation_input_tokens": 200,
                "cache_read_input_tokens": 300
            }}}),
        ]
        self.assertEqual(hook.somma_token(righe), 650)

    def test_righe_rotte_ignorate(self):
        righe = [
            "non è json",
            json.dumps({"message": {"usage": {"input_tokens": 100}}}),
            "",
            json.dumps({"usage": {"output_tokens": 50}}),
        ]
        self.assertEqual(hook.somma_token(righe), 150)

    def test_senza_usage_ignorate(self):
        righe = [
            json.dumps({"message": {"content": "ciao"}}),
            json.dumps({"type": "system"}),
        ]
        self.assertEqual(hook.somma_token(righe), 0)


class TestDecidi(unittest.TestCase):
    def test_sotto_soglia_passa(self):
        self.assertIsNone(hook.decidi(1000, False))

    def test_sopra_soglia_blocca(self):
        risultato = hook.decidi(60_000_000, False)
        self.assertIsNotNone(risultato)
        self.assertEqual(risultato[0], "blocca")
        self.assertIn("sessione", risultato[1].lower())

    def test_eccezione_rispettata(self):
        self.assertIsNone(hook.decidi(60_000_000, True))


class TestEccezioneAttiva(unittest.TestCase):
    def test_file_esiste(self):
        with tempfile.TemporaryDirectory() as tmp:
            git_root = Path(tmp)
            (git_root / ".claude").mkdir()
            (git_root / ".claude" / "sessione-lunga-ok.txt").write_text("ok")
            # Simula git rev-parse --show-toplevel
            original_git = hook.comune.git
            try:
                hook.comune.git = lambda cwd, *args, **kwargs: str(git_root) if args == ("rev-parse", "--show-toplevel") else ""
                self.assertTrue(hook.eccezione_attiva("/any/cwd"))
            finally:
                hook.comune.git = original_git

    def test_file_mancante(self):
        with tempfile.TemporaryDirectory() as tmp:
            git_root = Path(tmp)
            (git_root / ".claude").mkdir()
            original_git = hook.comune.git
            try:
                hook.comune.git = lambda cwd, *args, **kwargs: str(git_root) if args == ("rev-parse", "--show-toplevel") else ""
                self.assertFalse(hook.eccezione_attiva("/any/cwd"))
            finally:
                hook.comune.git = original_git

    def test_non_in_git(self):
        original_git = hook.comune.git
        try:
            hook.comune.git = lambda cwd, *args, **kwargs: ""
            self.assertFalse(hook.eccezione_attiva("/any/cwd"))
        finally:
            hook.comune.git = original_git


class TestDaEvento(unittest.TestCase):
    def crea_transcript(self, righe):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            for riga in righe:
                f.write(json.dumps(riga) + "\n")
            return f.name

    def test_file_mancante_passa(self):
        evento = {"hook_event_name": "UserPromptSubmit", "transcript_path": "/inesistente.jsonl", "cwd": "/tmp"}
        self.assertIsNone(hook.da_evento(evento))

    def test_sotto_soglia_passa(self):
        righe = [{"message": {"usage": {"input_tokens": 1000, "output_tokens": 500}}}]
        path = self.crea_transcript(righe)
        try:
            evento = {"hook_event_name": "UserPromptSubmit", "transcript_path": path, "cwd": "/tmp"}
            self.assertIsNone(hook.da_evento(evento))
        finally:
            os.unlink(path)

    def test_sopra_soglia_blocca(self):
        righe = [{"message": {"usage": {"input_tokens": 30_000_000, "output_tokens": 25_000_000}}}]
        path = self.crea_transcript(righe)
        try:
            evento = {"hook_event_name": "UserPromptSubmit", "transcript_path": path, "cwd": "/tmp"}
            risultato = hook.da_evento(evento)
            self.assertIsNotNone(risultato)
            self.assertEqual(risultato[0], "blocca")
        finally:
            os.unlink(path)

    def test_righe_rotte_ignorate_nel_da_evento(self):
        righe = [
            "rotta",
            {"message": {"usage": {"input_tokens": 100}}},
            {"usage": {"output_tokens": 50}},
        ]
        path = self.crea_transcript(righe)
        try:
            evento = {"hook_event_name": "UserPromptSubmit", "transcript_path": path, "cwd": "/tmp"}
            self.assertIsNone(hook.da_evento(evento))
        finally:
            os.unlink(path)

    def test_eccezione_file_ok(self):
        righe = [{"message": {"usage": {"input_tokens": 30_000_000, "output_tokens": 25_000_000}}}]
        path = self.crea_transcript(righe)
        with tempfile.TemporaryDirectory() as tmp:
            git_root = Path(tmp)
            (git_root / ".claude").mkdir()
            (git_root / ".claude" / "sessione-lunga-ok.txt").write_text("ok")
            original_git = hook.comune.git
            try:
                hook.comune.git = lambda cwd, *args, **kwargs: str(git_root) if args == ("rev-parse", "--show-toplevel") else ""
                evento = {"hook_event_name": "UserPromptSubmit", "transcript_path": path, "cwd": "/tmp"}
                self.assertIsNone(hook.da_evento(evento))
            finally:
                hook.comune.git = original_git
        os.unlink(path)

    def test_evento_non_userpromptsubmit_passa(self):
        evento = {"hook_event_name": "PreToolUse", "transcript_path": "/tmp/x.jsonl", "cwd": "/tmp"}
        self.assertIsNone(hook.da_evento(evento))

    def test_contesto_grande_blocca_il_messaggio(self):
        # Totale basso ma contesto attuale enorme: ogni chiamata rilegge 300k token.
        righe = [{"message": {"usage": {"input_tokens": 5, "cache_read_input_tokens": 300_000}}}]
        path = self.crea_transcript(righe)
        try:
            evento = {"hook_event_name": "UserPromptSubmit", "transcript_path": path, "cwd": "/tmp"}
            self.assertEqual(hook.da_evento(evento)[0], "blocca")
        finally:
            os.unlink(path)

    def test_contesto_grande_blocca_le_attese(self):
        righe = [{"message": {"usage": {"cache_read_input_tokens": 300_000}}}]
        path = self.crea_transcript(righe)
        try:
            for strumento in ("Monitor", "ScheduleWakeup", "CronCreate"):
                evento = {"hook_event_name": "PreToolUse", "tool_name": strumento,
                          "transcript_path": path, "cwd": "/tmp"}
                self.assertEqual(hook.da_evento(evento)[0], "blocca", strumento)
            evento = {"hook_event_name": "PreToolUse", "tool_name": "Edit", "transcript_path": path, "cwd": "/tmp"}
            self.assertIsNone(hook.da_evento(evento))
        finally:
            os.unlink(path)

    def test_contesto_piccolo_lascia_attendere(self):
        righe = [{"message": {"usage": {"cache_read_input_tokens": 300_000}}},
                 {"message": {"usage": {"cache_read_input_tokens": 40_000}}}]
        path = self.crea_transcript(righe)
        try:
            evento = {"hook_event_name": "PreToolUse", "tool_name": "Monitor", "transcript_path": path, "cwd": "/tmp"}
            self.assertIsNone(hook.da_evento(evento))
        finally:
            os.unlink(path)


class TestContestoAttuale(unittest.TestCase):
    def test_usa_l_ultima_chiamata(self):
        righe = [json.dumps({"message": {"usage": {"cache_read_input_tokens": 900_000}}}),
                 json.dumps({"message": {"usage": {"input_tokens": 10, "cache_read_input_tokens": 50_000,
                                                   "cache_creation_input_tokens": 2_000, "output_tokens": 999}}}),
                 json.dumps({"type": "user"})]
        self.assertEqual(hook.contesto_attuale(righe), 52_010)

    def test_vuoto(self):
        self.assertEqual(hook.contesto_attuale(["rotta", ""]), 0)


class TestConfineAttese(unittest.TestCase):
    def test_contesto_uguale_alla_soglia_lascia_attendere(self):
        self.assertIsNone(hook.decidi_attesa(hook.SOGLIA_CONTESTO, False))
        self.assertEqual(hook.decidi_attesa(hook.SOGLIA_CONTESTO + 1, False)[0], "blocca")
        self.assertIsNone(hook.decidi_attesa(hook.SOGLIA_CONTESTO + 1, True))



class TestAvvisoDiConsegna(unittest.TestCase):
    """Sessione lunga ma non ancora da bloccare: avvisa Claude di consegnare, non blocca."""

    def evento(self, usage, cwd="/tmp"):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            f.write(json.dumps({"message": {"usage": usage}}) + "\n")
        self.addCleanup(os.unlink, f.name)
        return {"hook_event_name": "UserPromptSubmit", "transcript_path": f.name, "cwd": cwd}

    def test_contesto_medio_avvisa_senza_bloccare(self):
        azione, testo = hook.da_evento(self.evento({"cache_read_input_tokens": 150_000}))
        self.assertEqual(azione, "consegna")
        self.assertIn("biglietto di consegna", testo)
        self.assertIn("40 righe", testo)
        self.assertTrue(testo.index("Prima fai quello che ti è stato appena chiesto") < testo.index("biglietto"))

    def test_totale_medio_avvisa(self):
        self.assertEqual(hook.da_evento(self.evento({"output_tokens": 25_000_000, "input_tokens": 5}))[0], "consegna")

    def test_proprio_sulla_soglia_tace(self):
        self.assertIsNone(hook.da_evento(self.evento({"cache_read_input_tokens": hook.AVVISO_CONTESTO})))

    def test_eccezione_tace(self):
        self.assertIsNone(hook.decidi_avviso(30_000_000, 150_000, True, "/tmp"))

    def test_oltre_il_blocco_vince_il_blocco(self):
        self.assertEqual(hook.da_evento(self.evento({"cache_read_input_tokens": 300_000}))[0], "blocca")

    def test_le_attese_non_ricevono_l_avviso(self):
        e = self.evento({"cache_read_input_tokens": 150_000})
        e.update(hook_event_name="PreToolUse", tool_name="Monitor")
        self.assertIsNone(hook.da_evento(e))

    def test_cartella_fuori_dal_cloud_e_work_biglietti(self):
        with tempfile.TemporaryDirectory() as tmp, \
                unittest.mock.patch.object(hook, "BIGLIETTI_CLOUD", os.path.join(tmp, "manca")), \
                unittest.mock.patch.object(hook.comune, "git", lambda cwd, *a, **k: os.path.join(tmp, ".git") + "\n"):
            self.assertEqual(hook.cartella_biglietti(tmp), os.path.join(tmp, "work", "biglietti"))

    def test_cartella_senza_cloud_ne_git_resta_detta_a_parole(self):
        with tempfile.TemporaryDirectory() as tmp, \
                unittest.mock.patch.object(hook, "BIGLIETTI_CLOUD", os.path.join(tmp, "manca")), \
                unittest.mock.patch.object(hook.comune, "git", lambda cwd, *a, **k: ""):
            self.assertEqual(hook.cartella_biglietti(tmp), "work/biglietti nella cartella della casa")

    def test_cartella_del_cloud_quando_c_e(self):
        with tempfile.TemporaryDirectory() as tmp, unittest.mock.patch.object(hook, "BIGLIETTI_CLOUD", tmp):
            self.assertEqual(hook.cartella_biglietti("/dove/vuoi"), tmp)

    def test_risposta_porta_il_testo_a_claude(self):
        codice, out, err = hook.comune.rispondi("UserPromptSubmit", ("consegna", "scrivi il biglietto"))
        dati = json.loads(out)
        self.assertEqual((codice, err), (0, ""))
        self.assertEqual(dati["hookSpecificOutput"], {"hookEventName": "UserPromptSubmit",
                                                      "additionalContext": "scrivi il biglietto"})
        self.assertIn("systemMessage", dati)



class TestAvvisoMentreLavora(unittest.TestCase):
    """PostToolUse: l'avviso arriva senza un messaggio nuovo, non blocca e non si ripete a ogni passo."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.registro = os.path.join(cartella.name, "t.jsonl")
        ambiente = unittest.mock.patch.dict(os.environ, {"HOOK_STATO": os.path.join(cartella.name, "stato")})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def passo(self, contesto, nome="PostToolUse", **altro):
        with open(self.registro, "w", encoding="utf-8") as f:
            f.write(json.dumps({"message": {"usage": {"cache_read_input_tokens": contesto}}}) + "\n")
        return hook.da_evento({"hook_event_name": nome, "transcript_path": self.registro, "cwd": "/tmp",
                               "session_id": "a/b", "tool_name": "Bash", **altro})

    def test_avvisa_una_volta_poi_a_ogni_gradino(self):
        soglia, gradino = hook.AVVISO_CONTESTO, hook.PASSO_AVVISO
        self.assertIsNone(self.passo(soglia))
        self.assertEqual(self.passo(soglia + 1)[0], "consegna")
        self.assertIsNone(self.passo(soglia + gradino - 1))
        self.assertEqual(self.passo(soglia + gradino)[0], "consegna")
        self.assertIsNone(self.passo(soglia + gradino))

    def test_anche_lunghissima_non_blocca(self):
        self.assertEqual(self.passo(900_000)[0], "consegna")

    def test_tornata_corta_riparte_da_capo(self):
        self.passo(200_000)
        self.assertIsNone(self.passo(50_000))
        self.assertEqual(self.passo(130_000)[0], "consegna")

    def test_dopo_l_avviso_sul_messaggio_non_si_ripete(self):
        self.assertEqual(self.passo(130_000, "UserPromptSubmit")[0], "consegna")
        self.assertIsNone(self.passo(130_000))

    def test_aiutanti_e_sessione_senza_nome_tacciono(self):
        self.assertIsNone(self.passo(150_000, agent_id="x"))
        self.assertIsNone(self.passo(150_000, session_id=None))

    def test_eccezione_tace(self):
        with unittest.mock.patch.object(hook, "eccezione_attiva", return_value=True):
            self.assertIsNone(self.passo(150_000))


if __name__ == "__main__":
    unittest.main()
